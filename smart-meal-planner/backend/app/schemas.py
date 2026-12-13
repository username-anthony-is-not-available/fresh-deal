import datetime
from pydantic import BaseModel, Field, EmailStr, ConfigDict, field_validator
from typing import Optional, List, Dict, Any, Union, Literal


class UserBase(BaseModel):
    email: EmailStr
    postal_code: str
    household_size: int
    dietary_preferences: Optional[List[str]] = []
    allergies: Optional[List[str]] = []
    preferred_loyalty_programs: Optional[List[str]] = []
    preferred_brands: Optional[List[str]] = []
    avoided_brands: Optional[List[str]] = []
    ui_language: Literal["en", "fr"] = "en"
    assistant_language: Literal["en", "fr"] = "en"


class UserCreate(UserBase):
    password: str
    guest_session_token: Optional[str] = None


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    email: Optional[EmailStr] = None
    postal_code: Optional[str] = None
    household_size: Optional[int] = None
    dietary_preferences: Optional[List[str]] = None
    allergies: Optional[List[str]] = None
    preferred_loyalty_programs: Optional[List[str]] = None
    preferred_brands: Optional[List[str]] = None
    avoided_brands: Optional[List[str]] = None
    ui_language: Optional[Literal["en", "fr"]] = None
    assistant_language: Optional[Literal["en", "fr"]] = None
    email_digest_enabled: Optional[bool] = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: Optional[str] = None
    postal_code: str
    household_size: int
    dietary_preferences: Optional[List[str]] = None
    allergies: Optional[List[str]] = None
    preferred_loyalty_programs: Optional[List[str]] = None
    preferred_brands: List[str] = []
    avoided_brands: List[str] = []
    ui_language: str = "en"
    assistant_language: str = "en"
    total_saved_cents: int = 0
    email_digest_enabled: bool = False


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "recipe_id": 1,
                "meal_plan_id": None,
                "rating": 5,
                "comment": "This recipe was delicious and very affordable!",
            }
        }
    )
    user_id: Optional[int] = None
    recipe_id: Optional[int] = None
    meal_plan_id: Optional[int] = None
    deal_id: Optional[int] = None
    list_item_id: Optional[int] = None
    issue_type: Optional[Literal["wrong_price", "bad_match", "out_of_stock", "wrong_unit_size"]] = None
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    comment: Optional[str] = None


class FeedbackRead(FeedbackCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: Optional[int] = None
    guest_session_token: Optional[str] = None
    created_at: datetime.datetime


class NutritionSummaryRead(BaseModel):
    totals: dict
    daily_averages: dict


class RecipeRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "name": "Spaghetti Bolognese",
                "cuisine": "Italian",
                "meal_type": "Dinner",
                "prep_time_minutes": 60,
                "difficulty": "Easy",
                "ingredients": ["ground beef", "spaghetti", "tomato sauce"],
                "substitutions": {"ground beef": ["ground turkey", "lentils"]},
            }
        }
    )
    id: int
    name: str
    cuisine: Optional[str] = None
    meal_type: Optional[str] = None
    prep_time_minutes: Optional[int] = None
    difficulty: Optional[str] = None
    servings: int = 4
    ingredients: List[Any] = []
    substitutions: Dict[str, List[str]] = {}
    allergens: list[str] = []
    average_rating: float = 0


class RecipeIngestion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: Optional[str] = None
    name: str
    cuisine: Optional[str] = None
    meal_type: Optional[str] = "Dinner"
    prep_time_minutes: Optional[int] = 30
    difficulty: Optional[str] = "easy"
    servings: int = 4
    ingredients: List[Any]
    nutrition: Optional[Dict[str, Any]] = None
    instructions: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    dietary_tags: Optional[List[str]] = None
    allergens: Optional[List[str]] = None


class RecipeFeedbackCreate(BaseModel):
    status: str
    notes: Optional[str] = None


class RecipeRatingCreate(BaseModel):
    rating: int = Field(..., ge=1, le=5)


