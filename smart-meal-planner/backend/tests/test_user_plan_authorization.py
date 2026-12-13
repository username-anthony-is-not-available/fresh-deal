import json
from datetime import date, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.pool import StaticPool

from app.api.auth_endpoints import get_current_user
from app.core.db import get_async_session
from app.main import app
from app.models.all_models import MealPlan, User


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        yield db
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session):
    app.dependency_overrides[get_async_session] = lambda: session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as test_client:
        yield test_client
    app.dependency_overrides.clear()


async def create_users(session):
    owner = User(
        email="owner@example.com",
        hashed_password="password",
        postal_code="H1A 1A1",
        household_size=2,
    )
    other = User(
        email="other@example.com",
        hashed_password="password",
        postal_code="H2B 2B2",
        household_size=4,
    )
    session.add_all([owner, other])
    await session.commit()
    await session.refresh(owner)
    await session.refresh(other)
    return owner, other


def use_user(user):
    app.dependency_overrides[get_current_user] = lambda: user


@pytest.mark.asyncio
async def test_profile_owner_allowed_other_user_denied(client, session):
    owner, other = await create_users(session)

    use_user(owner)
    owner_response = await client.get(f"/api/users/{owner.id}")
    assert owner_response.status_code == 200
    assert owner_response.json()["id"] == owner.id

    owner_update = await client.patch(
        f"/api/users/{owner.id}", json={"household_size": 3}
    )
    assert owner_update.status_code == 200
    assert owner_update.json()["household_size"] == 3

    denied_response = await client.get(f"/api/users/{other.id}")
    assert denied_response.status_code == 403

    denied_update = await client.patch(
        f"/api/users/{other.id}", json={"household_size": 99}
    )
    assert denied_update.status_code == 403

    use_user(other)
    other_response = await client.get(f"/api/users/{other.id}")
    assert other_response.status_code == 200


@pytest.mark.asyncio
async def test_plan_owner_allowed_other_user_denied(client, session):
    owner, other = await create_users(session)
    session.add(
        MealPlan(
            user_id=owner.id,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=6),
            content_json=json.dumps({"meal_plan": []}),
        )
    )
    await session.commit()

    use_user(owner)
    owner_response = await client.get(f"/api/plans/{owner.id}/latest")
    assert owner_response.status_code == 200
    assert owner_response.json()["meal_plan"] == []

    denied_response = await client.get(f"/api/plans/{other.id}/latest")
    assert denied_response.status_code == 403

    denied_generate = await client.post(
        "/api/plans/generate", params={"user_id": other.id}
    )
    assert denied_generate.status_code == 403

    regenerate_body = {
        "user_id": other.id,
        "day": "Monday",
        "type": "dinner",
        "dietary_preferences": [],
        "existing_meals": [],
    }
    denied_regenerate = await client.post(
        "/api/plans/regenerate-meal", json=regenerate_body
    )
    assert denied_regenerate.status_code == 403
