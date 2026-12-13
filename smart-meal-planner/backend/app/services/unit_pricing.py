import re
from typing import Optional, Tuple

KNOWN_BRANDS = [
    "President's Choice",
    "Sans nom",
    "No Name",
    "Selection",
    "Irresistibles",
    "Compliments",
    "Great Value",
    "Kirkland Signature",
    "Kirkland",
    "Québon",
    "Quebon",
    "Natrel",
    "Lactantia",
    "Saputo",
    "P'tit Québec",
    "Oikos",
    "Liberté",
    "Liberte",
    "Activia",
    "Becel",
    "Kraft",
    "Heinz",
    "Barilla",
    "Catelli",
    "Quaker",
    "Kellogg's",
    "General Mills",
    "Oasis",
    "Tropicana",
    "Dempster's",
    "POM",
    "Wonder",
    "Maple Leaf",
    "Olymel",
    "Flamingo",
    "St-Hubert",
    "Organic Meadow",
    "Earth's Own",
    "Silk",
    "Philadelphia",
    "Boursin",
    "PC",
]

AISLE_KEYWORDS = {
    "Produce": [
        "apple", "pomme", "banana", "banane", "orange", "berry", "fraise", "bleuet",
        "grape", "raisin", "melon", "lemon", "citron", "avocado", "avocat",
        "lettuce", "laitue", "spinach", "épinard", "epinard", "broccoli", "brocoli",
        "carrot", "carotte", "tomato", "tomate", "onion", "oignon", "garlic", "ail",
        "potato", "pomme de terre", "patate", "pepper", "poivron", "mushroom", "champignon",
        "zucchini", "courgette", "cauliflower", "chou-fleur", "cucumber", "concombre",
        "fruit", "vegetable", "légume", "legume", "salad", "salade",
    ],
    "Meat & Seafood": [
        "chicken", "poulet", "beef", "boeuf", "bœuf", "pork", "porc", "turkey", "dinde",
        "dindon", "bacon", "ham", "jambon", "sausage", "saucisse", "steak", "bifteck",
        "salmon", "saumon", "fish", "poisson", "shrimp", "crevette", "tuna", "thon",
        "cod", "morue", "trout", "truite", "lamb", "agneau", "veal", "veau", "meat", "viande",
    ],
    "Dairy & Eggs": [
        "milk", "lait", "cheese", "fromage", "yogurt", "yogourt", "butter", "beurre",
        "egg", "oeuf", "œuf", "cream", "crème", "creme", "cheddar", "mozzarella", "halloumi",
    ],
    "Bakery": [
        "bread", "pain", "bagel", "croissant", "muffin", "baguette", "bun", "roll", "tortilla", "pita",
    ],
    "Beverages": [
        "juice", "jus", "water", "eau", "coffee", "café", "cafe", "tea", "thé", "the",
        "soda", "pop", "drink", "boisson", "oat milk", "almond milk",
    ],
    "Frozen": [
        "frozen", "surgelé", "surgele", "ice cream", "crème glacée", "pizza",
    ],
    "Snacks": [
        "chips", "croustilles", "cookie", "biscuit", "cracker", "craquelin",
        "chocolate", "chocolat", "candy", "bonbon", "nuts", "noix", "popcorn",
    ],
    "Deli": [
        "deli", "charcuterie", "salami", "pastrami", "pepperoni", "creton", "hummus",
    ],
    "Pantry": [
        "rice", "riz", "pasta", "pâtes", "pates", "spaghetti", "macaroni", "flour", "farine",
        "sugar", "sucre", "oil", "huile", "sauce", "soup", "soupe", "broth", "bouillon",
        "bean", "haricot", "chickpea", "pois chiche", "lentil", "lentille", "cereal", "céréale",
        "honey", "miel", "maple syrup", "sirop d'érable", "peanut butter", "beurre d'arachide",
        "jam", "confiture", "ketchup", "mustard", "moutarde", "salt", "sel", "spice", "épice",
        "canned", "conserve",
    ],
}


