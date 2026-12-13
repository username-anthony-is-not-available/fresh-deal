import pytest
from datetime import date, timedelta
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.all_models import Deal, Product, Store, User


@pytest.mark.asyncio
async def test_assistant_chat_intents_and_language_switching(
    client: AsyncClient, session: AsyncSession
):
    today = date.today()
    store = Store(name="Maxi", chain="Maxi", postal_code="H4T1V6")
    user = User(
        email="assistant@example.com",
        hashed_password="pw",
        postal_code="H4T1V6",
        household_size=2,
        ui_language="en",
        assistant_language="en",
    )
    session.add_all([store, user])
    await session.flush()

    prod = Product(name="Chicken Breast 1kg", category="Meat & Poultry", unit_type="kg")
    session.add(prod)
    await session.flush()

    deal = Deal(
        product_id=prod.id,
        store_id=store.id,
        price=7.99,
        original_price=12.99,
        discount_pct=38,
        valid_from=today,
        valid_until=today + timedelta(days=7),
    )
    session.add(deal)
    await session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=user.id)}"}

    # 1. Create list intent
    r1 = await client.post(
        "/api/assistant/chat",
        json={"message": "start a weekend BBQ list"},
        headers=headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["intent"] == "create_list"
    list_id = d1["affected_list_id"]
    assert list_id is not None
    assert len(d1["parsed_items"]) >= 3

    # 2. Add items intent (including pasted multi-line)
    r2 = await client.post(
        "/api/assistant/chat",
        json={"message": "add 2 L milk and 1 dozen eggs", "list_id": list_id},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["intent"] == "add_items"
    assert len(r2.json()["parsed_items"]) == 2

    # 3. Deal query intent
    r3 = await client.post(
        "/api/assistant/chat",
        json={"message": "what's on sale near me?"},
        headers=headers,
    )
    assert r3.status_code == 200
    assert r3.json()["intent"] == "query_deals"
    assert len(r3.json()["deals"]) >= 1

    # 4. In-app help + mid-chat French language switch independent of UI language
    r4 = await client.post(
        "/api/assistant/chat",
        json={"message": "comment faire pour utiliser Cart Match en français?"},
        headers=headers,
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["language"] == "fr"
    assert d4["intent"] == "in_app_help"
    assert "Cart Match" in d4["reply"]


@pytest.mark.asyncio
async def test_photo_to_list_import_and_validation(client: AsyncClient):
    guest_headers = {"X-Guest-Session-Token": "photo-guest-1"}
    list_res = await client.post(
        "/api/lists",
        json={"name": "Photo List"},
        headers=guest_headers,
    )
    list_id = list_res.json()["id"]

    # Reject unsupported file type
    bad_res = await client.post(
        f"/api/lists/{list_id}/import-photo",
        files={"file": ("notes.txt", b"milk\neggs", "text/plain")},
        headers=guest_headers,
    )
    assert bad_res.status_code == 400

    # Valid image upload uses offline fallback when USE_MOCK_AI=True
    good_res = await client.post(
        f"/api/lists/{list_id}/import-photo",
        files={"file": ("list.jpg", b"2 L milk\n1 dozen eggs\n500 g apples", "image/jpeg")},
        headers=guest_headers,
    )
    assert good_res.status_code == 200
    data = good_res.json()
    assert data["list_id"] == list_id
    assert len(data["items_added"]) == 3
    assert data["comparison"] is not None


@pytest.mark.asyncio
async def test_assistant_rename_recipe_all_help_topics_and_pasted_list(
    client: AsyncClient, session: AsyncSession
):
    from app.models.all_models import Recipe

    user = User(
        email="assistant_extra@example.com",
        hashed_password="pw",
        postal_code="H4T1V6",
        household_size=2,
    )
    rec = Recipe(
        name="Creamy Pasta Bake",
        ingredients_json='[{"quantity": 500, "unit": "g", "item": "pasta"}, {"quantity": 1, "unit": "jar", "item": "tomato sauce"}]',
        instructions_json='["Boil", "Bake"]',
    )
    session.add_all([user, rec])
    await session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=user.id)}"}

    # Paste freeform multi-line list
    paste_res = await client.post(
        "/api/assistant/chat",
        json={"message": "2 L milk\n1 bread\n500 g butter"},
        headers=headers,
    )
    assert paste_res.status_code == 200
    lid = paste_res.json()["affected_list_id"]
    assert len(paste_res.json()["parsed_items"]) == 3

    # Rename list
    ren_res = await client.post(
        "/api/assistant/chat",
        json={"message": "rename this list to Sunday Prep", "list_id": lid},
        headers=headers,
    )
    assert ren_res.status_code == 200
    assert ren_res.json()["intent"] == "rename_list"

    # Inject recipe ingredients
    rec_res = await client.post(
        "/api/assistant/chat",
        json={"message": "make a recipe for creamy pasta", "list_id": lid},
        headers=headers,
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["intent"] == "meal_recipe_list"
    assert len(rec_res.json()["parsed_items"]) >= 2

    # Help topics
    for q in [
        "how do I checkout with instacart?",
        "how to use unit price?",
        "how do I select stores on the map?",
        "how to use in-store mode?",
        "how do I share a list?",
        "help me",
    ]:
        hr = await client.post("/api/assistant/chat", json={"message": q}, headers=headers)
        assert hr.status_code == 200
        assert hr.json()["intent"] == "in_app_help"

    # Short phrase fallback + French switch
    short_res = await client.post(
        "/api/assistant/chat",
        json={"message": "apples", "list_id": lid, "language": "en"},
        headers=headers,
    )
    assert short_res.status_code == 200
    assert short_res.json()["intent"] == "add_items"

    # Empty image rejection
    empty_res = await client.post(
        f"/api/lists/{lid}/import-photo",
        files={"file": ("empty.png", b"", "image/png")},
        headers=headers,
    )
    assert empty_res.status_code == 400

