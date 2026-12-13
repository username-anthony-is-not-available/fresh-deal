from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.auth_endpoints import (
    ActorContext,
    get_actor_context,
    get_optional_actor_context,
)
from app.core.config import settings
from app.core.db import get_async_session
from app.models.all_models import (
    Feedback,
    ShoppingList,
    ShoppingListCollaborator,
    ShoppingListItem,
    Store,
    utc_now,
)
from app.schemas import (
    BasketComparisonResponse,
    BulkItemsCreate,
    CartMatchRequest,
    CartMatchResponse,
    CompleteTripRequest,
    FeedbackRead,
    ItemMatchFeedbackCreate,
    SavingsSummaryRead,
    ShoppingListCreate,
    ShoppingListItemRead,
    ShoppingListItemUpdate,
    ShoppingListRead,
    ShoppingListUpdate,
    StoreRead,
)
from app.services.basket_comparison_service import (
    BasketComparisonService,
    ensure_list_access,
    parse_bulk_lines,
    parse_raw_item_text,
)
from app.services.collaboration_service import list_event_broker
from app.services.geospatial_service import GeospatialService
from app.services.ingredient_matching_service import ingredient_matching_service
from app.services.unit_pricing import infer_aisle_category

router = APIRouter()


async def _serialize_list(
    session: AsyncSession, sl: ShoppingList, role: str = "owner"
) -> ShoppingListRead:
    items_res = await session.execute(
        select(ShoppingListItem)
        .where(ShoppingListItem.list_id == sl.id)
        .order_by(ShoppingListItem.id)
    )
    items = items_res.scalars().all()
    collab_res = await session.execute(
        select(ShoppingListCollaborator).where(ShoppingListCollaborator.list_id == sl.id)
    )
    collabs = collab_res.scalars().all()
    return ShoppingListRead(
        id=sl.id,
        owner_id=sl.owner_id,
        guest_session_token=sl.guest_session_token,
        name=sl.name,
        is_archived=sl.is_archived,
        selected_store_ids=list(sl.selected_store_ids or []),
        role=role,
        items=[ShoppingListItemRead.model_validate(i) for i in items],
        collaborators=collabs,
        created_at=sl.created_at,
        updated_at=sl.updated_at,
    )


@router.get("/stores/nearby", response_model=List[StoreRead])
async def get_nearby_stores(
    postal_code: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    radius_km: Optional[float] = Query(default=None, gt=0),
    search: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
):
    """Return stores enriched with map coordinates and distance from postal code or lat/lon."""
    stmt = select(Store)
    if search:
        stmt = stmt.where(
            Store.name.ilike(f"%{search}%") | Store.chain.ilike(f"%{search}%")
        )
    stores = (await session.execute(stmt)).scalars().all()
    enriched = GeospatialService.list_nearby_stores(
        stores, postal_code=postal_code, lat=lat, lon=lon, radius_km=radius_km
    )
    return [StoreRead(**s) for s in enriched]


@router.post("/lists", response_model=ShoppingListRead)
async def create_shopping_list(
    payload: ShoppingListCreate,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    """Create a named shopping list (guests are limited to 1 active list)."""
    if actor.user is None:
        existing_stmt = select(ShoppingList).where(
            ShoppingList.guest_session_token == actor.guest_session_token,
            ShoppingList.is_archived == False,  # noqa: E712
        )
        existing_guest_lists = (await session.execute(existing_stmt)).scalars().all()
        if len(existing_guest_lists) >= settings.GUEST_MAX_ACTIVE_LISTS:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "ACCOUNT_REQUIRED",
                    "detail": "Create a free account to save multiple shopping lists.",
                },
            )

    sl = ShoppingList(
        owner_id=actor.user.id if actor.user else None,
        guest_session_token=None if actor.user else actor.guest_session_token,
        name=payload.name,
        selected_store_ids=payload.selected_store_ids,
    )
    session.add(sl)
    await session.flush()

    initial_items: List[Dict[str, Any]] = []
    if payload.raw_text:
        initial_items.extend(parse_bulk_lines(payload.raw_text))
    for item_in in payload.items:
        parsed = parse_raw_item_text(item_in.raw_text)
        if item_in.quantity is not None:
            parsed["quantity"] = item_in.quantity
        if item_in.unit:
            parsed["unit"] = item_in.unit
        if item_in.aisle_category:
            parsed["aisle_category"] = item_in.aisle_category
        initial_items.append(parsed)

    for p in initial_items:
        session.add(
            ShoppingListItem(
                list_id=sl.id,
                raw_text=p["raw_text"],
                normalized_name=p["normalized_name"],
                quantity=p["quantity"],
                unit=p["unit"],
                aisle_category=p["aisle_category"],
            )
        )

    await session.commit()
    await session.refresh(sl)
    return await _serialize_list(session, sl, role="owner")


