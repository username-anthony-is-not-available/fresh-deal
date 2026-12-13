from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, Literal
from datetime import date

class Deal(BaseModel):
    """
    Standard schema for a grocery deal across different stores.
    """
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Apples",
                "price": 2.99,
                "original_price": 3.99,
                "unit": "bag",
                "store": "Provigo",
                "category": "Produce",
                "image_url": "https://example.com/apples.png",
                "sale_info": "Save $1.00"
            }
        }
    )

    name: str = Field(..., description="The name of the product")
    price: float = Field(..., description="The current sale price")
    original_price: Optional[float] = Field(None, description="The regular price if available")
    unit: str = Field("each", description="The pricing unit (e.g., kg, lb, each)")
    store: str = Field(..., description="The store name (e.g., Provigo, Metro)")
    category: str = Field("Grocery", description="The product category")
    image_url: Optional[str] = Field(None, description="URL to the product image")
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    loyalty_program: Optional[str] = None
    loyalty_points: Optional[int] = None
    sale_info: Optional[str] = Field(None, description="Raw sale text (e.g., '2 for $5.00')")
    price_type: Literal["flyer", "shelf"] = Field("flyer", description="Whether price is a flyer promo or regular shelf price")
    package_size_value: Optional[float] = Field(None, description="Numeric package size (e.g. 500 for 500g)")
    package_size_unit: Optional[Literal["g", "ml", "ea"]] = Field(None, description="Canonical package unit (g, ml, ea)")
    unit_price_per_100: Optional[float] = Field(None, description="Normalized price per 100g, 100mL, or per item")
    brand: Optional[str] = Field(None, description="Product brand if detected")
    upc: Optional[str] = Field(None, description="Universal Product Code if available")
    aisle_category: Optional[str] = Field(None, description="In-store aisle category")
