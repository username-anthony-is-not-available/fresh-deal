import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.auth_endpoints import ActorContext
from app.models.all_models import (
    Deal,
    Product,
    SavingsLedger,
    ShoppingList,
    ShoppingListCollaborator,
    ShoppingListItem,
    Store,
    User,
    utc_now,
)
from app.schemas import (
    BasketComparisonResponse,
    CartMatchResponse,
    ItemStoreComparison,
    SavingsLedgerRead,
    SavingsSummaryRead,
    SkuMatchOption,
    StoreBasketSummary,
    StoreItemMatches,
)
from app.services.ingredient_matching_service import ingredient_matching_service
from app.services.unit_pricing import (
    compute_unit_price_per_100,
    extract_brand,
    infer_aisle_category,
    parse_package_size,
)


ROLE_ORDER = {"viewer": 1, "editor": 2, "owner": 3}


def parse_raw_item_text(raw_text: str) -> Dict[str, Any]:
    """
    Parse a freeform shopping line (e.g., '2 kg chicken breast', '500g greek yogurt',
    '3x olive oil') into quantity, unit, normalized_name, and aisle_category.
    """
    cleaned = re.sub(r"^[\-\*\•\d\.\)\s]+(?=\w)", "", (raw_text or "").strip())
    if not cleaned:
        cleaned = (raw_text or "").strip()

    qty = 1.0
    unit = "ea"
    item_part = cleaned

    # Match leading quantity + optional unit: e.g. "2 kg chicken", "500g milk", "3x eggs"
    m = re.match(
        r"^(\d+(?:[.,]\d+)?)\s*(?:x\b|×\b)?\s*"
        r"(kg|g|lb|lbs|oz|ml|l|pack|packs|pk|dozen|douzaine|can|cans|bag|bags|bottle|bottles|ea|each)?\b\s*(?:of|de|d')?\s*(.+)$",
        cleaned,
        re.IGNORECASE,
    )
    if m and m.group(3):
        try:
            qty = float(m.group(1).replace(",", "."))
        except ValueError:
            qty = 1.0
        if m.group(2):
            unit = m.group(2).lower()
        item_part = m.group(3).strip()

    norm_name = ingredient_matching_service.normalize(item_part) or item_part.lower()
    aisle = infer_aisle_category(item_part)
    return {
        "raw_text": (raw_text or "").strip(),
        "normalized_name": norm_name,
        "quantity": qty if qty > 0 else 1.0,
        "unit": unit,
        "aisle_category": aisle,
    }


def parse_bulk_lines(raw_text: str) -> List[Dict[str, Any]]:
    """Split pasted/freeform multi-line or comma-separated shopping text into parsed item dicts."""
    if not raw_text:
        return []
    lines: List[str] = []
    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue
        if "," in line and len(line.splitlines()) == 1:
            for part in line.split(","):
                if part.strip():
                    lines.append(part.strip())
        else:
            lines.append(line)
    return [parse_raw_item_text(line) for line in lines if line.strip()]


async def ensure_list_access(
    session: AsyncSession,
    list_id: int,
    actor: ActorContext,
    required_role: str = "viewer",
) -> Tuple[ShoppingList, str]:
    """Verify actor owns, shares guest session, or collaborates on `list_id` with >= `required_role`."""
    sl = await session.get(ShoppingList, list_id)
    if not sl:
        raise HTTPException(status_code=404, detail="Shopping list not found")

    role: Optional[str] = None
    if actor.user is not None:
        if sl.owner_id == actor.user.id:
            role = "owner"
        else:
            collab_res = await session.execute(
                select(ShoppingListCollaborator).where(
                    ShoppingListCollaborator.list_id == list_id,
                    ShoppingListCollaborator.user_id == actor.user.id,
                )
            )
            collab = collab_res.scalars().first()
            if collab:
                role = collab.role
    elif actor.guest_session_token and sl.guest_session_token == actor.guest_session_token:
        role = "owner"

    if role is None:
        raise HTTPException(status_code=403, detail="Not authorized to access this shopping list")

    if ROLE_ORDER.get(role, 0) < ROLE_ORDER.get(required_role, 1):
        raise HTTPException(status_code=403, detail=f"Requires {required_role} permission")

    return sl, role


