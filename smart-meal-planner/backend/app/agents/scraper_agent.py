import asyncio
import time
from typing import List, Dict, Any, Optional
from sqlmodel import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.all_models import Store, Product, Deal, ScraperLog, User, PriceRecord
from app.agents.flipp_scraper import FlippScraper
from app.core.config import settings
from datetime import date, timedelta, datetime, timezone
from .scrapers.metro_scraper import MetroScraper
from .scrapers.walmart_scraper import WalmartScraper
from .scrapers.maxi_scraper import MaxiScraper
from .scrapers.provigo_scraper import ProvigoScraper
from .scrapers.iga_scraper import IgaScraper
from .scrapers.super_c_scraper import SuperCScraper
from .scrapers.adonis_scraper import AdonisScraper
from .scrapers.costco_scraper import CostcoScraper
from .scrapers.circulaire_en_ligne_scraper import CirculaireEnLigneScraper
from .scrapers.voila_scraper import VoilaScraper
from app.services.notification_service import NotificationService
from app.services.deal_quality_service import deal_quality_service, DealQuality
from app.services.scraper_health_service import ScraperHealthService
from app.services.scraper_bridge_service import ScraperBridgeService
import logging


def _coerce_date(val: Any, default: date) -> date:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str) and val.strip():
        try:
            clean_str = val.replace("Z", "+00:00")
            return datetime.fromisoformat(clean_str).date()
        except Exception:
            try:
                return datetime.strptime(val[:10], "%Y-%m-%d").date()
            except Exception:
                pass
    return default


