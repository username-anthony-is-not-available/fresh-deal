import asyncio
import secrets
from collections import defaultdict
from typing import Any, AsyncGenerator, Dict, List

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.auth_endpoints import ActorContext
from app.core.config import settings
from app.models.all_models import (
    ShoppingList,
    ShoppingListCollaborator,
    User,
    utc_now,
)
from app.schemas import CollaboratorRead, ShareListResponse
from app.services.basket_comparison_service import ensure_list_access


class ListEventBroker:
    """In-memory pub/sub broker for real-time shopping list SSE and WebSocket sync."""

    def __init__(self) -> None:
        self._subscribers: Dict[int, List[asyncio.Queue]] = defaultdict(list)

    def subscribe(self, list_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers[list_id].append(q)
        return q

    def unsubscribe(self, list_id: int, queue: asyncio.Queue) -> None:
        subs = self._subscribers.get(list_id)
        if not subs:
            return
        if queue in subs:
            subs.remove(queue)
        if not subs:
            self._subscribers.pop(list_id, None)

    async def publish(self, list_id: int, event_type: str, payload: Dict[str, Any]) -> None:
        subs = list(self._subscribers.get(list_id, []))
        if not subs:
            return
        event = {
            "type": event_type,
            "list_id": list_id,
            "payload": payload,
            "timestamp": utc_now().isoformat(),
        }
        for q in subs:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except Exception:
                    pass

    async def stream_events(self, list_id: int) -> AsyncGenerator[Dict[str, Any], None]:
        q = self.subscribe(list_id)
        try:
            yield {"type": "connected", "list_id": list_id, "payload": {}}
            while True:
                event = await q.get()
                yield event
        finally:
            self.unsubscribe(list_id, q)


list_event_broker = ListEventBroker()


class CollaborationService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_share_invite(
        self, list_id: int, actor: ActorContext, role: str = "editor"
    ) -> ShareListResponse:
        if actor.user is None:
            raise HTTPException(
                status_code=403,
                detail={"code": "ACCOUNT_REQUIRED", "detail": "Sign in or create an account to share lists."},
            )
        sl, _ = await ensure_list_access(self.session, list_id, actor, required_role="owner")
        token = secrets.token_urlsafe(24)
        collab = ShoppingListCollaborator(
            list_id=sl.id,
            user_id=None,
            role=role,
            invite_token=token,
        )
        self.session.add(collab)
        await self.session.commit()
        await self.session.refresh(collab)

        base = settings.FRONTEND_BASE_URL.rstrip("/")
        return ShareListResponse(
            list_id=sl.id,
            invite_token=token,
            invite_url=f"{base}/list/join/{token}",
            role=role,
        )

    async def accept_invite(self, invite_token: str, actor: ActorContext) -> ShoppingList:
        if actor.user is None:
            raise HTTPException(
                status_code=403,
                detail={"code": "ACCOUNT_REQUIRED", "detail": "Sign in or create an account to join a shared list."},
            )
        res = await self.session.execute(
            select(ShoppingListCollaborator).where(
                ShoppingListCollaborator.invite_token == invite_token
            )
        )
        invite = res.scalars().first()
        if not invite:
            raise HTTPException(status_code=404, detail="Invite link not found or expired")

        sl = await self.session.get(ShoppingList, invite.list_id)
        if not sl:
            raise HTTPException(status_code=404, detail="Shopping list not found")

        if sl.owner_id == actor.user.id:
            return sl

        # Check if user already collaborates on this list
        existing_res = await self.session.execute(
            select(ShoppingListCollaborator).where(
                ShoppingListCollaborator.list_id == sl.id,
                ShoppingListCollaborator.user_id == actor.user.id,
            )
        )
        existing = existing_res.scalars().first()
        if existing:
            return sl

        if invite.user_id is None:
            invite.user_id = actor.user.id
            invite.accepted_at = utc_now()
            self.session.add(invite)
        else:
            # Reusable link: create collaborator row for this new user
            new_collab = ShoppingListCollaborator(
                list_id=sl.id,
                user_id=actor.user.id,
                role=invite.role,
                invite_token=secrets.token_urlsafe(24),
                accepted_at=utc_now(),
            )
            self.session.add(new_collab)

        await self.session.commit()
        await list_event_broker.publish(
            sl.id,
            "collaborator_changed",
            {"user_id": actor.user.id, "role": invite.role},
        )
        return sl

    async def list_collaborators(
        self, list_id: int, actor: ActorContext
    ) -> List[CollaboratorRead]:
        await ensure_list_access(self.session, list_id, actor, required_role="viewer")
        stmt = (
            select(ShoppingListCollaborator, User)
            .outerjoin(User, ShoppingListCollaborator.user_id == User.id)
            .where(ShoppingListCollaborator.list_id == list_id)
            .order_by(ShoppingListCollaborator.created_at)
        )
        rows = (await self.session.execute(stmt)).all()
        results: List[CollaboratorRead] = []
        for collab, user in rows:
            results.append(
                CollaboratorRead(
                    id=collab.id,
                    list_id=collab.list_id,
                    user_id=collab.user_id,
                    user_email=user.email if user else None,
                    role=collab.role,
                    invite_token=collab.invite_token,
                    accepted_at=collab.accepted_at,
                    created_at=collab.created_at,
                )
            )
        return results

    async def update_collaborator(
        self, list_id: int, collab_id: int, new_role: str, actor: ActorContext
    ) -> CollaboratorRead:
        await ensure_list_access(self.session, list_id, actor, required_role="owner")
        collab = await self.session.get(ShoppingListCollaborator, collab_id)
        if not collab or collab.list_id != list_id:
            raise HTTPException(status_code=404, detail="Collaborator not found")
        collab.role = new_role
        self.session.add(collab)
        await self.session.commit()
        await self.session.refresh(collab)
        user = await self.session.get(User, collab.user_id) if collab.user_id else None
        await list_event_broker.publish(
            list_id, "collaborator_changed", {"collab_id": collab.id, "role": new_role}
        )
        return CollaboratorRead(
            id=collab.id,
            list_id=collab.list_id,
            user_id=collab.user_id,
            user_email=user.email if user else None,
            role=collab.role,
            invite_token=collab.invite_token,
            accepted_at=collab.accepted_at,
            created_at=collab.created_at,
        )

    async def remove_collaborator(
        self, list_id: int, collab_id: int, actor: ActorContext
    ) -> None:
        await ensure_list_access(self.session, list_id, actor, required_role="owner")
        collab = await self.session.get(ShoppingListCollaborator, collab_id)
        if not collab or collab.list_id != list_id:
            raise HTTPException(status_code=404, detail="Collaborator not found")
        await self.session.delete(collab)
        await self.session.commit()
        await list_event_broker.publish(
            list_id, "collaborator_changed", {"collab_id": collab_id, "removed": True}
        )
