import json
from typing import Optional, List, Dict, Any
from sqlalchemy import Index, Column, JSON
from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime, date, timezone, timedelta
from app.core.crypto import EncryptedString, EncryptedInt


def utc_now():
    # Columns are TIMESTAMP WITHOUT TIME ZONE; asyncpg rejects tz-aware values, so store naive UTC.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _safe_json_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    hashed_password: str
    is_active: bool = Field(default=True)
    email_digest_enabled: bool = Field(default=False)
    postal_code: str = Field(sa_type=EncryptedString)
    household_size: int = Field(sa_type=EncryptedInt)
    dietary_preferences_json: Optional[str] = Field(default="[]", sa_type=EncryptedString)
    allergies_json: Optional[str] = Field(default="[]", sa_type=EncryptedString)
    preferred_loyalty_programs_json: Optional[str] = Field(default="[]")
    preferred_brands_json: Optional[str] = Field(default="[]")
    avoided_brands_json: Optional[str] = Field(default="[]")
    ui_language: str = Field(default="en")
    assistant_language: str = Field(default="en")
    total_saved_cents: int = Field(default=0)
    created_at: datetime = Field(default_factory=utc_now)

    ratings: List["RecipeRating"] = Relationship(back_populates="user")
    feedback: List["RecipeFeedback"] = Relationship(back_populates="user")
    feedbacks: List["Feedback"] = Relationship(back_populates="user")
    favorites: List["UserFavorite"] = Relationship(back_populates="user")
    nutrition_goal: Optional["UserNutritionGoal"] = Relationship(back_populates="user")
    daily_nutritions: List["DailyNutrition"] = Relationship(back_populates="user")
    pantry_items: List["PantryItem"] = Relationship(back_populates="user")
    shopping_lists: List["ShoppingList"] = Relationship(back_populates="owner")
    savings_entries: List["SavingsLedger"] = Relationship(back_populates="user")

    @property
    def allergies(self) -> List[str]:
        return _safe_json_list(self.allergies_json)

    @allergies.setter
    def allergies(self, value: List[str]):
        self.allergies_json = json.dumps(value or [])

    @property
    def dietary_preferences(self) -> List[str]:
        return _safe_json_list(self.dietary_preferences_json)

    @dietary_preferences.setter
    def dietary_preferences(self, value: List[str]):
        self.dietary_preferences_json = json.dumps(value or [])

    @property
    def preferred_loyalty_programs(self) -> List[str]:
        return _safe_json_list(self.preferred_loyalty_programs_json)

    @preferred_loyalty_programs.setter
    def preferred_loyalty_programs(self, value: List[str]):
        self.preferred_loyalty_programs_json = json.dumps(value or [])

    @property
    def preferred_brands(self) -> List[str]:
        return _safe_json_list(self.preferred_brands_json)

    @preferred_brands.setter
    def preferred_brands(self, value: List[str]):
        self.preferred_brands_json = json.dumps(value or [])

    @property
    def avoided_brands(self) -> List[str]:
        return _safe_json_list(self.avoided_brands_json)

    @avoided_brands.setter
    def avoided_brands(self, value: List[str]):
        self.avoided_brands_json = json.dumps(value or [])


class Store(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    chain: str = Field(index=True)  # Walmart, Provigo, IGA
    postal_code: str = Field(index=True)
    address: Optional[str] = None
    latitude: Optional[float] = Field(default=None)
    longitude: Optional[float] = Field(default=None)
    last_scraped_at: Optional[datetime] = Field(default=None)

    @property
    def is_stale(self) -> bool:
        if not self.last_scraped_at:
            return True
        last_scraped = self.last_scraped_at
        if last_scraped.tzinfo is not None:
            last_scraped = last_scraped.replace(tzinfo=None)
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=7)
        return last_scraped < cutoff