@router.get("/lists", response_model=List[ShoppingListRead])
async def get_shopping_lists(
    include_archived: bool = False,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    """List shopping lists owned by, shared with, or created by the current actor."""
    lists_with_role: List[tuple[ShoppingList, str]] = []
    if actor.user is not None:
        owned_stmt = select(ShoppingList).where(ShoppingList.owner_id == actor.user.id)
        if not include_archived:
            owned_stmt = owned_stmt.where(ShoppingList.is_archived == False)  # noqa: E712
        owned = (await session.execute(owned_stmt.order_by(ShoppingList.updated_at.desc()))).scalars().all()
        seen_ids = set()
        for sl in owned:
            lists_with_role.append((sl, "owner"))
            seen_ids.add(sl.id)

        shared_stmt = (
            select(ShoppingList, ShoppingListCollaborator.role)
            .join(ShoppingListCollaborator, ShoppingList.id == ShoppingListCollaborator.list_id)
            .where(ShoppingListCollaborator.user_id == actor.user.id)
        )
        if not include_archived:
            shared_stmt = shared_stmt.where(ShoppingList.is_archived == False)  # noqa: E712
        for sl, role in (await session.execute(shared_stmt)).all():
            if sl.id not in seen_ids:
                lists_with_role.append((sl, role))
                seen_ids.add(sl.id)
    else:
        guest_stmt = select(ShoppingList).where(
            ShoppingList.guest_session_token == actor.guest_session_token
        )
        if not include_archived:
            guest_stmt = guest_stmt.where(ShoppingList.is_archived == False)  # noqa: E712
        guest_lists = (await session.execute(guest_stmt.order_by(ShoppingList.updated_at.desc()))).scalars().all()
        lists_with_role = [(sl, "owner") for sl in guest_lists]

    return [await _serialize_list(session, sl, role) for sl, role in lists_with_role]


@router.get("/lists/{list_id}", response_model=ShoppingListRead)
async def get_shopping_list(
    list_id: int,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, role = await ensure_list_access(session, list_id, actor, required_role="viewer")
    return await _serialize_list(session, sl, role=role)


@router.patch("/lists/{list_id}", response_model=ShoppingListRead)
async def update_shopping_list(
    list_id: int,
    payload: ShoppingListUpdate,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, role = await ensure_list_access(session, list_id, actor, required_role="editor")
    if payload.name is not None:
        sl.name = payload.name
    if payload.is_archived is not None:
        sl.is_archived = payload.is_archived
    if payload.selected_store_ids is not None:
        sl.selected_store_ids = payload.selected_store_ids
    sl.updated_at = utc_now()
    session.add(sl)
    await session.commit()
    await session.refresh(sl)
    await list_event_broker.publish(sl.id, "list_updated", {"name": sl.name, "selected_store_ids": sl.selected_store_ids})
    return await _serialize_list(session, sl, role=role)


@router.delete("/lists/{list_id}")
async def delete_shopping_list(
    list_id: int,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="owner")
    await session.delete(sl)
    await session.commit()
    return {"message": "Shopping list deleted", "list_id": list_id}


@router.post("/lists/{list_id}/items", response_model=List[ShoppingListItemRead])
async def add_shopping_list_items(
    list_id: int,
    payload: BulkItemsCreate,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="editor")
    parsed_entries: List[Dict[str, Any]] = []
    if payload.raw_text:
        parsed_entries.extend(parse_bulk_lines(payload.raw_text))
    if payload.items:
        for item_in in payload.items:
            parsed = parse_raw_item_text(item_in.raw_text)
            if item_in.quantity is not None:
                parsed["quantity"] = item_in.quantity
            if item_in.unit:
                parsed["unit"] = item_in.unit
            if item_in.aisle_category:
                parsed["aisle_category"] = item_in.aisle_category
            parsed_entries.append(parsed)

    if not parsed_entries:
        raise HTTPException(status_code=400, detail="Provide items or raw_text to add")

    created: List[ShoppingListItem] = []
    for p in parsed_entries:
        item = ShoppingListItem(
            list_id=sl.id,
            raw_text=p["raw_text"],
            normalized_name=p["normalized_name"],
            quantity=p["quantity"],
            unit=p["unit"],
            aisle_category=p["aisle_category"],
        )
        session.add(item)
        created.append(item)

    sl.checkout_links_cache = {}
    sl.updated_at = utc_now()
    session.add(sl)
    await session.commit()
    for item in created:
        await session.refresh(item)

    result = [ShoppingListItemRead.model_validate(i) for i in created]
    await list_event_broker.publish(sl.id, "item_added", {"items": [r.model_dump(mode="json") for r in result]})
    return result


@router.patch("/lists/{list_id}/items/{item_id}", response_model=ShoppingListItemRead)
async def update_shopping_list_item(
    list_id: int,
    item_id: int,
    payload: ShoppingListItemUpdate,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="editor")
    item = await session.get(ShoppingListItem, item_id)
    if not item or item.list_id != sl.id:
        raise HTTPException(status_code=404, detail="Shopping list item not found")

    if payload.raw_text is not None:
        item.raw_text = payload.raw_text
        item.normalized_name = ingredient_matching_service.normalize(payload.raw_text) or payload.raw_text.lower()
        if payload.aisle_category is None:
            item.aisle_category = infer_aisle_category(payload.raw_text)
    if payload.quantity is not None:
        item.quantity = payload.quantity
    if payload.unit is not None:
        item.unit = payload.unit
    if payload.aisle_category is not None:
        item.aisle_category = payload.aisle_category
    if payload.is_checked is not None:
        item.is_checked = payload.is_checked
    if payload.selected_sku_by_store is not None:
        merged = dict(item.selected_sku_by_store or {})
        merged.update({str(k): int(v) for k, v in payload.selected_sku_by_store.items()})
        item.selected_sku_by_store = merged

    item.updated_at = utc_now()
    sl.checkout_links_cache = {}
    sl.updated_at = utc_now()
    session.add(item)
    session.add(sl)
    await session.commit()
    await session.refresh(item)

    serialized = ShoppingListItemRead.model_validate(item)
    event_name = "item_checked" if payload.is_checked is not None else "item_updated"
    await list_event_broker.publish(sl.id, event_name, serialized.model_dump(mode="json"))
    return serialized


@router.delete("/lists/{list_id}/items/{item_id}")
async def delete_shopping_list_item(
    list_id: int,
    item_id: int,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="editor")
    item = await session.get(ShoppingListItem, item_id)
    if not item or item.list_id != sl.id:
        raise HTTPException(status_code=404, detail="Shopping list item not found")
    await session.delete(item)
    sl.checkout_links_cache = {}
    sl.updated_at = utc_now()
    session.add(sl)
    await session.commit()
    await list_event_broker.publish(sl.id, "item_deleted", {"item_id": item_id})
    return {"message": "Item deleted", "item_id": item_id}


@router.get("/lists/{list_id}/compare", response_model=BasketComparisonResponse)
async def compare_shopping_list(
    list_id: int,
    price_mode: Literal["shelf", "unit"] = "shelf",
    store_ids: Optional[List[int]] = Query(default=None),
    dietary: Optional[List[str]] = Query(default=None),
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="viewer")
    if store_ids and len(list(dict.fromkeys(store_ids))) > 5:
        raise HTTPException(status_code=400, detail="A maximum of 5 stores can be compared.")
    service = BasketComparisonService(session)
    return await service.compare_list(
        sl,
        store_ids=store_ids,
        price_mode=price_mode,
        user=actor.user,
        dietary_filters=dietary,
    )


@router.post("/lists/{list_id}/cart-match", response_model=CartMatchResponse)
async def cart_match_shopping_list_item(
    list_id: int,
    payload: CartMatchRequest,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="editor")
    service = BasketComparisonService(session)
    res = await service.cart_match(
        sl,
        source_store_id=payload.source_store_id,
        list_item_id=payload.list_item_id,
        selected_deal_id=payload.selected_deal_id,
    )
    await list_event_broker.publish(sl.id, "item_updated", {"item_id": payload.list_item_id, "selected_sku_by_store": res.updated_sku_by_store})
    return res


@router.post("/lists/{list_id}/complete-trip")
async def complete_shopping_trip(
    list_id: int,
    payload: CompleteTripRequest,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="editor")
    service = BasketComparisonService(session)
    return await service.complete_trip(
        sl,
        chosen_store_id=payload.chosen_store_id,
        actor=actor,
        comparison_baseline=payload.comparison_baseline,
    )


@router.get("/savings/summary", response_model=SavingsSummaryRead)
async def get_savings_summary(
    actor: ActorContext = Depends(get_optional_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    if actor.user is None and not actor.guest_session_token:
        return SavingsSummaryRead(total_saved_cents=0, total_saved_dollars=0.0, trips_count=0, recent_trips=[])
    service = BasketComparisonService(session)
    return await service.get_savings_summary(actor)


@router.post("/feedback/item-match", response_model=FeedbackRead)
async def report_item_match_issue(
    payload: ItemMatchFeedbackCreate,
    actor: ActorContext = Depends(get_optional_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    """One-click item/price match error reporting for authenticated users and guests."""
    fb = Feedback(
        user_id=actor.user.id if actor.user else None,
        guest_session_token=None if actor.user else actor.guest_session_token,
        deal_id=payload.deal_id,
        list_item_id=payload.list_item_id,
        issue_type=payload.issue_type,
        comment=payload.comment,
    )
    session.add(fb)
    await session.commit()
    await session.refresh(fb)
    return fb


@router.get("/feedback/item-match", response_model=List[FeedbackRead])
async def list_item_match_issues(
    actor: ActorContext = Depends(get_optional_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    stmt = select(Feedback).where(Feedback.issue_type.is_not(None)).order_by(Feedback.created_at.desc())
    if actor.user is not None:
        stmt = stmt.where(Feedback.user_id == actor.user.id)
    elif actor.guest_session_token:
        stmt = stmt.where(Feedback.guest_session_token == actor.guest_session_token)
    else:
        return []
    return (await session.execute(stmt)).scalars().all()
