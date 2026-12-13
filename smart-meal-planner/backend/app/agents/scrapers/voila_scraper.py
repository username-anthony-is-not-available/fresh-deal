import logging
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup
from playwright.async_api import Page

from .base_scraper import BaseScraper

logger = logging.getLogger(__name__)


class VoilaScraper(BaseScraper):
    """
    Scraper for Voila.ca (IGA Quebec & Sobeys online catalog) capturing both
    regular shelf prices and weekly flyer promos with normalized unit pricing.
    """

    STORE_NAME = "Voila"
    BASE_URL = "https://voila.ca/categories"

    async def _scrape_page(self, page: Page, limit: int = 50) -> List[Dict[str, Any]]:
        deals: List[Dict[str, Any]] = []
        await page.goto(self.BASE_URL, wait_until="domcontentloaded", timeout=30000)
        await self._handle_cookie_consent(page, 'button[id*="accept"], button:has-text("Accept")')
        await self._scroll_to_bottom(page, max_scrolls=3)

        content = await page.content()
        for item in self.parse_html(content):
            deals.append(item)
            if len(deals) >= limit:
                break
        return deals

    def parse_html(self, html_content: str) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(html_content, "html.parser")
        tiles = soup.select(
            '[data-test="fop-wrapper"], .product-tile, article[data-product-id]'
        )
        results: List[Dict[str, Any]] = []
        for tile in tiles:
            parsed = self._parse_tile(tile)
            if parsed:
                results.append(parsed)
        return results

    def _parse_tile(self, tile: BeautifulSoup) -> Optional[Dict[str, Any]]:
        try:
            title_el = tile.select_one(
                '[data-test="fop-title"], .product-title, h3, h2'
            )
            price_el = tile.select_one(
                '[data-test="fop-price"], .product-price, .price'
            )
            if not title_el or not price_el:
                return None

            name = title_el.get_text(" ", strip=True)
            price = self._parse_price(price_el.get_text(" ", strip=True))
            if not name or price is None or price <= 0:
                return None

            orig_el = tile.select_one('[data-test="fop-original-price"], .original-price, s')
            original_price = (
                self._parse_price(orig_el.get_text(" ", strip=True))
                if orig_el
                else None
            )
            size_el = tile.select_one('[data-test="fop-size"], .product-size')
            size_text = size_el.get_text(" ", strip=True) if size_el else name

            promo_el = tile.select_one('[data-test="fop-offer-text"], .promo-badge')
            sale_info = promo_el.get_text(" ", strip=True) if promo_el else ""
            is_promo = bool(sale_info or (original_price and original_price > price))

            brand_el = tile.select_one('[data-test="fop-brand"], .product-brand')
            brand = brand_el.get_text(" ", strip=True) if brand_el else None

            img_el = tile.select_one("img")
            image_url = img_el.get("src") if img_el else None
            upc = tile.get("data-upc") or tile.get("data-product-id")

            unit = self._extract_unit(f"{name} {size_text}")
            deal = {
                "name": name,
                "price": price,
                "original_price": original_price or price,
                "unit": unit,
                "store": self.STORE_NAME,
                "category": self._categorize_product(name),
                "image_url": image_url,
                "sale_info": sale_info,
                "brand": brand,
                "upc": str(upc) if upc else None,
                "price_type": "flyer" if is_promo else "shelf",
            }
            size_val, size_unit = self._extract_package_size(f"{name} {size_text}", unit)
            deal["package_size_value"] = size_val
            deal["package_size_unit"] = size_unit
            return self._enrich_deal_pricing(deal, price_type=deal["price_type"])
        except Exception as e:
            logger.error(f"VoilaScraper failed to parse tile: {e}")
            return None