class Product(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    category: str = Field(index=True)  # Produce, Meat, Dairy, etc.
    unit_type: str  # kg, lb, each
    brand: Optional[str] = Field(default=None, index=True)
    upc: Optional[str] = Field(default=None, index=True)
    aisle_category: Optional[str] = Field(default=None, index=True)

    deals: List["Deal"] = Relationship(back_populates="product")


class Deal(SQLModel, table=True):
    __table_args__ = (
        Index("ix_deal_valid_window_discount", "valid_from", "valid_until", "discount_pct"),
        Index("ix_deal_store_product_valid", "store_id", "product_id", "valid_until"),
        Index("ix_deal_store_pricetype_unitprice", "store_id", "price_type", "unit_price_per_100"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    store_id: int = Field(foreign_key="store.id", index=True)
    price: float
    original_price: Optional[float] = None
    discount_pct: Optional[float] = Field(default=None, index=True)
    valid_from: date = Field(index=True)
    valid_until: date = Field(index=True)

    loyalty_program: Optional[str] = None
    loyalty_points: Optional[int] = None
    quality_score: Optional[float] = Field(default=None, index=True)
    quality_level: Optional[str] = Field(default=None)
    image_url: Optional[str] = Field(default=None)
    sale_info: Optional[str] = Field(default=None)

    price_type: str = Field(default="flyer", index=True)  # "flyer" | "shelf"
    package_size_value: Optional[float] = Field(default=None)
    package_size_unit: Optional[str] = Field(default=None)  # "g" | "ml" | "ea"
    unit_price_per_100: Optional[float] = Field(default=None, index=True)
    brand: Optional[str] = Field(default=None, index=True)
    upc: Optional[str] = Field(default=None, index=True)
    aisle_category: Optional[str] = Field(default=None, index=True)

    product: Product = Relationship(back_populates="deals")
    store: Store = Relationship(link_model=None)  # Simple relationship


class Recipe(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    cuisine: Optional[str] = None
    category: Optional[str] = None  # e.g. "Main Dish"
    meal_type: Optional[str] = None  # Breakfast, Lunch, Dinner (inferred or explicit)

    ingredients_json: str = Field(default="[]")  # JSON list of strings (display)
    instructions_json: str = Field(default="[]")  # JSON list of strings (display)
    allergens_json: str = Field(default="[]")
    dietary_tags_json: str = Field(default="[]")
    nutrition_json: str = Field(default="{}")

    prep_time_minutes: Optional[int] = None
    difficulty: Optional[str] = None
    servings: int = Field(default=4)
    image_url: Optional[str] = None
    source_url: Optional[str] = None

    # Matching helpers
    ingredients: List["RecipeIngredient"] = Relationship(back_populates="recipe")

    ratings: List["RecipeRating"] = Relationship(back_populates="recipe")
    feedback: List["RecipeFeedback"] = Relationship(back_populates="recipe")
    feedbacks: List["Feedback"] = Relationship(back_populates="recipe")
    favorited_by: List["UserFavorite"] = Relationship(back_populates="recipe")


class RecipeIngredient(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id")
    name: str = Field(index=True)  # Normalized name for matching (e.g. "chicken")
    original_text: Optional[str] = None  # "2 lbs chicken breast"

    recipe: Recipe = Relationship(back_populates="ingredients")


class MealPlan(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    start_date: date
    end_date: date
    content_json: str  # Stores the full JSON structure of meals
    created_at: datetime = Field(default_factory=utc_now)

    feedbacks: List["Feedback"] = Relationship(back_populates="meal_plan")


class RecipeRating(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    recipe_id: int = Field(foreign_key="recipe.id")
    rating: int = Field(ge=1, le=5)
    created_at: datetime = Field(default_factory=utc_now)

    user: "User" = Relationship(back_populates="ratings")
    recipe: "Recipe" = Relationship(back_populates="ratings")


class RecipeFeedback(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    recipe_id: int = Field(foreign_key="recipe.id")
    status: str  # "made_it", "skipped"
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)

    user: "User" = Relationship(back_populates="feedback")
    recipe: "Recipe" = Relationship(back_populates="feedback")


class UserFavorite(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    recipe_id: int = Field(foreign_key="recipe.id")
    created_at: datetime = Field(default_factory=utc_now)

    user: "User" = Relationship(back_populates="favorites")
    recipe: "Recipe" = Relationship(back_populates="favorited_by")


class UserNutritionGoal(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", unique=True)
    goal_type: str = Field(default="maintenance")  # "weight_loss", "muscle_gain"
    target_calories: Optional[float] = None
    target_protein: Optional[float] = None
    target_carbs: Optional[float] = None
    target_fats: Optional[float] = None
    target_fiber: Optional[float] = None
    updated_at: datetime = Field(default_factory=utc_now)

    user: "User" = Relationship(back_populates="nutrition_goal")


class DailyNutrition(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    date: date
    calories: float
    protein: float
    carbs: float
    fats: float
    fiber: Optional[float] = None
    micronutrients_json: str = Field(default="{}")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    user: "User" = Relationship(back_populates="daily_nutritions")


class PantryItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    name: str = Field(index=True)
    quantity: float = Field(default=0)
    unit: str = Field(default="each")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    user: "User" = Relationship(back_populates="pantry_items")


class Feedback(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    guest_session_token: Optional[str] = Field(default=None, index=True)
    recipe_id: Optional[int] = Field(default=None, foreign_key="recipe.id")
    meal_plan_id: Optional[int] = Field(default=None, foreign_key="mealplan.id")
    deal_id: Optional[int] = Field(default=None, foreign_key="deal.id", index=True)
    list_item_id: Optional[int] = Field(default=None, foreign_key="shoppinglistitem.id", index=True)
    issue_type: Optional[str] = Field(default=None, index=True)  # wrong_price | bad_match | out_of_stock | wrong_unit_size
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    comment: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)

    user: Optional["User"] = Relationship(back_populates="feedbacks")
    recipe: Optional["Recipe"] = Relationship(back_populates="feedbacks")
    meal_plan: Optional["MealPlan"] = Relationship(back_populates="feedbacks")


class ShoppingList(SQLModel, table=True):
    __table_args__ = (
        Index("ix_shoppinglist_owner_archived", "owner_id", "is_archived"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    guest_session_token: Optional[str] = Field(default=None, index=True)
    name: str = Field(default="My Shopping List")
    is_archived: bool = Field(default=False, index=True)
    selected_store_ids: List[int] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, default=list),
    )
    checkout_links_cache: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, default=dict),
    )
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    owner: Optional["User"] = Relationship(back_populates="shopping_lists")
    items: List["ShoppingListItem"] = Relationship(
        back_populates="shopping_list",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )
    collaborators: List["ShoppingListCollaborator"] = Relationship(
        back_populates="shopping_list",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class ShoppingListItem(SQLModel, table=True):
    __table_args__ = (
        Index("ix_shoppinglistitem_list_aisle", "list_id", "aisle_category", "is_checked"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    list_id: int = Field(foreign_key="shoppinglist.id", index=True)
    raw_text: str
    normalized_name: str = Field(index=True)
    quantity: float = Field(default=1.0)
    unit: str = Field(default="ea")
    aisle_category: str = Field(default="Grocery", index=True)
    is_checked: bool = Field(default=False)
    selected_sku_by_store: Dict[str, int] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, default=dict),
    )
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    shopping_list: Optional["ShoppingList"] = Relationship(back_populates="items")


class ShoppingListCollaborator(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    list_id: int = Field(foreign_key="shoppinglist.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    role: str = Field(default="editor")  # owner | editor | viewer
    invite_token: str = Field(unique=True, index=True)
    accepted_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=utc_now)

    shopping_list: Optional["ShoppingList"] = Relationship(back_populates="collaborators")


class SavingsLedger(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    guest_session_token: Optional[str] = Field(default=None, index=True)
    list_id: Optional[int] = Field(default=None, foreign_key="shoppinglist.id", index=True)
    chosen_store_id: int = Field(foreign_key="store.id")
    cheapest_total: float
    average_or_max_total: float
    saved_amount: float
    recorded_at: datetime = Field(default_factory=utc_now, index=True)

    user: Optional["User"] = Relationship(back_populates="savings_entries")


class ScraperLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    store_name: str = Field(index=True)
    status: str  # "success", "failure"
    scraper_type: Optional[str] = Field(default="direct")  # "direct", "flipp", "fallback"
    proxy_used: Optional[str] = None
    items_scraped: int = Field(default=0)
    duration_seconds: float = Field(default=0.0)
    error_message: Optional[str] = None
    postal_code: Optional[str] = Field(default=None)
    screenshot_path: Optional[str] = None
    html_path: Optional[str] = None
    timestamp: datetime = Field(default_factory=utc_now)


class PriceRecord(SQLModel, table=True):
    __table_args__ = (
        Index("ix_pricerecord_product_store_ts", "product_id", "store_id", "timestamp"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    store_id: int = Field(foreign_key="store.id", index=True)
    price: float
    timestamp: datetime = Field(default_factory=utc_now)
