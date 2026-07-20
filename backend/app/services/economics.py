from backend.app.domain.settings import FarmSettingsRead, MarginPreviewRequest, MarginPreviewResponse


def calculate_margin_components(
    farm_settings: FarmSettingsRead,
    *,
    milk_kg: float,
    ration_group: str | None = None,
    feed_cost_eur: float | None = None,
    medicine_cost_eur: float | None = None,
    vet_cost_eur: float | None = None,
    other_cost_eur: float | None = None,
) -> tuple[float, float, float, float, float, float]:
    ration_group_costs = farm_settings.ration_group_costs_json or {}
    feed_cost = feed_cost_eur
    if feed_cost is None:
        feed_cost = ration_group_costs.get(ration_group or "", farm_settings.default_feed_cost_eur)
    medicine_cost = medicine_cost_eur if medicine_cost_eur is not None else farm_settings.default_medicine_cost_eur
    vet_cost = vet_cost_eur if vet_cost_eur is not None else farm_settings.default_vet_cost_eur
    other_cost = other_cost_eur if other_cost_eur is not None else farm_settings.default_other_cost_eur
    milk_revenue = round(milk_kg * farm_settings.milk_price_per_kg, 2)
    estimated_daily_margin = round(milk_revenue - feed_cost - medicine_cost - vet_cost - other_cost, 2)
    return (
        milk_revenue,
        round(feed_cost, 2),
        round(medicine_cost, 2),
        round(vet_cost, 2),
        round(other_cost, 2),
        estimated_daily_margin,
    )


def calculate_estimated_daily_margin(
    farm_settings: FarmSettingsRead,
    payload: MarginPreviewRequest,
) -> MarginPreviewResponse:
    milk_revenue, feed_cost, medicine_cost, vet_cost, other_cost, estimated_daily_margin = calculate_margin_components(
        farm_settings,
        milk_kg=payload.milk_kg,
        ration_group=payload.ration_group,
        feed_cost_eur=payload.feed_cost_eur,
        medicine_cost_eur=payload.medicine_cost_eur,
        vet_cost_eur=payload.vet_cost_eur,
        other_cost_eur=payload.other_cost_eur,
    )
    return MarginPreviewResponse(
        milk_kg=payload.milk_kg,
        milk_price_per_kg=farm_settings.milk_price_per_kg,
        milk_revenue=milk_revenue,
        feed_cost_eur=feed_cost,
        medicine_cost_eur=medicine_cost,
        vet_cost_eur=vet_cost,
        other_cost_eur=other_cost,
        estimated_daily_margin=estimated_daily_margin,
        ration_group=payload.ration_group,
    )