class ScraperAgent:
    """
    The ScraperAgent orchestrates the scraping of grocery deals from various stores.
    It manages a pool of store-specific scrapers and can fall back to the Flipp API
    if direct browser-based scraping fails.
    """

    def __init__(self, session: AsyncSession, postal_code: Optional[str] = None, headless: bool = True):
        self.session = session
        self.postal_code = postal_code or getattr(settings, "LOCAL_POSTAL_CODE", None) or settings.DEFAULT_POSTAL_CODE
        self.headless = headless
        self.scrapers = {
            "metro": MetroScraper(postal_code=self.postal_code, headless=self.headless),
            "walmart": WalmartScraper(postal_code=self.postal_code, headless=self.headless),
            "maxi": MaxiScraper(postal_code=self.postal_code, headless=self.headless),
            "provigo": ProvigoScraper(postal_code=self.postal_code, headless=self.headless),
            "iga": IgaScraper(postal_code=self.postal_code, headless=self.headless),
            "super_c": SuperCScraper(postal_code=self.postal_code, headless=self.headless),
            "adonis": AdonisScraper(postal_code=self.postal_code, headless=self.headless),
            "costco": CostcoScraper(postal_code=self.postal_code, headless=self.headless),
            "voila": VoilaScraper(postal_code=self.postal_code, headless=self.headless),
        }

    async def run_daily_scrape(self):
        """
        A scheduled job to scrape all supported stores.
        Note: This is the sequential version. For parallel execution, use Celery tasks.
        """
        all_stores = list(self.scrapers.keys())
        logging.info(f"Running daily scrape for stores: {all_stores}")
        for store_name in all_stores:
            await self.scrape_and_persist_single_store(store_name)

        # Also run scrapers from the root framework
        root_stores = list(ScraperBridgeService.SCRAPER_MAP.keys())
        if root_stores:
            logging.info(f"Running root framework scrapers for: {root_stores}")
            for store_name in root_stores:
                await self.scrape_and_persist_single_store(store_name, scraper_type="root_framework")

        logging.info("Daily scrape finished.")

    async def scrape_and_persist_single_store(
        self, store_name: str, limit: int = 50, scraper_type: str = "default"
    ) -> Dict[str, Any]:
        """
        Scrapes a single store and persists the results to the database.
        This method encapsulates the full lifecycle for one store and is designed
        to be called by a granular Celery task.
        """
        start_time = time.time()
        logging.info(f"Starting scrape and persist for {store_name} (type: {scraper_type})")

        try:
            if scraper_type == "flipp":
                deals = await self._scrape_with_flipp(store_name, limit)
                duration = time.time() - start_time
                status = "success" if deals else "failure"
                error_msg = None if deals else "No deals found via Flipp"

                await self._log_scrape(
                    store_name,
                    status,
                    len(deals),
                    duration,
                    error_msg,
                    scraper_type="flipp",
                    postal_code=self.postal_code,
                )
                if deals:
                    await self.persist_deals(deals)
                else:
                    await self.mark_store_as_scraped(store_name)

                await self.session.commit()
                return {
                    "store": store_name,
                    "status": status,
                    "count": len(deals),
                    "scraper_type": "flipp"
                }

            elif scraper_type == "root_framework":
                deals = await ScraperBridgeService.run_root_scraper(
                    store_name, postal_code=self.postal_code, limit=limit, headless=self.headless
                )
                duration = time.time() - start_time
                status = "success" if deals else "failure"
                error_msg = None if deals else "No deals found"

                await self._log_scrape(
                    store_name,
                    status,
                    len(deals),
                    duration,
                    error_msg,
                    scraper_type="root_framework",
                    postal_code=self.postal_code
                )
                if deals:
                    await self.persist_deals(deals)
                else:
                    await self.mark_store_as_scraped(store_name)

                await self.session.commit()
                return {"store": store_name, "status": status, "count": len(deals)}

            else:
                health_service = ScraperHealthService(self.session)
                skip_direct = await health_service.should_skip_direct_scrape(store_name)
                if skip_direct:
                    logging.warning(f"Circuit breaker active for {store_name}. Skipping direct scrape.")

                deals, s_type, proxy, screenshot, html, last_error = await self._scrape_store(
                    store_name, limit, skip_direct=skip_direct
                )
                duration = time.time() - start_time
                status = "success" if deals else "failure"
                error_msg = last_error or (None if deals else "No deals found from any source")

                await self._log_scrape(
                    store_name,
                    status,
                    len(deals),
                    duration,
                    error_msg,
                    s_type,
                    proxy,
                    self.postal_code,
                    screenshot_path=screenshot,
                    html_path=html,
                )

                if deals:
                    await self.persist_deals(deals)
                else:
                    await self.mark_store_as_scraped(store_name)

                await self.session.commit()
                return {
                    "store": store_name,
                    "status": status,
                    "count": len(deals),
                    "scraper_type": s_type
                }

        except Exception as e:
            duration = time.time() - start_time
            logging.error(f"Failed to scrape and persist store {store_name}: {e}")

            # Retrieve artifacts if possible
            screenshot, html = None, None
            scraper = self.scrapers.get(store_name.lower())
            if scraper:
                screenshot = getattr(scraper, 'last_screenshot', None)
                html = getattr(scraper, 'last_html', None)

            await self._log_scrape(
                store_name,
                "failure",
                0,
                duration,
                str(e),
                "unknown",
                None,
                self.postal_code,
                screenshot_path=screenshot,
                html_path=html,
            )
            await self.session.commit()
            return {"store": store_name, "status": "failure", "error": str(e)}

    async def scrape_with_root_framework(
        self, stores: List[str], limit_per_store: int = 50
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Runs scrapers from the root-level framework.
        """
        results = {}
        for store_name in stores:
            start_time = time.time()
            try:
                deals = await ScraperBridgeService.run_root_scraper(
                    store_name, postal_code=self.postal_code, limit=limit_per_store, headless=self.headless
                )
                duration = time.time() - start_time
                status = "success" if deals else "failure"
                error_msg = None if deals else "No deals found"

                await self._log_scrape(
                    store_name,
                    status,
                    len(deals),
                    duration,
                    error_msg,
                    scraper_type="root_framework",
                    postal_code=self.postal_code
                )
                results[store_name] = deals
            except Exception as e:
                duration = time.time() - start_time
                logging.error(f"Root scraper {store_name} failed: {e}")
                await self._log_scrape(
                    store_name,
                    "failure",
                    0,
                    duration,
                    str(e),
                    scraper_type="root_framework",
                    postal_code=self.postal_code
                )
                results[store_name] = []

        return results

    async def scrape(
        self, stores: List[str], limit_per_store: int = 50, user_id: Optional[int] = None
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Scrapes a list of stores for grocery deals concurrently.
        For each store, it first attempts to use a direct scraper and falls back to Flipp API on failure.
        """
        if user_id:
            user = await self.session.get(User, user_id)
            if user and user.postal_code:
                logging.info(f"Using user-specific postal code: {user.postal_code} for user {user_id}")
                self.postal_code = user.postal_code
                # Update scrapers with the new postal code
                for scraper in self.scrapers.values():
                    scraper.postal_code = self.postal_code

        concurrency = getattr(settings, "SCRAPING_CONCURRENCY", 3)
        semaphore = asyncio.Semaphore(concurrency)

        health_service = ScraperHealthService(self.session)
        # Pre-fetch circuit breaker status to avoid concurrent session usage in asyncio.gather
        skip_direct_map = {}
        for store_name in stores:
            skip_direct_map[store_name] = await health_service.should_skip_direct_scrape(store_name)
            if skip_direct_map[store_name]:
                logging.warning(f"Circuit breaker active for {store_name}. Will skip direct scrape.")

        async def protected_scrape(store_name: str):
            async with semaphore:
                start_time = time.time()
                try:
                    skip_direct = skip_direct_map.get(store_name, False)
                    deals, scraper_type, proxy_used, screenshot, html, last_error = await self._scrape_store(
                        store_name, limit_per_store, skip_direct=skip_direct
                    )
                    duration = time.time() - start_time

                    # If we got no deals from any source, mark as failure for audit purposes
                    status = "success" if deals else "failure"
                    error_msg = last_error or (None if deals else "No deals found from any source")

                    return store_name, deals, status, duration, error_msg, scraper_type, proxy_used, screenshot, html
                except Exception as e:
                    duration = time.time() - start_time
                    # Try to retrieve artifacts from the scraper object if it was a direct scrape
                    screenshot, html = None, None
                    scraper = self.scrapers.get(store_name.lower())
                    if scraper:
                        screenshot = getattr(scraper, 'last_screenshot', None)
                        html = getattr(scraper, 'last_html', None)

                    return store_name, [], "failure", duration, str(e), "unknown", None, screenshot, html

        tasks = [protected_scrape(store_name) for store_name in stores]
        results = await asyncio.gather(*tasks)

        # Log all results sequentially using the agent's session
        for store_name, deals, status, duration, error, s_type, proxy, screenshot, html in results:
            await self._log_scrape(
                store_name,
                status,
                len(deals),
                duration,
                error,
                s_type,
                proxy,
                self.postal_code,
                screenshot_path=screenshot,
                html_path=html,
            )

        await self.session.commit()

        return {r[0]: r[1] for r in results}

    async def _scrape_store(
        self, store_name: str, limit: int, skip_direct: bool = False
    ) -> tuple[List[Dict[str, Any]], str, Optional[str], Optional[str], Optional[str], Optional[str]]:
        """
        Scrapes a single store, handling the fallback from a direct scraper to the Flipp API,
        and finally to circulaire-en-ligne.ca if both fail.
        Includes a retry mechanism for direct browser-based scrapers.
        Returns (deals, scraper_type, proxy_used, screenshot_path, html_path, last_error).
        """
        scraper = self.scrapers.get(store_name.lower())
        last_error = None

        # Prioritize Flipp JSON API for banners relying on fragile DOM iframes
        IFRAME_BANNERS = {"iga", "provigo", "super_c", "walmart"}
        if store_name.lower() in IFRAME_BANNERS and not skip_direct:
            logging.info(f"Prioritizing Flipp JSON API over fragile iframe for {store_name}...")
            deals = await self._scrape_with_flipp(store_name, limit)
            if deals:
                return deals, "flipp", None, None, None, None

        if scraper and not skip_direct:
            # Clear last artifacts
            scraper.last_screenshot = None
            scraper.last_html = None

            max_retries = 3
            for attempt in range(max_retries):
                try:
                    logging.info(
                        f"Attempting direct scrape for {store_name} (Attempt {attempt + 1}/{max_retries})..."
                    )
                    # The scraper itself manages proxy rotation and returns deals
                    # Updated return type: (deals, proxy, screenshot, html)
                    result = await scraper.scrape(limit=limit)

                    # Support both old and new return types during transition
                    if isinstance(result, tuple):
                        if len(result) == 4:
                            deals, proxy_used, screenshot, html = result
                        elif len(result) == 2:
                            deals, proxy_used = result
                            screenshot, html = None, None
                        else:
                            deals = result
                            proxy_used = getattr(scraper.proxy_manager, 'last_proxy', None)
                            screenshot, html = None, None
                    else:
                        deals = result
                        proxy_used = getattr(scraper.proxy_manager, 'last_proxy', None)
                        screenshot, html = None, None

                    if deals:
                        logging.info(
                            f"Direct scrape for {store_name} successful, found {len(deals)} deals."
                        )
                        return deals, "direct", proxy_used, screenshot, html, None
                except Exception as e:
                    last_error = str(e)
                    logging.error(
                        f"Direct scrape for {store_name} attempt {attempt + 1} failed: {e}."
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2**attempt)  # Exponential backoff
                    else:
                        error_msg = f"All {max_retries} attempts for {store_name} failed. Falling back to Flipp API. Last error: {e}"
                        logging.error(error_msg)
                        # Notify that the direct scraper failed, which might indicate a website structure change
                        await NotificationService.send_scraper_failure_alert(
                            store_name,
                            f"Direct scraper failed after {max_retries} attempts. "
                            f"Postal code: {self.postal_code}. "
                            f"Last error: {str(e)}"
                        )

        # Fallback to Flipp API
        deals = await self._scrape_with_flipp(store_name, limit)
        if deals:
            # Try to retrieve artifacts from the direct scraper if it failed earlier
            screenshot, html = None, None
            if scraper:
                screenshot = getattr(scraper, 'last_screenshot', None)
                html = getattr(scraper, 'last_html', None)
            return deals, "flipp", None, screenshot, html, None

        # Final fallback: circulaire-en-ligne.ca
        deals = await self._scrape_with_circulaire_en_ligne(store_name, limit)

        # Try to retrieve artifacts from the direct scraper even if we used fallbacks,
        # so they can be logged if the fallbacks also failed.
        screenshot, html = None, None
        if scraper:
            screenshot = getattr(scraper, 'last_screenshot', None)
            html = getattr(scraper, 'last_html', None)

        # Carry forward the error if no deals were found
        return deals, "fallback", None, screenshot, html, (last_error if not deals else None)

    async def _scrape_with_flipp(
        self, store_name: str, limit: int
    ) -> List[Dict[str, Any]]:
        """
        Uses the FlippScraper to get deals for a specific store.
        """
        logging.info(f"Using Flipp API fallback for {store_name} (Postal Code: {self.postal_code})...")
        flipp_scraper = FlippScraper(
            postal_code=self.postal_code, stores=[store_name.lower()]
        )
        try:
            deals = await flipp_scraper.scrape(limit=limit)
            logging.info(f"Flipp API fallback for {store_name} found {len(deals)} deals.")
            return deals
        except Exception as e:
            logging.error(f"Flipp API fallback failed for {store_name}: {e}")
            return []

    async def _scrape_with_circulaire_en_ligne(
        self, store_name: str, limit: int
    ) -> List[Dict[str, Any]]:
        """
        Uses circulaire-en-ligne.ca as a final fallback source.

        This site is mentioned in the Reddit r/QuebecTI thread as one of the few
        that provides deals in text format. We use it respectfully as a backup.
        """
        logging.info(f"Using circulaire-en-ligne.ca fallback for {store_name}...")
        try:
            cel_scraper = CirculaireEnLigneScraper()
            deals = await cel_scraper.scrape_store(store_name.lower(), limit=limit)
            await cel_scraper.close()
            logging.info(
                f"Circulaire-en-ligne scrape for {store_name} found {len(deals)} deals."
            )
            return deals
        except Exception as e:
            logging.error(f"Circulaire-en-ligne fallback failed for {store_name}: {e}")
            return []

    async def persist_deals(self, deals: List[Dict[str, Any]], commit: bool = False):
        """
        Saves a list of scraped deals to the database efficiently.
        Uses a local cache to minimize database lookups and grouping commits.
        """
        if not deals:
            return

        # Prefetch stores
        store_names = list(set(d.get("store", "Unknown Store") for d in deals))
        result = await self.session.execute(
            select(Store).where(Store.name.in_(store_names))
        )
        store_cache = {s.name: s for s in result.scalars().all()}

        # Prefetch products
        product_names = list(set(d.get("name", "Unknown Product") for d in deals))
        result = await self.session.execute(
            select(Product).where(Product.name.in_(product_names))
        )
        product_cache = {p.name: p for p in result.scalars().all()}

        # Prefetch existing deals for these stores to avoid duplicates
        store_ids = [s.id for s in store_cache.values() if s.id]
        existing_deals_cache = {}
        if store_ids:
            result = await self.session.execute(
                select(Deal).where(Deal.store_id.in_(store_ids))
            )
            for d in result.scalars().all():
                key = (d.product_id, d.store_id, d.price, d.valid_until, d.price_type or "flyer")
                existing_deals_cache[key] = d

        from app.services.unit_pricing import (
            compute_unit_price_per_100,
            extract_brand,
            infer_aisle_category,
            parse_package_size,
        )

        # Identify and bulk-add missing stores
        new_stores_added = False
        for deal_data in deals:
            store_name = deal_data.get("store", "Unknown Store")
            if store_name not in store_cache:
                store = Store(
                    name=store_name, chain=store_name, postal_code=self.postal_code
                )
                self.session.add(store)
                store_cache[store_name] = store
                new_stores_added = True

        if new_stores_added:
            await self.session.flush()

        # Identify and bulk-add missing products
        new_products_added = False
        for deal_data in deals:
            product_name = deal_data.get("name", "Unknown Product")
            if product_name not in product_cache:
                brand = deal_data.get("brand") or extract_brand(product_name)
                aisle = deal_data.get("aisle_category") or infer_aisle_category(
                    product_name, deal_data.get("category")
                )
                product = Product(
                    name=product_name,
                    category=deal_data.get("category", "Uncategorized"),
                    unit_type=deal_data.get("unit", "each"),
                    brand=brand,
                    upc=deal_data.get("upc"),
                    aisle_category=aisle,
                )
                self.session.add(product)
                product_cache[product_name] = product
                new_products_added = True

        if new_products_added:
            await self.session.flush()

        today = date.today()
        # Prefetch recent PriceRecord rows in one bulk query to eliminate N+1 lookups.
        all_store_ids = [s.id for s in store_cache.values() if s.id]
        historical_prices_map: Dict[tuple, List[float]] = {}
        if all_store_ids:
            hist_stmt = (
                select(PriceRecord.product_id, PriceRecord.store_id, PriceRecord.price)
                .where(PriceRecord.store_id.in_(all_store_ids))
                .order_by(desc(PriceRecord.timestamp))
            )
            hist_rows = (await self.session.execute(hist_stmt)).all()
            for pid, sid, hist_price in hist_rows:
                bucket = historical_prices_map.setdefault((pid, sid), [])
                if len(bucket) < 5:
                    bucket.append(hist_price)

        new_deals_count = 0
        for deal_data in deals:
            store_name = deal_data.get("store", "Unknown Store")
            store = store_cache[store_name]

            product_name = deal_data.get("name", "Unknown Product")
            product = product_cache[product_name]

            price = deal_data.get("price", 0)
            original_price = deal_data.get("original_price", price)
            discount_pct = 0
            if original_price and original_price > price:
                discount_pct = round(((original_price - price) / original_price) * 100)

            historical_prices = historical_prices_map.get((product.id, store.id), [])

            # Automated fresh-deal Enhancement: Score deal quality
            quality_score = deal_quality_service.score_deal(deal_data, historical_prices=historical_prices)
            if quality_score.quality == DealQuality.NOISE:
                logging.debug(f"Skipping deal '{product_name}' at {store_name} as it was identified as NOISE.")
                continue

            # Record price in history if it's new or different from last recorded
            if not historical_prices or historical_prices[0] != price:
                price_record = PriceRecord(
                    product_id=product.id,
                    store_id=store.id,
                    price=price
                )
                self.session.add(price_record)
                historical_prices_map[(product.id, store.id)] = [price] + historical_prices[:4]

            valid_from = _coerce_date(deal_data.get("valid_from"), today)
            valid_until = _coerce_date(deal_data.get("valid_until") or deal_data.get("valid_to"), today + timedelta(days=7))

            price_type = deal_data.get("price_type") or "flyer"
            # Check for duplicate
            deal_key = (product.id, store.id, price, valid_until, price_type)
            if deal_key in existing_deals_cache:
                continue

            size_val = deal_data.get("package_size_value")
            size_unit = deal_data.get("package_size_unit")
            if size_val is None or size_unit is None:
                size_val, size_unit = parse_package_size(
                    f"{product_name} {deal_data.get('sale_info') or ''}",
                    deal_data.get("unit", product.unit_type),
                )
            unit_price_100 = deal_data.get("unit_price_per_100")
            if unit_price_100 is None:
                unit_price_100 = compute_unit_price_per_100(price, size_val, size_unit)
            brand = deal_data.get("brand") or product.brand or extract_brand(product_name)
            aisle = deal_data.get("aisle_category") or product.aisle_category or infer_aisle_category(
                product_name, product.category
            )

            deal = Deal(
                product_id=product.id,
                store_id=store.id,
                price=price,
                original_price=original_price,
                discount_pct=discount_pct,
                valid_from=valid_from,
                valid_until=valid_until,
                loyalty_program=deal_data.get("loyalty_program"),
                loyalty_points=deal_data.get("loyalty_points"),
                quality_score=quality_score.overall_score,
                quality_level=quality_score.quality.value,
                image_url=deal_data.get("image_url"),
                sale_info=deal_data.get("sale_info"),
                price_type=price_type,
                package_size_value=size_val,
                package_size_unit=size_unit,
                unit_price_per_100=unit_price_100,
                brand=brand,
                upc=deal_data.get("upc") or product.upc,
                aisle_category=aisle,
            )
            self.session.add(deal)
            existing_deals_cache[deal_key] = deal
            new_deals_count += 1

        # Update last_scraped_at for all stores that provided deals
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for store in store_cache.values():
            store.last_scraped_at = now
            self.session.add(store)

        if commit:
            await self.session.commit()
        else:
            await self.session.flush()

        from app.services.deal_cache_service import deal_cache
        deal_cache.invalidate_deals()

        logging.info(f"Persisted {new_deals_count} new deals to the database.")

    async def mark_store_as_scraped(self, store_chain: str):
        """
        Updates the last_scraped_at timestamp for a store, even if no deals were found.
        This prevents immediate re-scraping of a store that was just checked.
        """
        result = await self.session.execute(
            select(Store).where(Store.chain == store_chain)
        )
        store = result.scalar_one_or_none()
        if store:
            store.last_scraped_at = datetime.now(timezone.utc).replace(tzinfo=None)
            self.session.add(store)
            await self.session.commit()
            logging.info(
                f"Marked store {store_chain} as scraped at {store.last_scraped_at}."
            )

    async def _log_scrape(
        self,
        store_name: str,
        status: str,
        items_scraped: int,
        duration: float,
        error_message: Optional[str] = None,
        scraper_type: str = "direct",
        proxy_used: Optional[str] = None,
        postal_code: Optional[str] = None,
        screenshot_path: Optional[str] = None,
        html_path: Optional[str] = None,
    ):
        """Records a scrape attempt in the ScraperLog table. Note: does not commit."""
        try:
            log = ScraperLog(
                store_name=store_name,
                status=status,
                scraper_type=scraper_type,
                proxy_used=proxy_used,
                items_scraped=items_scraped,
                duration_seconds=round(duration, 2),
                error_message=error_message,
                postal_code=postal_code,
                screenshot_path=screenshot_path,
                html_path=html_path,
            )
            self.session.add(log)
            await self.session.flush()
        except Exception as e:
            logging.error(f"Failed to record scraper log: {e}")