def parse_package_size(text: str, fallback_unit: Optional[str] = None) -> Tuple[Optional[float], Optional[str]]:
    """
    Extract canonical package size `(value, unit)` where unit is `'g'`, `'ml'`, or `'ea'`.
    Supports multi-packs like `12 x 355 mL` or `2x500g`.
    """
    raw = (text or "").lower().strip()

    # Multi-pack pattern: e.g. "12 x 355 ml" or "2x500g"
    multipack = re.search(
        r"(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|oz|lb|lbs)\b",
        raw,
    )
    if multipack:
        count = float(multipack.group(1).replace(",", "."))
        each_val = float(multipack.group(2).replace(",", "."))
        unit = multipack.group(3)
        return _to_canonical_size(count * each_val, unit)

    # Single weight/volume pattern: e.g. "500 g", "1.5kg", "2 L", "750ml", "16 oz", "3 lb"
    single = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(kg|kilo|g|gramme?s?|grams?|ml|l|litre?s?|liter?s?|lb|lbs|oz)\b",
        raw,
    )
    if single:
        val = float(single.group(1).replace(",", "."))
        unit = single.group(2)
        return _to_canonical_size(val, unit)

    # Pack / count pattern: e.g. "12 pack", "6 pk", "1 dozen", "12 units"
    dozen = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:dozen|douzaine|dz)\b", raw)
    if dozen:
        return round(float(dozen.group(1).replace(",", ".")) * 12.0, 2), "ea"
    if re.search(r"\b(?:dozen|douzaine)\b", raw):
        return 12.0, "ea"

    pack = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:pack|packs|pk|pqt|paquet|un\.?|units?|ct|count)\b", raw)
    if pack:
        return float(pack.group(1).replace(",", ".")), "ea"

    # Fallback based on unit string
    fb = (fallback_unit or "").lower().strip()
    if fb:
        if fb in ("100g", "100 g"):
            return 100.0, "g"
        if fb in ("kg", "kilo", "kilogram", "kilograms"):
            return 1000.0, "g"
        if fb in ("lb", "lbs", "pound", "pounds", "livre"):
            return 453.59, "g"
        if fb in ("g", "gram", "grams", "gramme", "grammes"):
            return 100.0, "g"
        if fb in ("l", "liter", "liters", "litre", "litres"):
            return 1000.0, "ml"
        if fb in ("ml", "milliliter", "millilitre"):
            return 100.0, "ml"
        if fb in ("ea", "each", "unit", "bag", "sac/box", "pack", "case", "botte", "bunch"):
            return 1.0, "ea"

    return None, None


def _to_canonical_size(val: float, unit: str) -> Tuple[float, str]:
    u = unit.lower().strip()
    if u in ("kg", "kilo"):
        return round(val * 1000.0, 2), "g"
    if u.startswith("g"):
        return round(val, 2), "g"
    if u in ("lb", "lbs"):
        return round(val * 453.59237, 2), "g"
    if u == "oz":
        return round(val * 28.3495, 2), "g"
    if u in ("l", "litre", "litres", "liter", "liters"):
        return round(val * 1000.0, 2), "ml"
    if u == "ml":
        return round(val, 2), "ml"
    return round(val, 2), "ea"


def compute_unit_price_per_100(
    price: Optional[float],
    size_value: Optional[float],
    size_unit: Optional[str],
) -> Optional[float]:
    """
    Compute normalized CAD price per 100g, per 100mL, or per 1 item ('ea').
    """
    if price is None or price <= 0:
        return None
    if not size_value or size_value <= 0 or not size_unit:
        return None
    u = size_unit.lower().strip()
    if u in ("g", "ml"):
        return round((price / size_value) * 100.0, 2)
    if u == "ea":
        return round(price / size_value, 2)
    return None


def infer_aisle_category(name: str, fallback_category: Optional[str] = None) -> str:
    """Infer standardized grocery aisle category from product/item name."""
    lower = (name or "").lower()
    for aisle, keywords in AISLE_KEYWORDS.items():
        for kw in keywords:
            if kw in lower:
                return aisle
    if fallback_category and fallback_category.strip() and fallback_category.lower() not in ("uncategorized", "general"):
        cat = fallback_category.strip()
        if cat in ("Fruits", "Vegetables", "Fruits & Vegetables", "Produce"):
            return "Produce"
        if cat in ("Meat & Poultry", "Seafood"):
            return "Meat & Seafood"
        return cat
    return "Grocery"


def extract_brand(name: str) -> Optional[str]:
    """Detect known Canadian grocery brand names in product title."""
    if not name:
        return None
    lower = name.lower()
    for brand in KNOWN_BRANDS:
        if re.search(rf"\b{re.escape(brand.lower())}\b", lower):
            return brand
    return None
