import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth_endpoints import ActorContext, get_actor_context
from app.core.db import get_async_session
from app.schemas import (
    CheckoutLinkRequest,
    CheckoutLinkResponse,
    CollaboratorRead,
    CollaboratorUpdateRequest,
    ShareListRequest,
    ShareListResponse,
)
from app.services.basket_comparison_service import ensure_list_access
from app.services.checkout_handoff_service import CheckoutHandoffService
from app.services.collaboration_service import CollaborationService, list_event_broker

router = APIRouter()


@router.post("/lists/{list_id}/checkout-link", response_model=CheckoutLinkResponse)
async def create_checkout_link(
    list_id: int,
    payload: CheckoutLinkRequest,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="viewer")
    service = CheckoutHandoffService(session)
    return await service.generate_checkout_link(
        sl, provider=payload.provider, store_id=payload.store_id
    )


@router.post("/lists/{list_id}/share", response_model=ShareListResponse)
async def share_shopping_list(
    list_id: int,
    payload: ShareListRequest,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    service = CollaborationService(session)
    return await service.create_share_invite(list_id, actor, role=payload.role)


@router.post("/lists/join/{invite_token}")
async def join_shared_list(
    invite_token: str,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    service = CollaborationService(session)
    sl = await service.accept_invite(invite_token, actor)
    return {"list_id": sl.id, "name": sl.name, "message": "Joined shared shopping list"}


@router.get("/lists/{list_id}/collaborators", response_model=List[CollaboratorRead])
async def get_list_collaborators(
    list_id: int,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    service = CollaborationService(session)
    return await service.list_collaborators(list_id, actor)


@router.patch("/lists/{list_id}/collaborators/{collab_id}", response_model=CollaboratorRead)
async def update_list_collaborator(
    list_id: int,
    collab_id: int,
    payload: CollaboratorUpdateRequest,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    service = CollaborationService(session)
    return await service.update_collaborator(list_id, collab_id, payload.role, actor)


@router.delete("/lists/{list_id}/collaborators/{collab_id}")
async def remove_list_collaborator(
    list_id: int,
    collab_id: int,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    service = CollaborationService(session)
    await service.remove_collaborator(list_id, collab_id, actor)
    return {"message": "Collaborator removed"}


@router.get("/lists/{list_id}/events")
async def stream_list_events(
    list_id: int,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    await ensure_list_access(session, list_id, actor, required_role="viewer")

    async def event_generator():
        async for evt in list_event_broker.stream_events(list_id):
            yield f"event: {evt['type']}\ndata: {json.dumps(evt)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.websocket("/ws/lists/{list_id}")
async def websocket_list_sync(websocket: WebSocket, list_id: int):
    await websocket.accept()
    queue = list_event_broker.subscribe(list_id)
    try:
        await websocket.send_json({"type": "connected", "list_id": list_id})
        while True:
            event = await queue.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        list_event_broker.unsubscribe(list_id, queue)
