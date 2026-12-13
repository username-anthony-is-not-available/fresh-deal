import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.config import settings
from app.models.all_models import Deal, Product, ShoppingList, ShoppingListItem, Store
from app.schemas import CheckoutLinkResponse

logger = logging.getLogger(__name__)

PC_EXPRESS_BANNER_URLS = {
    "maxi": "https://www.maxi.ca/search?search-bar=",
    "provigo": "https://www.provigo.ca/search?search-bar=",
    "no frills": "https://www.nofrills.ca/search?search-bar=",
    "no_frills": "https://www.nofrills.ca/search?search-bar=",
    "loblaws": "https://www.loblaws.ca/search?search-bar=",
    "real canadian superstore": "https://www.realcanadiansuperstore.ca/search?search-bar=",
    "real_canadian_superstore": "https://www.realcanadiansuperstore.ca/search?search-bar=",
    "zehrs": "https://www.zehrs.ca/search?search-bar=",
    "fortinos": "https://www.fortinos.ca/search?search-bar=",
    "valu-mart": "https://www.valumart.ca/search?search-bar=",
    "valu_mart": "https://www.valumart.ca/search?search-bar=",
    "independent": "https://www.yourindependentgrocer.ca/search?search-bar=",
    "atlantic superstore": "https://www.atlanticsuperstore.ca/search?search-bar=",
    "atlantic_superstore": "https://www.atlanticsuperstore.ca/search?search-bar=",
}


def compute_list_items_hash(
    items: List[ShoppingListItem], provider: str, store_id: Optional[int]
) -> str:
    payload = [
        {
            "id": it.id,
            "raw": it.raw_text,
            "qty": it.quantity,
            "unit": it.unit,
            "checked": it.is_checked,
            "skus": it.selected_sku_by_store,
        }
        for it in items
        if not it.is_checked
    ]
    raw_str = json.dumps({"provider": provider, "store_id": store_id, "items": payload}, sort_keys=True)
    return hashlib.sha256(raw_str.encode("utf-8")).hexdigest()


def build_copyable_text(list_name: str, items: List[ShoppingListItem]) -> str:
    active = [it for it in items if not it.is_checked]
    grouped: Dict[str, List[ShoppingListItem]] = {}
    for it in active:
        grouped.setdefault(it.aisle_category or "Grocery", []).append(it)
    lines = [f"{list_name} ({len(active)} items)", ""]
    for aisle, aisle_items in sorted(grouped.items()):
        lines.append(f"[{aisle}]")
        for it in aisle_items:
            lines.append(f"- {it.quantity:g} {it.unit} {it.normalized_name}".replace(" 1 ea ", " "))
        lines.append("")
    return "\n".join(lines).strip()