def _deal_to_sku_dict(deal: Deal, product: Product) -> Dict[str, Any]:
    size_val = deal.package_size_value
    size_unit = deal.package_size_unit
    if size_val is None or size_unit is None:
        size_val, size_unit = parse_package_size(product.name, product.unit_type)
    unit_price = deal.unit_price_per_100
    if unit_price is None:
        unit_price = compute_unit_price_per_100(deal.price, size_val, size_unit)
    brand = deal.brand or product.brand or extract_brand(product.name)
    upc = deal.upc or product.upc
    aisle = deal.aisle_category or product.aisle_category or infer_aisle_category(product.name, product.category)

    return {
        "deal_id": deal.id,
        "product_id": product.id,
        "store_id": deal.store_id,
        "name": product.name,
        "brand": brand,
        "upc": upc,
        "price": round(float(deal.price), 2),
        "original_price": round(float(deal.original_price), 2) if deal.original_price is not None else None,
        "price_type": deal.price_type or "flyer",
        "package_size_value": size_val,
        "package_size_unit": size_unit,
        "unit_price_per_100": unit_price,
        "discount_pct": deal.discount_pct,
        "loyalty_program": deal.loyalty_program,
        "loyalty_points": deal.loyalty_points,
        "image_url": deal.image_url,
        "aisle_category": aisle,
        "category": product.category,
    }


