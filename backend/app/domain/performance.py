from dataclasses import dataclass


@dataclass(frozen=True)
class MilkLossEstimate:
    expected_milk_kg: float | None
    actual_milk_kg: float | None
    milk_gap_kg: float | None
    milk_loss_kg: float | None
    milk_loss_pct: float | None
    revenue_loss_eur_per_day: float | None

    @classmethod
    def from_actual_expected(
        cls,
        *,
        actual_milk_kg: float | None,
        expected_milk_kg: float | None,
        milk_price_per_kg: float,
    ) -> "MilkLossEstimate":
        milk_gap = (
            round(expected_milk_kg - actual_milk_kg, 2)
            if actual_milk_kg is not None and expected_milk_kg is not None
            else None
        )
        milk_loss = round(max(0.0, milk_gap), 2) if milk_gap is not None else None
        milk_loss_pct = (
            round((milk_loss / expected_milk_kg) * 100, 2)
            if milk_loss is not None and milk_loss > 0 and expected_milk_kg
            else 0.0 if milk_loss is not None
            else None
        )
        revenue_loss = round(milk_loss * milk_price_per_kg, 2) if milk_loss is not None else None
        return cls(
            expected_milk_kg=expected_milk_kg,
            actual_milk_kg=actual_milk_kg,
            milk_gap_kg=milk_gap,
            milk_loss_kg=milk_loss,
            milk_loss_pct=milk_loss_pct,
            revenue_loss_eur_per_day=revenue_loss,
        )

    def recoverable_loss(self, current_margin: float | None) -> float | None:
        if current_margin is None and self.revenue_loss_eur_per_day is None:
            return None
        margin_loss = abs(current_margin) if current_margin is not None and current_margin < 0 else 0.0
        revenue_loss = self.revenue_loss_eur_per_day or 0.0
        return round(max(margin_loss, revenue_loss), 2)