class CheckoutHandoffService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def generate_checkout_link(
        self,
        shopping_list: ShoppingList,
        provider: str,
        store_id: Optional[int] = None,
    ) -> CheckoutLinkResponse:
        items_res = await self.session.execute(
            select(ShoppingListItem)
            .where(ShoppingListItem.list_id == shopping_list.id)
            .order_by(ShoppingListItem.id)
        )
        items = items_res.scalars().all()
        active_items = [it for it in items if not it.is_checked]
        fallback_text = build_copyable_text(shopping_list.name, items)

        cache_key = f"{provider}:{store_id or 'any'}"
        items_hash = compute_list_items_hash(items, provider, store_id)
        cache = dict(shopping_list.checkout_links_cache or {})
        cached_entry = cache.get(cache_key)
        if cached_entry and cached_entry.get("items_hash") == items_hash:
            exp_raw = cached_entry.get("expires_at")
            expires_at = datetime.fromisoformat(exp_raw) if exp_raw else None
            if not expires_at or expires_at > datetime.now(timezone.utc).replace(tzinfo=None):
                return CheckoutLinkResponse(
                    provider=provider,
                    url=cached_entry.get("url"),
                    cached=True,
                    fallback_text=fallback_text,
                    line_items_count=len(active_items),
                    expires_at=expires_at,
                    payload=cached_entry.get("payload"),
                )

        # Build line items enriched with selected SKUs/UPCs
        line_items = await self._build_line_items(active_items, store_id)

        url: Optional[str] = None
        payload_out: Optional[Dict[str, Any]] = None
        expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)

        if provider == "instacart":
            url, payload_out = await self._create_instacart_link(shopping_list, line_items)
        elif provider == "pc_express":
            url, payload_out = await self._create_pc_express_link(store_id, line_items)
        elif provider == "voila":
            url, payload_out = self._create_voila_link(line_items)
        else:
            url = None
            payload_out = {"copyable_text": fallback_text}

        cache[cache_key] = {
            "items_hash": items_hash,
            "url": url,
            "expires_at": expires_at.isoformat(),
            "payload": payload_out,
        }
        shopping_list.checkout_links_cache = cache
        self.session.add(shopping_list)
        await self.session.commit()

        return CheckoutLinkResponse(
            provider=provider,
            url=url,
            cached=False,
            fallback_text=fallback_text,
            line_items_count=len(active_items),
            expires_at=expires_at,
            payload=payload_out,
        )

    async def _build_line_items(
        self, active_items: List[ShoppingListItem], store_id: Optional[int]
    ) -> List[Dict[str, Any]]:
        deal_ids: List[int] = []
        for it in active_items:
            sku_map = it.selected_sku_by_store or {}
            if store_id and str(store_id) in sku_map:
                deal_ids.append(int(sku_map[str(store_id)]))
            elif sku_map:
                deal_ids.append(int(next(iter(sku_map.values()))))

        deal_upc_map: Dict[int, Dict[str, Any]] = {}
        if deal_ids:
            stmt = (
                select(Deal, Product)
                .join(Product, Deal.product_id == Product.id)
                .where(Deal.id.in_(deal_ids))
            )
            for deal, product in (await self.session.execute(stmt)).all():
                deal_upc_map[deal.id] = {
                    "name": product.name,
                    "upc": deal.upc or product.upc,
                    "brand": deal.brand or product.brand,
                }

        line_items: List[Dict[str, Any]] = []
        for it in active_items:
            sku_map = it.selected_sku_by_store or {}
            chosen_did = None
            if store_id and str(store_id) in sku_map:
                chosen_did = int(sku_map[str(store_id)])
            elif sku_map:
                chosen_did = int(next(iter(sku_map.values())))

            meta = deal_upc_map.get(chosen_did, {}) if chosen_did else {}
            item_entry: Dict[str, Any] = {
                "name": meta.get("name") or it.normalized_name or it.raw_text,
                "quantity": float(it.quantity or 1.0),
                "unit": it.unit or "each",
                "display_text": it.raw_text,
            }
            if meta.get("upc"):
                item_entry["filters"] = {"upcs": [meta["upc"]]}
            line_items.append(item_entry)
        return line_items

    async def _create_instacart_link(
        self, shopping_list: ShoppingList, line_items: List[Dict[str, Any]]
    ) -> tuple[str, Dict[str, Any]]:
        base_url = (
            "https://connect.instacart.com"
            if settings.INSTACART_ENV == "production"
            else "https://connect.dev.instacart.tools"
        )
        request_body = {
            "title": shopping_list.name,
            "link_type": "shopping_list",
            "line_items": line_items,
            "landing_page_configuration": {
                "partner_linkback_url": settings.INSTACART_PARTNER_LINKBACK_URL,
                "enable_pantry_items": True,
            },
        }
        api_key = settings.INSTACART_API_KEY
        if api_key and line_items:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        f"{base_url}/idp/v1/products/products_link",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Accept": "application/json",
                            "Content-Type": "application/json",
                        },
                        json=request_body,
                    )
                    if resp.status_code in (200, 201):
                        data = resp.json()
                        products_link = data.get("products_link_url")
                        if products_link:
                            return products_link, request_body
            except Exception as e:
                logger.warning(f"Instacart IDP API call failed, returning search fallback: {e}")

        # Fallback deep-link / sandbox URL when API key is not configured
        query = quote_plus(" ".join(li["name"] for li in line_items[:5]))
        fallback_url = f"https://www.instacart.ca/store/s?k={query}"
        return fallback_url, request_body

    async def _create_pc_express_link(
        self, store_id: Optional[int], line_items: List[Dict[str, Any]]
    ) -> tuple[str, Dict[str, Any]]:
        chain = "maxi"
        if store_id:
            store = await self.session.get(Store, store_id)
            if store and store.chain:
                chain = store.chain.lower().strip()
        base = PC_EXPRESS_BANNER_URLS.get(chain, "https://www.pcexpress.ca/search?search-bar=")
        terms = [li["name"] for li in line_items]
        query = quote_plus(", ".join(terms[:6]))
        return f"{base}{query}", {"banner": chain, "search_urls": [f"{base}{quote_plus(t)}" for t in terms]}

    @staticmethod
    def _create_voila_link(line_items: List[Dict[str, Any]]) -> tuple[str, Dict[str, Any]]:
        terms = [li["name"] for li in line_items]
        query = quote_plus(", ".join(terms[:6]))
        return (
            f"https://voila.ca/search?q={query}",
            {"banner": "voila", "search_urls": [f"https://voila.ca/search?q={quote_plus(t)}" for t in terms]},
        )
