from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


DEFAULT_MILK_PRICE_PER_KG = 0.47
DEFAULT_FEED_COST_EUR = 6.2
DEFAULT_MEDICINE_COST_EUR = 0.5
DEFAULT_VET_COST_EUR = 0.4
DEFAULT_OTHER_COST_EUR = 0.3

DEFAULT_RATION_GROUP_COSTS = {
    "high_yield": 8.5,
    "mid_lactation": 7.2,
    "late_lactation": 5.4,
    "dry": 3.1,
    "sick": 9.8,
}


class FarmSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    farm_id: UUID
    milk_price_per_kg: float = DEFAULT_MILK_PRICE_PER_KG
    default_feed_cost_eur: float = DEFAULT_FEED_COST_EUR
    default_medicine_cost_eur: float = DEFAULT_MEDICINE_COST_EUR
    default_vet_cost_eur: float = DEFAULT_VET_COST_EUR
    default_other_cost_eur: float = DEFAULT_OTHER_COST_EUR
    currency: str = "EUR"
    ration_group_costs_json: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_RATION_GROUP_COSTS))
    updated_by_user_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class FarmSettingsUpdate(BaseModel):
    milk_price_per_kg: float = Field(ge=0)
    default_feed_cost_eur: float = Field(ge=0)
    default_medicine_cost_eur: float = Field(ge=0)
    default_vet_cost_eur: float = Field(ge=0)
    default_other_cost_eur: float = Field(ge=0)
    currency: str = Field(default="EUR", min_length=1, max_length=8)
    ration_group_costs_json: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_RATION_GROUP_COSTS))


class FarmRuleSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    farm_id: UUID
    high_scc_threshold: int = 400
    very_high_scc_threshold: int = 1000
    severe_scc_threshold: int = 5000
    low_protein_threshold: float = 3.2
    good_protein_threshold: float = 3.6
    low_margin_threshold: float = 0.0
    fat_protein_ratio_low_threshold: float | None = None
    fat_protein_ratio_high_threshold: float | None = None
    urea_low_threshold: float | None = None
    urea_high_threshold: float | None = None
    early_lactation_min_milk_kg: float = 25.0
    mid_lactation_min_milk_kg: float = 22.0
    late_lactation_min_milk_kg: float = 15.0
    updated_by_user_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class FarmRuleSettingsUpdate(BaseModel):
    high_scc_threshold: int = Field(ge=0)
    very_high_scc_threshold: int = Field(ge=0)
    severe_scc_threshold: int = Field(ge=0)
    low_protein_threshold: float = Field(ge=0)
    good_protein_threshold: float = Field(ge=0)
    low_margin_threshold: float
    fat_protein_ratio_low_threshold: float | None = Field(default=None, ge=0)
    fat_protein_ratio_high_threshold: float | None = Field(default=None, ge=0)
    urea_low_threshold: float | None = Field(default=None, ge=0)
    urea_high_threshold: float | None = Field(default=None, ge=0)
    early_lactation_min_milk_kg: float = Field(ge=0)
    mid_lactation_min_milk_kg: float = Field(ge=0)
    late_lactation_min_milk_kg: float = Field(ge=0)


class MarginPreviewRequest(BaseModel):
    milk_kg: float = Field(ge=0)
    ration_group: str | None = None
    feed_cost_eur: float | None = Field(default=None, ge=0)
    medicine_cost_eur: float | None = Field(default=None, ge=0)
    vet_cost_eur: float | None = Field(default=None, ge=0)
    other_cost_eur: float | None = Field(default=None, ge=0)


class MarginPreviewResponse(BaseModel):
    milk_kg: float
    milk_price_per_kg: float
    milk_revenue: float
    feed_cost_eur: float
    medicine_cost_eur: float
    vet_cost_eur: float
    other_cost_eur: float
    estimated_daily_margin: float
    ration_group: str | None = None
