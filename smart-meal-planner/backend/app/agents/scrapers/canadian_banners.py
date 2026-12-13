from dataclasses import dataclass
from typing import Dict, List, Optional, Any


@dataclass(frozen=True)
class CanadianBannerSpec:
    key: str
    display_name: str
    flipp_merchant_id: Optional[int]
    provinces: tuple[str, ...]
    loyalty_program: Optional[str] = None
    checkout_provider: Optional[str] = None


# 21 Canada-wide banners + core Quebec chains
CANADIAN_BANNER_SPECS: Dict[str, CanadianBannerSpec] = {
    "no_frills": CanadianBannerSpec("no_frills", "No Frills", 2554, ("ON", "BC", "AB", "MB", "NS", "NB"), "PC Optimum", "pc_express"),
    "real_canadian_superstore": CanadianBannerSpec("real_canadian_superstore", "Real Canadian Superstore", 2271, ("ON", "BC", "AB", "SK", "MB"), "PC Optimum", "pc_express"),
    "giant_tiger": CanadianBannerSpec("giant_tiger", "Giant Tiger", 2046, ("ON", "QC", "AB", "MB", "NS", "NB"), None, None),
    "tnt_supermarket": CanadianBannerSpec("tnt_supermarket", "T&T Supermarket", 2594, ("ON", "BC", "AB", "QC"), None, "instacart"),
    "sobeys": CanadianBannerSpec("sobeys", "Sobeys", 2033, ("ON", "NS", "NB", "MB", "AB"), "Scene+", "voila"),
    "loblaws": CanadianBannerSpec("loblaws", "Loblaws", 2018, ("ON", "QC"), "PC Optimum", "pc_express"),
    "freshco": CanadianBannerSpec("freshco", "FreshCo", 2320, ("ON", "BC", "AB", "MB", "SK"), "Scene+", "voila"),
    "food_basics": CanadianBannerSpec("food_basics", "Food Basics", 2265, ("ON",), "Moi", "instacart"),
    "zehrs": CanadianBannerSpec("zehrs", "Zehrs", 2021, ("ON",), "PC Optimum", "pc_express"),
    "fortinos": CanadianBannerSpec("fortinos", "Fortinos", 2020, ("ON",), "PC Optimum", "pc_express"),
    "valu_mart": CanadianBannerSpec("valu_mart", "Valu-Mart", 2299, ("ON",), "PC Optimum", "pc_express"),
    "independent": CanadianBannerSpec("independent", "Your Independent Grocer", 2270, ("ON", "BC", "AB", "NS"), "PC Optimum", "pc_express"),
    "foodland": CanadianBannerSpec("foodland", "Foodland", 2268, ("ON", "NS", "NB"), "Scene+", None),
    "farm_boy": CanadianBannerSpec("farm_boy", "Farm Boy", 2515, ("ON",), None, "instacart"),
    "longos": CanadianBannerSpec("longos", "Longo's", 2277, ("ON",), None, "instacart"),
    "save_on_foods": CanadianBannerSpec("save_on_foods", "Save-On-Foods", 2292, ("BC", "AB", "SK", "MB"), None, "instacart"),
    "quality_foods": CanadianBannerSpec("quality_foods", "Quality Foods", 2579, ("BC",), None, None),
    "urban_fare": CanadianBannerSpec("urban_fare", "Urban Fare", 2596, ("BC",), None, None),
    "pricesmart_foods": CanadianBannerSpec("pricesmart_foods", "PriceSmart Foods", 2576, ("BC",), None, None),
    "atlantic_superstore": CanadianBannerSpec("atlantic_superstore", "Atlantic Superstore", 2016, ("NS", "NB", "PE", "NL"), "PC Optimum", "pc_express"),
    "safeway": CanadianBannerSpec("safeway", "Safeway", 2032, ("BC", "AB", "SK", "MB"), "Scene+", "voila"),
}


class FlippBannerAdapter:
    """Modular adapter querying Flipp API for any registered Canada-wide grocery banner."""

    def __init__(self, banner_key: str, postal_code: str = "H4T1V6"):
        self.banner_key = banner_key.lower().strip()
        self.spec = CANADIAN_BANNER_SPECS.get(self.banner_key)
        self.postal_code = postal_code

    async def scrape(self, limit: int = 50) -> List[Dict[str, Any]]:
        from app.agents.flipp_scraper import FlippScraper

        flipp = FlippScraper(postal_code=self.postal_code, stores=[self.banner_key])
        deals = await flipp.scrape(limit=limit)
        if self.spec:
            for d in deals:
                if not d.get("loyalty_program") and self.spec.loyalty_program:
                    d["loyalty_program"] = self.spec.loyalty_program
        return deals


def list_supported_canadian_banners() -> List[Dict[str, Any]]:
    return [
        {
            "key": spec.key,
            "name": spec.display_name,
            "provinces": list(spec.provinces),
            "loyalty_program": spec.loyalty_program,
            "checkout_provider": spec.checkout_provider,
        }
        for spec in CANADIAN_BANNER_SPECS.values()
    ]
