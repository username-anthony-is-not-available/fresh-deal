import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.all_models import Store, User


@pytest.mark.asyncio
async def test_checkout_handoff_caching_and_providers(
    client: AsyncClient, session: AsyncSession
):
    store_maxi = Store(name="Maxi", chain="Maxi", postal_code="H4T1V6")
    session.add(store_maxi)
    await session.commit()

    guest_headers = {"X-Guest-Session-Token": "checkout-guest-1"}
    res = await client.post(
        "/api/lists",
        json={
            "name": "Checkout List",
            "selected_store_ids": [store_maxi.id],
            "raw_text": "2 L milk\n1 bread",
        },
        headers=guest_headers,
    )
    list_id = res.json()["id"]

    # Instacart first call (uncached), second call (cached)
    ic1 = await client.post(
        f"/api/lists/{list_id}/checkout-link",
        json={"provider": "instacart", "store_id": store_maxi.id},
        headers=guest_headers,
    )
    assert ic1.status_code == 200
    d1 = ic1.json()
    assert d1["provider"] == "instacart"
    assert d1["cached"] is False
    assert d1["line_items_count"] == 2
    assert "instacart" in d1["url"]

    ic2 = await client.post(
        f"/api/lists/{list_id}/checkout-link",
        json={"provider": "instacart", "store_id": store_maxi.id},
        headers=guest_headers,
    )
    assert ic2.status_code == 200
    assert ic2.json()["cached"] is True

    # PC Express & Voila
    pce = await client.post(
        f"/api/lists/{list_id}/checkout-link",
        json={"provider": "pc_express", "store_id": store_maxi.id},
        headers=guest_headers,
    )
    assert pce.status_code == 200
    assert "maxi.ca" in pce.json()["url"]

    voila = await client.post(
        f"/api/lists/{list_id}/checkout-link",
        json={"provider": "voila"},
        headers=guest_headers,
    )
    assert voila.status_code == 200
    assert "voila.ca" in voila.json()["url"]


@pytest.mark.asyncio
async def test_list_sharing_and_collaborator_permissions(
    client: AsyncClient, session: AsyncSession
):
    owner = User(email="owner@example.com", hashed_password="pw", postal_code="H4T1V6", household_size=2)
    partner = User(email="partner@example.com", hashed_password="pw", postal_code="H4T1V6", household_size=2)
    session.add_all([owner, partner])
    await session.commit()

    owner_headers = {"Authorization": f"Bearer {create_access_token(subject=owner.id)}"}
    partner_headers = {"Authorization": f"Bearer {create_access_token(subject=partner.id)}"}

    # Create list as owner
    create_res = await client.post(
        "/api/lists",
        json={"name": "Household Groceries", "raw_text": "1 milk"},
        headers=owner_headers,
    )
    list_id = create_res.json()["id"]

    # Share list
    share_res = await client.post(
        f"/api/lists/{list_id}/share",
        json={"role": "editor"},
        headers=owner_headers,
    )
    assert share_res.status_code == 200
    invite_token = share_res.json()["invite_token"]

    # Partner joins via invite token
    join_res = await client.post(
        f"/api/lists/join/{invite_token}",
        headers=partner_headers,
    )
    assert join_res.status_code == 200
    assert join_res.json()["list_id"] == list_id

    # Partner can add an item as editor
    add_res = await client.post(
        f"/api/lists/{list_id}/items",
        json={"raw_text": "1 dozen eggs"},
        headers=partner_headers,
    )
    assert add_res.status_code == 200

    # Owner views collaborators and downgrades partner to viewer
    collabs_res = await client.get(f"/api/lists/{list_id}/collaborators", headers=owner_headers)
    assert collabs_res.status_code == 200
    collab_id = collabs_res.json()[0]["id"]

    patch_res = await client.patch(
        f"/api/lists/{list_id}/collaborators/{collab_id}",
        json={"role": "viewer"},
        headers=owner_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["role"] == "viewer"

    # Viewer cannot add items
    denied_res = await client.post(
        f"/api/lists/{list_id}/items",
        json={"raw_text": "butter"},
        headers=partner_headers,
    )
    assert denied_res.status_code == 403

    # Owner removes collaborator
    del_collab = await client.delete(
        f"/api/lists/{list_id}/collaborators/{collab_id}",
        headers=owner_headers,
    )
    assert del_collab.status_code == 200


@pytest.mark.asyncio
async def test_copyable_checkout_instacart_api_mock_and_event_broker(
    client: AsyncClient, session: AsyncSession, monkeypatch
):
    from app.core.config import settings
    from app.services.collaboration_service import list_event_broker
    import httpx

    store = Store(name="Loblaws", chain="Loblaws", postal_code="H4T1V6")
    user = User(email="collab_ic@example.com", hashed_password="pw", postal_code="H4T1V6", household_size=2)
    session.add_all([store, user])
    await session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=user.id)}"}
    res = await client.post(
        "/api/lists",
        json={"name": "IC List", "selected_store_ids": [store.id], "raw_text": "2 L milk"},
        headers=headers,
    )
    lid = res.json()["id"]

    # Copyable provider
    cp = await client.post(
        f"/api/lists/{lid}/checkout-link",
        json={"provider": "copyable"},
        headers=headers,
    )
    assert cp.status_code == 200
    assert cp.json()["url"] is None
    assert "milk" in cp.json()["fallback_text"]

    # Mock Instacart IDP API call when INSTACART_API_KEY is set
    class FakeResp:
        status_code = 200

        def json(self):
            return {"products_link_url": "https://connect.dev.instacart.tools/lists/mock123"}

    class FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **kw):
            return FakeResp()

    monkeypatch.setattr(settings, "INSTACART_API_KEY", "test-ic-key")
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    ic = await client.post(
        f"/api/lists/{lid}/checkout-link",
        json={"provider": "instacart", "store_id": store.id},
        headers=headers,
    )
    assert ic.status_code == 200
    assert ic.json()["url"] == "https://connect.dev.instacart.tools/lists/mock123"

    # Guest cannot share list
    g_res = await client.post(
        f"/api/lists/{lid}/share",
        json={"role": "editor"},
        headers={"X-Guest-Session-Token": "guest-no-share"},
    )
    assert g_res.status_code == 403

    # Event broker subscribe/publish/unsubscribe
    q = list_event_broker.subscribe(lid)
    await list_event_broker.publish(lid, "item_added", {"count": 1})
    evt = q.get_nowait()
    assert evt["type"] == "item_added"
    list_event_broker.unsubscribe(lid, q)

