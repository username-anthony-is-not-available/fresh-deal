import pytest
from datetime import date, timedelta
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.all_models import Deal, Product, Store, User
from app.services.unit_pricing import (
    compute_unit_price_per_100,
    extract_brand,
    infer_aisle_category,
    parse_package_size,
)


@pytest.mark.asyncio
async def test_unit_pricing_helpers():
    assert parse_package_size("Natrel Milk 2 L") == (2000.0, "ml")
    assert parse_package_size("12 x 355 mL Soda") == (4260.0, "ml")
    assert parse_package_size("Yogurt 750g") == (750.0, "g")
    assert parse_package_size("Eggs 12 pack") == (12.0, "ea")
    assert compute_unit_price_per_100(5.00, 500.0, "g") == 1.00
    assert compute_unit_price_per_100(4.00, 2000.0, "ml") == 0.20
    assert compute_unit_price_per_100(3.60, 12.0, "ea") == 0.30
    assert extract_brand("Natrel Fine Filtered Milk 2L") == "Natrel"
    assert infer_aisle_category("Chicken Breast") == "Meat & Seafood"


@pytest.mark.asyncio
async def test_guest_list_compare_sku_swap_cart_match_and_savings(
    client: AsyncClient, session: AsyncSession
):
    today = date.today()
    s1 = Store(name="Maxi St-Laurent", chain="Maxi", postal_code="H4T1V6")
    s2 = Store(name="IGA Decarie", chain="IGA", postal_code="H4B1K1")
    session.add_all([s1, s2])
    await session.flush()

    p_milk_natrel = Product(
        name="Natrel Organic Milk 2L", category="Dairy & Eggs", unit_type="L", brand="Natrel"
    )
    p_milk_quebon = Product(
        name="Quebon Milk 2L", category="Dairy & Eggs", unit_type="L", brand="Quebon"
    )
    p_milk_iga = Product(
        name="Natrel Organic Milk 2L", category="Dairy & Eggs", unit_type="L", brand="Natrel"
    )
    p_eggs = Product(
        name="Large Eggs 12 pack", category="Dairy & Eggs", unit_type="pack", brand="Compliments"
    )
    session.add_all([p_milk_natrel, p_milk_quebon, p_milk_iga, p_eggs])
    await session.flush()

    d_quebon_maxi = Deal(
        product_id=p_milk_quebon.id,
        store_id=s1.id,
        price=4.50,
        original_price=5.50,
        discount_pct=18,
        valid_from=today,
        valid_until=today + timedelta(days=7),
        price_type="flyer",
        package_size_value=2000.0,
        package_size_unit="ml",
        unit_price_per_100=0.23,
        brand="Quebon",
        aisle_category="Dairy & Eggs",
    )
    d_natrel_maxi = Deal(
        product_id=p_milk_natrel.id,
        store_id=s1.id,
        price=6.00,
        original_price=6.50,
        discount_pct=8,
        valid_from=today,
        valid_until=today + timedelta(days=7),
        price_type="shelf",
        package_size_value=2000.0,
        package_size_unit="ml",
        unit_price_per_100=0.30,
        brand="Natrel",
        aisle_category="Dairy & Eggs",
    )
    d_natrel_iga = Deal(
        product_id=p_milk_iga.id,
        store_id=s2.id,
        price=5.49,
        original_price=6.49,
        discount_pct=15,
        valid_from=today,
        valid_until=today + timedelta(days=7),
        price_type="flyer",
        package_size_value=2000.0,
        package_size_unit="ml",
        unit_price_per_100=0.27,
        brand="Natrel",
        aisle_category="Dairy & Eggs",
    )
    d_eggs_iga = Deal(
        product_id=p_eggs.id,
        store_id=s2.id,
        price=3.99,
        original_price=4.49,
        discount_pct=11,
        valid_from=today,
        valid_until=today + timedelta(days=7),
        price_type="shelf",
        package_size_value=12.0,
        package_size_unit="ea",
        unit_price_per_100=0.33,
        brand="Compliments",
        aisle_category="Dairy & Eggs",
    )
    session.add_all([d_quebon_maxi, d_natrel_maxi, d_natrel_iga, d_eggs_iga])
    await session.commit()

    guest_headers = {"X-Guest-Session-Token": "guest-tok-abc123"}

    # 1. Nearby stores endpoint returns coordinates & distance
    nearby_res = await client.get("/api/stores/nearby?postal_code=H4T1V6")
    assert nearby_res.status_code == 200
    assert len(nearby_res.json()) == 2
    assert nearby_res.json()[0]["latitude"] is not None

    # 2. Guest creates list with raw pasted text
    create_res = await client.post(
        "/api/lists",
        json={
            "name": "Guest Weekly",
            "selected_store_ids": [s1.id, s2.id],
            "raw_text": "1 milk 2L\n1 eggs",
        },
        headers=guest_headers,
    )
    assert create_res.status_code == 200
    list_data = create_res.json()
    list_id = list_data["id"]
    assert len(list_data["items"]) == 2
    milk_item_id = list_data["items"][0]["id"]

    # 3. Guest cannot create a 2nd list (receives ACCOUNT_REQUIRED)
    second_res = await client.post(
        "/api/lists",
        json={"name": "Second List"},
        headers=guest_headers,
    )
    assert second_res.status_code == 403
    assert second_res.json()["detail"]["code"] == "ACCOUNT_REQUIRED"

    # 4. Compare in shelf & unit price modes
    comp_shelf = await client.get(f"/api/lists/{list_id}/compare?price_mode=shelf", headers=guest_headers)
    assert comp_shelf.status_code == 200
    comp_data = comp_shelf.json()
    assert comp_data["price_mode"] == "shelf"
    assert len(comp_data["stores"]) == 2
    assert any(st["is_best"] for st in comp_data["stores"])

    comp_unit = await client.get(f"/api/lists/{list_id}/compare?price_mode=unit", headers=guest_headers)
    assert comp_unit.status_code == 200
    assert comp_unit.json()["price_mode"] == "unit"

    # 5. Cart Match cross-store sync when selecting Natrel Organic Milk at Maxi
    cm_res = await client.post(
        f"/api/lists/{list_id}/cart-match",
        json={
            "source_store_id": s1.id,
            "list_item_id": milk_item_id,
            "selected_deal_id": d_natrel_maxi.id,
        },
        headers=guest_headers,
    )
    assert cm_res.status_code == 200
    cm_data = cm_res.json()
    assert cm_data["updated_sku_by_store"][str(s1.id)] == d_natrel_maxi.id
    assert cm_data["updated_sku_by_store"][str(s2.id)] == d_natrel_iga.id

    # 6. Item-level error reporting
    fb_res = await client.post(
        "/api/feedback/item-match",
        json={
            "deal_id": d_natrel_maxi.id,
            "list_item_id": milk_item_id,
            "issue_type": "wrong_price",
            "comment": "Shelf tag showed $5.79",
        },
        headers=guest_headers,
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["issue_type"] == "wrong_price"

    # 7. Complete trip + Guest Migration on signup
    trip_res = await client.post(
        f"/api/lists/{list_id}/complete-trip",
        json={"chosen_store_id": s1.id, "comparison_baseline": "max"},
        headers=guest_headers,
    )
    assert trip_res.status_code == 200

    reg_res = await client.post(
        "/auth/register",
        json={
            "email": "migrated_guest@example.com",
            "password": "password123",
            "postal_code": "H4T1V6",
            "household_size": 2,
            "dietary_preferences": [],
            "guest_session_token": "guest-tok-abc123",
        },
    )
    assert reg_res.status_code == 200
    user_id = reg_res.json()["id"]
    token = create_access_token(subject=user_id)
    auth_headers = {"Authorization": f"Bearer {token}"}

    # Migrated user now owns the list and can create a 2nd list
    lists_res = await client.get("/api/lists", headers=auth_headers)
    assert lists_res.status_code == 200
    assert any(l["id"] == list_id for l in lists_res.json())

    second_auth_res = await client.post(
        "/api/lists",
        json={"name": "BBQ List"},
        headers=auth_headers,
    )
    assert second_auth_res.status_code == 200


@pytest.mark.asyncio
async def test_brand_preferences_and_dietary_filtering_in_compare(
    client: AsyncClient, session: AsyncSession
):
    today = date.today()
    user = User(
        email="brandpref@example.com",
        hashed_password="pw",
        postal_code="H4T1V6",
        household_size=2,
        preferred_brands_json='["Liberté"]',
        avoided_brands_json='["Generic"]',
    )
    store = Store(name="Metro", chain="Metro", postal_code="H4T1V6")
    session.add_all([user, store])
    await session.flush()

    p1 = Product(name="Generic Greek Yogurt 750g", category="Dairy & Eggs", unit_type="g", brand="Generic")
    p2 = Product(name="Liberté Greek Yogurt 750g", category="Dairy & Eggs", unit_type="g", brand="Liberté")
    session.add_all([p1, p2])
    await session.flush()

    d1 = Deal(
        product_id=p1.id, store_id=store.id, price=3.99, valid_from=today, valid_until=today + timedelta(days=7),
        brand="Generic", package_size_value=750.0, package_size_unit="g", unit_price_per_100=0.53
    )
    d2 = Deal(
        product_id=p2.id, store_id=store.id, price=5.49, valid_from=today, valid_until=today + timedelta(days=7),
        brand="Liberté", package_size_value=750.0, package_size_unit="g", unit_price_per_100=0.73
    )
    session.add_all([d1, d2])
    await session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=user.id)}"}
    res = await client.post(
        "/api/lists",
        json={"name": "Pref List", "selected_store_ids": [store.id], "raw_text": "greek yogurt"},
        headers=headers,
    )
    lid = res.json()["id"]

    cmp_res = await client.get(f"/api/lists/{lid}/compare", headers=headers)
    assert cmp_res.status_code == 200
    item_cmp = cmp_res.json()["items"][0]
    rec = item_cmp["matches_by_store"][str(store.id)]["recommended"]
    assert rec["brand"] == "Liberté"
    assert rec["is_preferred_brand"] is True