class BasketComparisonService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _resolve_stores(
        self, shopping_list: ShoppingList, requested_store_ids: Optional[List[int]] = None
    ) -> List[Store]:
        store_ids = requested_store_ids if requested_store_ids else (shopping_list.selected_store_ids or [])
        store_ids = list(dict.fromkeys(store_ids))[:5]

        if store_ids:
            res = await self.session.execute(select(Store).where(Store.id.in_(store_ids)))
            store_map = {s.id: s for s in res.scalars().all()}
            return [store_map[sid] for sid in store_ids if sid in store_map]

        res = await self.session.execute(select(Store).limit(5))
        return list(res.scalars().all())

    async def _load_store_candidates(self, store_ids: List[int]) -> Dict[int, List[Dict[str, Any]]]:
        if not store_ids:
            return {}
        today = date.today()
        stmt = (
            select(Deal, Product)
            .join(Product, Deal.product_id == Product.id)
            .where(Deal.store_id.in_(store_ids), Deal.valid_until >= today)
        )
        rows = (await self.session.execute(stmt)).all()
        if not rows:
            # Fallback to any available deals for stores if all dates are historical in test/seed DBs
            stmt = (
                select(Deal, Product)
                .join(Product, Deal.product_id == Product.id)
                .where(Deal.store_id.in_(store_ids))
            )
            rows = (await self.session.execute(stmt)).all()

        by_store: Dict[int, List[Dict[str, Any]]] = {sid: [] for sid in store_ids}
        for deal, product in rows:
            by_store.setdefault(deal.store_id, []).append(_deal_to_sku_dict(deal, product))
        return by_store

    async def compare_list(
        self,
        shopping_list: ShoppingList,
        store_ids: Optional[List[int]] = None,
        price_mode: str = "shelf",
        user: Optional[User] = None,
        dietary_filters: Optional[List[str]] = None,
    ) -> BasketComparisonResponse:
        stores = await self._resolve_stores(shopping_list, store_ids)
        resolved_ids = [s.id for s in stores if s.id is not None]

        items_res = await self.session.execute(
            select(ShoppingListItem)
            .where(ShoppingListItem.list_id == shopping_list.id)
            .order_by(ShoppingListItem.id)
        )
        list_items = items_res.scalars().all()

        candidates_by_store = await self._load_store_candidates(resolved_ids)
        preferred_brands = user.preferred_brands if user else []
        avoided_brands = user.avoided_brands if user else []
        effective_dietary = dietary_filters if dietary_filters is not None else (user.dietary_preferences if user else [])

        shelf_totals: Dict[int, float] = {sid: 0.0 for sid in resolved_ids}
        unit_totals: Dict[int, float] = {sid: 0.0 for sid in resolved_ids}
        matched_counts: Dict[int, int] = {sid: 0 for sid in resolved_ids}
        missing_counts: Dict[int, int] = {sid: 0 for sid in resolved_ids}

        item_comparisons: List[ItemStoreComparison] = []
        for item in list_items:
            selected_map = dict(item.selected_sku_by_store or {})
            matches_by_store: Dict[int, StoreItemMatches] = {}

            for sid in resolved_ids:
                store_cands = candidates_by_store.get(sid, [])
                ranked = ingredient_matching_service.rank_candidate_skus(
                    item.raw_text or item.normalized_name,
                    store_cands,
                    preferred_brands=preferred_brands,
                    avoided_brands=avoided_brands,
                    dietary_filters=effective_dietary,
                    top_k=6,
                )

                # Respect explicit SKU override even if outside top_k
                selected_deal_id = selected_map.get(str(sid))
                chosen_dict: Optional[Dict[str, Any]] = None
                if selected_deal_id is not None:
                    chosen_dict = next((c for c in store_cands if c["deal_id"] == selected_deal_id), None)

                if chosen_dict is None and ranked:
                    chosen_dict = ranked[0]

                alternatives_dicts = [
                    c for c in ranked if not chosen_dict or c["deal_id"] != chosen_dict["deal_id"]
                ][:5]

                if chosen_dict:
                    matched_counts[sid] += 1
                    item_shelf = round(float(chosen_dict["price"]) * float(item.quantity or 1.0), 2)
                    unit_val = chosen_dict.get("unit_price_per_100")
                    if unit_val is None:
                        unit_val = float(chosen_dict["price"])
                    item_unit = round(float(unit_val) * float(item.quantity or 1.0), 2)
                    shelf_totals[sid] += item_shelf
                    unit_totals[sid] += item_unit
                else:
                    missing_counts[sid] += 1

                matches_by_store[sid] = StoreItemMatches(
                    recommended=SkuMatchOption(**chosen_dict) if chosen_dict else None,
                    selected_deal_id=chosen_dict["deal_id"] if chosen_dict else None,
                    alternatives=[SkuMatchOption(**a) for a in alternatives_dicts],
                )

            item_comparisons.append(
                ItemStoreComparison(
                    list_item_id=item.id,
                    raw_text=item.raw_text,
                    normalized_name=item.normalized_name,
                    quantity=item.quantity,
                    unit=item.unit,
                    aisle_category=item.aisle_category,
                    is_checked=item.is_checked,
                    selected_sku_by_store={str(k): int(v) for k, v in selected_map.items()},
                    matches_by_store=matches_by_store,
                )
            )

        # Determine best store for shelf mode and unit mode (favoring highest coverage, then lowest total)
        best_shelf_id: Optional[int] = None
        best_unit_id: Optional[int] = None
        if resolved_ids and list_items:
            best_shelf_id = min(
                resolved_ids,
                key=lambda sid: (missing_counts[sid], round(shelf_totals[sid], 2)),
            )
            best_unit_id = min(
                resolved_ids,
                key=lambda sid: (missing_counts[sid], round(unit_totals[sid], 2)),
            )

        active_best_id = best_unit_id if price_mode == "unit" else best_shelf_id

        summaries: List[StoreBasketSummary] = []
        for s in stores:
            sid = s.id
            summaries.append(
                StoreBasketSummary(
                    store_id=sid,
                    store_name=s.name,
                    chain=s.chain,
                    shelf_total=round(shelf_totals[sid], 2),
                    unit_price_total=round(unit_totals[sid], 2),
                    matched_count=matched_counts[sid],
                    missing_count=missing_counts[sid],
                    is_best_shelf=(sid == best_shelf_id),
                    is_best_unit=(sid == best_unit_id),
                    is_best=(sid == active_best_id),
                )
            )

        return BasketComparisonResponse(
            list_id=shopping_list.id,
            price_mode="unit" if price_mode == "unit" else "shelf",
            stores=summaries,
            items=item_comparisons,
            best_store_id=active_best_id,
        )

    async def cart_match(
        self,
        shopping_list: ShoppingList,
        source_store_id: int,
        list_item_id: int,
        selected_deal_id: int,
    ) -> CartMatchResponse:
        item = await self.session.get(ShoppingListItem, list_item_id)
        if not item or item.list_id != shopping_list.id:
            raise HTTPException(status_code=404, detail="Shopping list item not found")

        deal_row = (
            await self.session.execute(
                select(Deal, Product)
                .join(Product, Deal.product_id == Product.id)
                .where(Deal.id == selected_deal_id)
            )
        ).first()
        if not deal_row:
            raise HTTPException(status_code=404, detail="Selected deal/SKU not found")
        source_deal, source_product = deal_row
        source_sku = _deal_to_sku_dict(source_deal, source_product)

        stores = await self._resolve_stores(shopping_list)
        other_store_ids = [s.id for s in stores if s.id != source_store_id]
        candidates_by_store = await self._load_store_candidates(other_store_ids)

        updated_map = {str(k): int(v) for k, v in (item.selected_sku_by_store or {}).items()}
        updated_map[str(source_store_id)] = int(selected_deal_id)
        matched_details: Dict[int, SkuMatchOption] = {
            source_store_id: SkuMatchOption(**source_sku)
        }

        for target_sid in other_store_ids:
            equiv = ingredient_matching_service.find_equivalent_sku(
                source_sku, candidates_by_store.get(target_sid, [])
            )
            if equiv:
                updated_map[str(target_sid)] = int(equiv["deal_id"])
                matched_details[target_sid] = SkuMatchOption(**equiv)

        item.selected_sku_by_store = updated_map
        item.updated_at = utc_now()
        self.session.add(item)
        shopping_list.updated_at = utc_now()
        self.session.add(shopping_list)
        await self.session.commit()
        await self.session.refresh(item)

        return CartMatchResponse(
            list_item_id=item.id,
            source_store_id=source_store_id,
            selected_deal_id=selected_deal_id,
            updated_sku_by_store=updated_map,
            matched_details=matched_details,
        )

    async def complete_trip(
        self,
        shopping_list: ShoppingList,
        chosen_store_id: int,
        actor: ActorContext,
        comparison_baseline: str = "average",
    ) -> Dict[str, Any]:
        comparison = await self.compare_list(
            shopping_list, price_mode="shelf", user=actor.user
        )
        store_totals = {s.store_id: s.shelf_total for s in comparison.stores}
        if chosen_store_id not in store_totals:
            # Verify store exists
            store_obj = await self.session.get(Store, chosen_store_id)
            if not store_obj:
                raise HTTPException(status_code=404, detail="Chosen store not found")
            chosen_total = 0.0
        else:
            chosen_total = store_totals[chosen_store_id]

        totals_list = [t for t in store_totals.values() if t > 0]
        cheapest_total = min(totals_list) if totals_list else chosen_total
        if totals_list:
            baseline_total = (
                max(totals_list)
                if comparison_baseline == "max"
                else (sum(totals_list) / len(totals_list))
            )
        else:
            baseline_total = chosen_total

        saved_amount = max(0.0, round(baseline_total - chosen_total, 2))
        entry = SavingsLedger(
            user_id=actor.user.id if actor.user else None,
            guest_session_token=None if actor.user else actor.guest_session_token,
            list_id=shopping_list.id,
            chosen_store_id=chosen_store_id,
            cheapest_total=round(cheapest_total, 2),
            average_or_max_total=round(baseline_total, 2),
            saved_amount=saved_amount,
        )
        self.session.add(entry)

        total_saved_cents = int(round(saved_amount * 100))
        if actor.user is not None:
            actor.user.total_saved_cents = (actor.user.total_saved_cents or 0) + total_saved_cents
            self.session.add(actor.user)
            total_saved_cents = actor.user.total_saved_cents

        await self.session.commit()
        await self.session.refresh(entry)
        return {
            "ledger_entry": SavingsLedgerRead.model_validate(entry),
            "total_saved_cents": total_saved_cents,
            "total_saved_dollars": round(total_saved_cents / 100.0, 2),
        }

    async def get_savings_summary(self, actor: ActorContext) -> SavingsSummaryRead:
        if actor.user is not None:
            stmt = (
                select(SavingsLedger)
                .where(SavingsLedger.user_id == actor.user.id)
                .order_by(SavingsLedger.recorded_at.desc())
            )
        else:
            stmt = (
                select(SavingsLedger)
                .where(SavingsLedger.guest_session_token == actor.guest_session_token)
                .order_by(SavingsLedger.recorded_at.desc())
            )
        entries = (await self.session.execute(stmt)).scalars().all()
        if actor.user is not None:
            total_cents = actor.user.total_saved_cents or 0
        else:
            total_cents = int(round(sum(e.saved_amount for e in entries) * 100))
        return SavingsSummaryRead(
            total_saved_cents=total_cents,
            total_saved_dollars=round(total_cents / 100.0, 2),
            trips_count=len(entries),
            recent_trips=[SavingsLedgerRead.model_validate(e) for e in entries[:20]],
        )