class RecipeRatingRead(RecipeRatingCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    recipe_id: int


class UserNutritionGoalCreate(BaseModel):
    goal_type: str = "maintenance"
    target_calories: Optional[float] = Field(None, ge=500, le=10000)
    target_protein: Optional[float] = Field(None, ge=0, le=1000)
    target_carbs: Optional[float] = Field(None, ge=0, le=1000)
    target_fats: Optional[float] = Field(None, ge=0, le=1000)
    target_fiber: Optional[float] = Field(None, ge=0, le=200)


class UserNutritionGoalRead(UserNutritionGoalCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    updated_at: Optional[datetime.datetime] = None


class DailyNutritionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    date: Union[datetime.date, str]
    calories: float
    protein: float
    carbs: float
    fats: float
    fiber: Optional[float] = None
    micronutrients_json: str = "{}"
    created_at: Optional[datetime.datetime] = None


class DietaryProfileRead(BaseModel):
    key: str
    label: str
    macro_split: Dict[str, float]
    max_carbs_g: Optional[float] = None
    max_sodium_mg: Optional[float] = None
    min_protein_pct: Optional[float] = None
    min_fiber_g: float
    micronutrients_to_watch: List[str] = []


class RecommendedNutritionRequest(BaseModel):
    goal_type: str = "maintenance"
    base_calories: Optional[float] = Field(None, ge=800, le=8000)
    dietary_restrictions: Optional[List[str]] = None
    apply_to_goal: bool = False


class RecommendedNutritionRead(BaseModel):
    goal_type: str
    target_calories: float
    target_protein: float
    target_carbs: float
    target_fats: float
    target_fiber: float
    max_sodium_mg: Optional[float] = None
    restrictions_applied: List[str] = []
    micronutrients_to_watch: List[str] = []


class DietaryComplianceRead(BaseModel):
    days_analyzed: int
    restrictions: List[str] = []
    allergies: List[str] = []
    averages: Dict[str, float]
    recommended_targets: RecommendedNutritionRead
    compliance_score: int
    status: str
    warnings: List[str] = []
    conflicts: List[Dict[str, Any]] = []
    micronutrients_to_watch: List[str] = []


class DealRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    store_id: int
    price: float
    original_price: Optional[float] = None
    discount_pct: Optional[float] = None
    valid_from: Optional[datetime.date] = None
    valid_until: Optional[datetime.date] = None
    loyalty_program: Optional[str] = None
    loyalty_points: Optional[int] = None
    sale_info: Optional[str] = None
    image_url: Optional[str] = None
    quality_score: Optional[float] = None
    quality_level: Optional[str] = None
    price_type: str = "flyer"
    package_size_value: Optional[float] = None
    package_size_unit: Optional[str] = None
    unit_price_per_100: Optional[float] = None
    brand: Optional[str] = None
    upc: Optional[str] = None
    aisle_category: Optional[str] = None


class PantryItemCreate(BaseModel):
    name: str
    quantity: float = 1.0
    unit: str = "each"


class PantryAddRequest(BaseModel):
    items: List[PantryItemCreate]


class PantryItemRead(BaseModel):
    id: Optional[int] = None
    user_id: int
    name: str
    quantity: float
    unit: str
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = ConfigDict(from_attributes=True)


# --- SAVR-Parity Schemas ---

class StoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    chain: str
    postal_code: str
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    distance_km: Optional[float] = None
    is_stale: bool = False


class ShoppingListItemCreate(BaseModel):
    raw_text: str = Field(..., min_length=1, max_length=255)
    quantity: Optional[float] = Field(default=None, gt=0)
    unit: Optional[str] = None
    aisle_category: Optional[str] = None


class BulkItemsCreate(BaseModel):
    items: Optional[List[ShoppingListItemCreate]] = None
    raw_text: Optional[str] = None


class ShoppingListItemUpdate(BaseModel):
    raw_text: Optional[str] = Field(default=None, min_length=1, max_length=255)
    quantity: Optional[float] = Field(default=None, gt=0)
    unit: Optional[str] = None
    aisle_category: Optional[str] = None
    is_checked: Optional[bool] = None
    selected_sku_by_store: Optional[Dict[str, int]] = None


class ShoppingListItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    list_id: int
    raw_text: str
    normalized_name: str
    quantity: float
    unit: str
    aisle_category: str
    is_checked: bool
    selected_sku_by_store: Dict[str, int] = {}
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None


class CollaboratorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    list_id: int
    user_id: Optional[int] = None
    user_email: Optional[str] = None
    role: str
    invite_token: str
    accepted_at: Optional[datetime.datetime] = None
    created_at: Optional[datetime.datetime] = None


class ShoppingListCreate(BaseModel):
    name: str = Field(default="My Shopping List", min_length=1, max_length=160)
    selected_store_ids: List[int] = Field(default_factory=list)
    items: List[ShoppingListItemCreate] = Field(default_factory=list)
    raw_text: Optional[str] = None

    @field_validator("selected_store_ids")
    @classmethod
    def validate_max_five_stores(cls, v: List[int]) -> List[int]:
        deduped = list(dict.fromkeys(v))
        if len(deduped) > 5:
            raise ValueError("A maximum of 5 stores can be selected per shopping list.")
        return deduped


class ShoppingListUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    is_archived: Optional[bool] = None
    selected_store_ids: Optional[List[int]] = None

    @field_validator("selected_store_ids")
    @classmethod
    def validate_max_five_stores(cls, v: Optional[List[int]]) -> Optional[List[int]]:
        if v is None:
            return None
        deduped = list(dict.fromkeys(v))
        if len(deduped) > 5:
            raise ValueError("A maximum of 5 stores can be selected per shopping list.")
        return deduped


class ShoppingListRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    owner_id: Optional[int] = None
    guest_session_token: Optional[str] = None
    name: str
    is_archived: bool = False
    selected_store_ids: List[int] = []
    role: str = "owner"
    items: List[ShoppingListItemRead] = []
    collaborators: List[CollaboratorRead] = []
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None


class SkuMatchOption(BaseModel):
    deal_id: int
    product_id: int
    store_id: int
    name: str
    brand: Optional[str] = None
    upc: Optional[str] = None
    price: float
    original_price: Optional[float] = None
    price_type: str = "flyer"
    package_size_value: Optional[float] = None
    package_size_unit: Optional[str] = None
    unit_price_per_100: Optional[float] = None
    discount_pct: Optional[float] = None
    loyalty_program: Optional[str] = None
    loyalty_points: Optional[int] = None
    image_url: Optional[str] = None
    aisle_category: Optional[str] = None
    match_score: float = 0.0
    is_preferred_brand: bool = False
    is_avoided_brand: bool = False


class StoreItemMatches(BaseModel):
    recommended: Optional[SkuMatchOption] = None
    selected_deal_id: Optional[int] = None
    alternatives: List[SkuMatchOption] = []


class ItemStoreComparison(BaseModel):
    list_item_id: int
    raw_text: str
    normalized_name: str
    quantity: float
    unit: str
    aisle_category: str
    is_checked: bool
    selected_sku_by_store: Dict[str, int] = {}
    matches_by_store: Dict[int, StoreItemMatches] = {}


class StoreBasketSummary(BaseModel):
    store_id: int
    store_name: str
    chain: str
    shelf_total: float
    unit_price_total: float
    matched_count: int
    missing_count: int
    is_best_shelf: bool = False
    is_best_unit: bool = False
    is_best: bool = False


class BasketComparisonResponse(BaseModel):
    list_id: int
    price_mode: Literal["shelf", "unit"] = "shelf"
    stores: List[StoreBasketSummary] = []
    items: List[ItemStoreComparison] = []
    best_store_id: Optional[int] = None


class CartMatchRequest(BaseModel):
    source_store_id: int
    list_item_id: int
    selected_deal_id: int


class CartMatchResponse(BaseModel):
    list_item_id: int
    source_store_id: int
    selected_deal_id: int
    updated_sku_by_store: Dict[str, int] = {}
    matched_details: Dict[int, SkuMatchOption] = {}


class CompleteTripRequest(BaseModel):
    chosen_store_id: int
    comparison_baseline: Literal["average", "max"] = "average"


class SavingsLedgerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    list_id: Optional[int] = None
    chosen_store_id: int
    cheapest_total: float
    average_or_max_total: float
    saved_amount: float
    recorded_at: datetime.datetime


class SavingsSummaryRead(BaseModel):
    total_saved_cents: int
    total_saved_dollars: float
    trips_count: int
    recent_trips: List[SavingsLedgerRead] = []


class ItemMatchFeedbackCreate(BaseModel):
    deal_id: Optional[int] = None
    list_item_id: Optional[int] = None
    issue_type: Literal["wrong_price", "bad_match", "out_of_stock", "wrong_unit_size"]
    comment: Optional[str] = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    list_id: Optional[int] = None
    language: Optional[Literal["en", "fr"]] = None
    postal_code: Optional[str] = None
    history: List[ChatMessage] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    reply: str
    language: Literal["en", "fr"]
    intent: str
    actions_taken: List[Dict[str, Any]] = []
    affected_list_id: Optional[int] = None
    parsed_items: List[ShoppingListItemRead] = []
    deals: List[Dict[str, Any]] = []


class PhotoImportResponse(BaseModel):
    list_id: int
    items_added: List[ShoppingListItemRead] = []
    comparison: Optional[BasketComparisonResponse] = None
    warnings: List[str] = []


class CheckoutLinkRequest(BaseModel):
    provider: Literal["instacart", "pc_express", "voila", "copyable"]
    store_id: Optional[int] = None


class CheckoutLinkResponse(BaseModel):
    provider: str
    url: Optional[str] = None
    cached: bool = False
    fallback_text: str
    line_items_count: int
    expires_at: Optional[datetime.datetime] = None
    payload: Optional[Dict[str, Any]] = None


class ShareListRequest(BaseModel):
    role: Literal["editor", "viewer"] = "editor"


class ShareListResponse(BaseModel):
    list_id: int
    invite_token: str
    invite_url: str
    role: str


class CollaboratorUpdateRequest(BaseModel):
    role: Literal["editor", "viewer"]


class GuestMigrateRequest(BaseModel):
    guest_session_token: str = Field(..., min_length=4, max_length=128)


class GuestMigrateResponse(BaseModel):
    migrated_list_ids: List[int] = []
    migrated_savings_count: int = 0
    migrated_feedback_count: int = 0

