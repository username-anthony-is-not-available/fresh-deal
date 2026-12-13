from dataclasses import dataclass
from fastapi import APIRouter, Depends, HTTPException, Request, Header, Cookie
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlmodel import select
from jose import JWTError, jwt
from app.core.config import settings
from app.core.db import get_async_session
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.all_models import User, ShoppingList, SavingsLedger, Feedback
from app.schemas import GuestMigrateRequest, GuestMigrateResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.limiter import limiter
from typing import Optional, List
import json

router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login/access-token")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="/auth/login/access-token", auto_error=False)


class TokenData(BaseModel):
    id: Optional[str] = None


@dataclass
class ActorContext:
    user: Optional[User] = None
    guest_session_token: Optional[str] = None

    @property
    def is_authenticated(self) -> bool:
        return self.user is not None

    @property
    def actor_key(self) -> str:
        if self.user is not None:
            return f"user:{self.user.id}"
        return f"guest:{self.guest_session_token}"


class UserCreate(BaseModel):
    email: str
    password: str
    postal_code: str
    household_size: int
    dietary_preferences: List[str]
    allergies: List[str] = []
    guest_session_token: Optional[str] = None
    ui_language: str = "en"
    assistant_language: str = "en"


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_async_session)
):
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        token_data = TokenData(id=user_id)
    except JWTError:
        raise credentials_exception
    user = await session.get(User, int(token_data.id))
    if user is None:
        raise credentials_exception
    return user


async def get_current_user_optional(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    session: AsyncSession = Depends(get_async_session)
) -> Optional[User]:
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            return None
        user = await session.get(User, int(user_id))
        return user
    except JWTError:
        return None


async def get_optional_actor_context(
    current_user: Optional[User] = Depends(get_current_user_optional),
    x_guest_session_token: Optional[str] = Header(default=None, alias="X-Guest-Session-Token"),
    fresh_deal_guest_token: Optional[str] = Cookie(default=None),
) -> ActorContext:
    guest_token = (x_guest_session_token or fresh_deal_guest_token or "").strip() or None
    return ActorContext(user=current_user, guest_session_token=guest_token)


async def get_actor_context(
    actor: ActorContext = Depends(get_optional_actor_context),
) -> ActorContext:
    if actor.user is None and not actor.guest_session_token:
        raise HTTPException(
            status_code=401,
            detail="Authentication or X-Guest-Session-Token header required",
        )
    return actor


async def migrate_guest_data(
    session: AsyncSession, user: User, guest_session_token: str
) -> GuestMigrateResponse:
    token = (guest_session_token or "").strip()
    if not token:
        return GuestMigrateResponse()

    list_res = await session.execute(
        select(ShoppingList).where(ShoppingList.guest_session_token == token)
    )
    guest_lists = list_res.scalars().all()
    migrated_list_ids: List[int] = []
    for sl in guest_lists:
        sl.owner_id = user.id
        sl.guest_session_token = None
        session.add(sl)
        if sl.id is not None:
            migrated_list_ids.append(sl.id)

    savings_res = await session.execute(
        select(SavingsLedger).where(SavingsLedger.guest_session_token == token)
    )
    guest_savings = savings_res.scalars().all()
    additional_cents = 0
    for entry in guest_savings:
        entry.user_id = user.id
        entry.guest_session_token = None
        additional_cents += int(round((entry.saved_amount or 0.0) * 100))
        session.add(entry)
    if additional_cents > 0:
        user.total_saved_cents = (user.total_saved_cents or 0) + additional_cents
        session.add(user)

    fb_res = await session.execute(
        select(Feedback).where(Feedback.guest_session_token == token)
    )
    guest_feedback = fb_res.scalars().all()
    for fb in guest_feedback:
        fb.user_id = user.id
        fb.guest_session_token = None
        session.add(fb)

    await session.commit()
    return GuestMigrateResponse(
        migrated_list_ids=migrated_list_ids,
        migrated_savings_count=len(guest_savings),
        migrated_feedback_count=len(guest_feedback),
    )


@router.post("/register", response_model=User, summary="Register a new user")
async def register(user_in: UserCreate, session: AsyncSession = Depends(get_async_session)):
    """
    Create a new user account, optionally migrating a guest session's lists & savings.
    """
    result = await session.execute(select(User).where(User.email == user_in.email))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Email already registered")
    hashed_password = get_password_hash(user_in.password)
    user = User(
        email=user_in.email,
        hashed_password=hashed_password,
        postal_code=user_in.postal_code,
        household_size=user_in.household_size,
        dietary_preferences_json=json.dumps(user_in.dietary_preferences),
        allergies_json=json.dumps(user_in.allergies),
        ui_language=user_in.ui_language if user_in.ui_language in ("en", "fr") else "en",
        assistant_language=user_in.assistant_language if user_in.assistant_language in ("en", "fr") else "en",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    if user_in.guest_session_token:
        await migrate_guest_data(session, user, user_in.guest_session_token)
        await session.refresh(user)
    return user


@router.post("/migrate-guest", response_model=GuestMigrateResponse, summary="Migrate guest session lists into authenticated user")
async def migrate_guest_endpoint(
    payload: GuestMigrateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    return await migrate_guest_data(session, current_user, payload.guest_session_token)


@router.post("/login/access-token", summary="User login")
@limiter.limit("10/minute")
async def login(
    request: Request, session: AsyncSession = Depends(get_async_session), form_data: OAuth2PasswordRequestForm = Depends()
):
    """
    Authenticate a user and return a JWT access token.
    """
    result = await session.execute(select(User).where(User.email == form_data.username))
    user = result.scalars().first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=400, detail="Incorrect email or password"
        )
    access_token = create_access_token(subject=user.id)
    return {"access_token": access_token, "token_type": "bearer"}