@pytest.mark.asyncio
async def test_shopping_list_crud_item_crud_savings_summary_and_unit_edge_cases(
    client: AsyncClient, session: AsyncSession
):
    # Unit pricing edge cases
    assert parse_package_size("1 lb beef") == (453.59, "g")
    assert parse_package_size("16 oz pasta") == (453.59, "g")
    assert parse_package_size("2 dozen eggs") == (24.0, "ea")
    assert parse_package_size("dozen eggs") == (12.0, "ea")
    assert parse_package_size("soda", "kg") == (1000.0, "g")
    assert parse_package_size("soda", "lb") == (453.59, "g")
    assert parse_package_size("soda", "100g") == (100.0, "g")
    assert parse_package_size("soda", "g") == (100.0, "g")
    assert parse_package_size("soda", "L") == (1000.0, "ml")
    assert parse_package_size("soda", "ml") == (100.0, "ml")
    assert parse_package_size("soda", "each") == (1.0, "ea")
    assert parse_package_size("unknown", None) == (None, None)
    assert compute_unit_price_per_100(None, 100.0, "g") is None
    assert compute_unit_price_per_100(5.0, None, "g") is None
    assert compute_unit_price_per_100(5.0, 10.0, "unknown") is None
    assert extract_brand("Unbranded Apples") is None
    assert infer_aisle_category("Mystery", "Produce") == "Produce"
    assert infer_aisle_category("Mystery", "Fruits") == "Produce"
    assert infer_aisle_category("Mystery", "Seafood") == "Meat & Seafood"
    assert infer_aisle_category("Mystery", None) == "Grocery"

    # Auth user CRUD + item CRUD + savings summary + error guards
    user = User(email="crud_list@example.com", hashed_password="pw", postal_code="H4T1V6", household_size=2)
    s1 = Store(name="Maxi", chain="Maxi", postal_code="H4T1V6")
    session.add_all([user, s1])
    await session.flush()
    prod = Product(name="Vegan Oat Milk 1L", category="Beverages", unit_type="L")
    session.add(prod)
    await session.flush()
    session.add(Deal(product_id=prod.id, store_id=s1.id, price=3.49, valid_from=date.today(), valid_until=date.today() + timedelta(days=5)))
    await session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=user.id)}"}
    res = await client.post(
        "/api/lists",
        json={"name": "CRUD List", "selected_store_ids": [s1.id], "items": [{"raw_text": "1 L milk", "quantity": 1, "unit": "L"}]},
        headers=headers,
    )
    assert res.status_code == 200
    lid = res.json()["id"]

    get_res = await client.get(f"/api/lists/{lid}", headers=headers)
    assert get_res.status_code == 200

    patch_res = await client.patch(f"/api/lists/{lid}", json={"name": "Renamed CRUD List", "selected_store_ids": [s1.id]}, headers=headers)
    assert patch_res.json()["name"] == "Renamed CRUD List"

    add_res = await client.post(f"/api/lists/{lid}/items", json={"raw_text": "2 kg apples\n1 bread"}, headers=headers)
    assert add_res.status_code == 200
    item_id = add_res.json()[0]["id"]

    upd_res = await client.patch(
        f"/api/lists/{lid}/items/{item_id}",
        json={"raw_text": "3 kg apples", "quantity": 3, "unit": "kg", "is_checked": True},
        headers=headers,
    )
    assert upd_res.json()["is_checked"] is True

    # Compare with dietary filter
    cmp_res = await client.get(f"/api/lists/{lid}/compare?dietary=vegan", headers=headers)
    assert cmp_res.status_code == 200

    # Complete trip & fetch savings summary
    trip_res = await client.post(f"/api/lists/{lid}/complete-trip", json={"chosen_store_id": s1.id}, headers=headers)
    assert trip_res.status_code == 200
    sav_res = await client.get("/api/savings/summary", headers=headers)
    assert sav_res.status_code == 200
    assert sav_res.json()["trips_count"] >= 1

    # Item match report list
    await client.post("/api/feedback/item-match", json={"issue_type": "bad_match", "list_item_id": item_id}, headers=headers)
    rep_list = await client.get("/api/feedback/item-match", headers=headers)
    assert len(rep_list.json()) >= 1

    # Delete item & delete list
    del_item = await client.delete(f"/api/lists/{lid}/items/{item_id}", headers=headers)
    assert del_item.status_code == 200
    del_list = await client.delete(f"/api/lists/{lid}", headers=headers)
    assert del_list.status_code == 200
    missing_list = await client.get(f"/api/lists/{lid}", headers=headers)
    assert missing_list.status_code == 404

