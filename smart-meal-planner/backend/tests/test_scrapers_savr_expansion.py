from pathlib import Path
import pytest

from app.agents.flipp_scraper import CANADIAN_STORES, FlippScraper
from app.agents.scrapers.canadian_banners import (
    CANADIAN_BANNER_SPECS,
    FlippBannerAdapter,
    list_supported_canadian_banners,
)
from app.agents.scrapers.voila_scraper import VoilaScraper
from app.celery_app import celery_app
from scripts.generate_basket_report import compute_basket_report, format_markdown_report


@pytest.mark.asyncio
async def test_voila_scrape_page_and_flipp_banner_adapter(monkeypatch):
    snap_path = Path(__file__).parent / "e2e" / "snapshots" / "voila_catalog.html"
    html = snap_path.read_text(encoding="utf-8")

    class FakePage:
        async def goto(self, *a, **kw):
            return None

        async def is_visible(self, *a, **kw):
            return False

        async def evaluate(self, *a, **kw):
            return 100

        async def content(self):
            return html

    scraper = VoilaScraper()
    deals = await scraper._scrape_page(FakePage(), limit=2)
    assert len(deals) == 2

    async def fake_flipp_scrape(self, limit=50):
        return [{"name": "Milk 2L", "price": 4.99, "store": "No Frills"}]

    monkeypatch.setattr(FlippScraper, "scrape", fake_flipp_scrape)
    adapter = FlippBannerAdapter("no_frills", postal_code="M5V2T6")
    adapted = await adapter.scrape(limit=10)
    assert len(adapted) == 1
    assert adapted[0]["loyalty_program"] == "PC Optimum"


def test_voila_scraper_snapshot_parses_shelf_and_flyer_with_unit_prices():
    snap_path = Path(__file__).parent / "e2e" / "snapshots" / "voila_catalog.html"
    html = snap_path.read_text(encoding="utf-8")

    scraper = VoilaScraper()
    deals = scraper.parse_html(html)
    assert len(deals) == 3

    milk = deals[0]
    assert milk["store"] == "Voila"
    assert milk["brand"] == "Natrel"
    assert milk["upc"] == "060383001234"
    assert milk["price_type"] == "flyer"
    assert milk["package_size_value"] == 2000.0
    assert milk["package_size_unit"] == "ml"
    assert milk["unit_price_per_100"] == 0.25

    eggs = deals[1]
    assert eggs["price_type"] == "shelf"
    assert eggs["package_size_value"] == 12.0
    assert eggs["package_size_unit"] == "ea"


def test_all_21_canadian_banners_registered():
    expected = {
        "no_frills", "real_canadian_superstore", "giant_tiger", "tnt_supermarket",
        "sobeys", "loblaws", "freshco", "food_basics", "zehrs", "fortinos",
        "valu_mart", "independent", "foodland", "farm_boy", "longos",
        "save_on_foods", "quality_foods", "urban_fare", "pricesmart_foods",
        "atlantic_superstore", "safeway",
    }
    assert expected.issubset(set(CANADIAN_BANNER_SPECS.keys()))
    assert expected.issubset(set(CANADIAN_STORES.keys()))
    assert len(list_supported_canadian_banners()) >= 21


def test_flipp_scraper_enriches_flyer_and_shelf_items():
    flipp = FlippScraper(postal_code="H4T1V6")
    flyer_item = flipp._parse_flyer_item({
        "name": "Natrel 2% Milk 2L",
        "merchant_name": "Maxi",
        "current_price": 4.99,
        "original_price": 5.89,
        "post_price_text": "",
        "sale_story": "Earn 1000 PC Optimum points",
    })
    assert flyer_item is not None
    assert flyer_item["price_type"] == "flyer"
    assert flyer_item["package_size_value"] == 2000.0
    assert flyer_item["unit_price_per_100"] == 0.25
    assert flyer_item["brand"] == "Natrel"

    ecom_item = flipp._parse_ecom_item({
        "name": "Barilla Spaghetti 900g",
        "merchant": "Metro",
        "current_price": 3.49,
        "original_price": 3.49,
    })
    assert ecom_item is not None
    assert ecom_item["price_type"] == "shelf"
    assert ecom_item["package_size_value"] == 900.0
    assert ecom_item["unit_price_per_100"] == 0.39


def test_celery_beat_midweek_schedule_and_basket_report():
    assert "midweek-monday-shelf-and-flyer-refresh" in celery_app.conf.beat_schedule
    assert "thursday-weekly-flyer-refresh" in celery_app.conf.beat_schedule

    deals_by_chain = {
        "Maxi": [
            {"name": "Milk 2%", "price": 4.50, "category": "Dairy & Eggs"},
            {"name": "Large Eggs 12 pack", "price": 3.50, "category": "Dairy & Eggs"},
        ],
        "IGA": [
            {"name": "Milk 2%", "price": 5.50, "category": "Dairy & Eggs"},
            {"name": "Large Eggs 12 pack", "price": 4.50, "category": "Dairy & Eggs"},
        ],
    }
    report = compute_basket_report(deals_by_chain, basket_items=["milk 2%", "eggs"])
    assert report["cheapest_chain"] == "Maxi"
    assert report["max_price_gap"] == 2.0
    md = format_markdown_report(report)
    assert "Maxi" in md and "$8.00" in md
