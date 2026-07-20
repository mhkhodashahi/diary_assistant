from datetime import date
from uuid import uuid4

from backend.app.domain.imports import CowObservation
from backend.app.domain.settings import FarmSettingsRead
from backend.app.repositories.analysis import InMemoryAnalysisRepository
from backend.app.repositories.imports import InMemoryImportRepository
from backend.app.repositories.settings import InMemorySettingsRepository
from backend.app.services.analysis import FarmAnalysisService
from backend.app.services.lactation_expectations import LactationExpectationModel


def _observation(
    *,
    cow_id: str,
    days_in_milk: int,
    milk_kg: float | None,
    parity: int = 2,
    lactation_record_number: int | None = None,
    farm_id=None,
    observation_date: date | None = None,
) -> CowObservation:
    return CowObservation(
        id=uuid4(),
        farm_id=farm_id or uuid4(),
        cow_id=cow_id,
        observation_date=observation_date or date(2026, 6, min(days_in_milk, 28)),
        lactation_number=parity,
        lactation_record_number=lactation_record_number,
        days_in_milk=days_in_milk,
        milk_kg=milk_kg,
        parity=parity,
        lactation_stage="early" if days_in_milk <= 100 else "mid" if days_in_milk <= 250 else "late",
    )


def test_lactation_expectation_uses_empirical_bayes_record_prior() -> None:
    farm_id = uuid4()
    observations = [
        _observation(cow_id="101", days_in_milk=42, milk_kg=31, parity=2, farm_id=farm_id),
        _observation(cow_id="102", days_in_milk=50, milk_kg=33, parity=2, farm_id=farm_id),
        _observation(cow_id="103", days_in_milk=58, milk_kg=35, parity=2, farm_id=farm_id),
    ]

    prediction = LactationExpectationModel(observations).predict(
        _observation(cow_id="104", days_in_milk=55, milk_kg=25, parity=2, farm_id=farm_id)
    )

    assert prediction.expected_milk_kg == 33
    assert prediction.model_name == "empirical_bayes_record_prior"
    assert prediction.confidence_level == "medium"


def test_lactation_expectation_uses_global_record_prior_when_parity_context_is_sparse() -> None:
    farm_id = uuid4()
    observations = [
        _observation(cow_id="101", days_in_milk=42, milk_kg=30, parity=1, farm_id=farm_id),
        _observation(cow_id="102", days_in_milk=180, milk_kg=24, parity=1, farm_id=farm_id),
    ]

    prediction = LactationExpectationModel(observations).predict(
        _observation(cow_id="103", days_in_milk=48, milk_kg=18, parity=1, farm_id=farm_id)
    )

    assert prediction.expected_milk_kg == 27
    assert prediction.model_name == "empirical_bayes_record_prior"
    assert prediction.confidence_level == "medium"


def test_lactation_expectation_uses_sequence_when_import_marker_record_repeats() -> None:
    farm_id = uuid4()
    cow_1011_actuals = [52.6, 57.6, 44.4, 59.9, 61.7, 55.8, 47.0, 46.0, 43.8]
    cow_1011_dims = [29, 59, 87, 118, 146, 176, 209, 243, 273]
    reference_actuals = [40.0, 42.0, 44.0, 46.0, 48.0, 46.0, 44.0, 42.0, 40.0]
    reference_dims = [31, 61, 91, 121, 151, 181, 211, 241, 271]
    observations = [
        _observation(
            cow_id="1011",
            days_in_milk=dim,
            milk_kg=milk,
            parity=2,
            lactation_record_number=9,
            farm_id=farm_id,
            observation_date=date(2015, index, 1),
        )
        for index, (dim, milk) in enumerate(zip(cow_1011_dims, cow_1011_actuals, strict=True), start=1)
    ]
    observations.extend(
        _observation(
            cow_id="reference",
            days_in_milk=dim,
            milk_kg=milk,
            parity=2,
            lactation_record_number=9,
            farm_id=farm_id,
            observation_date=date(2015, index, 2),
        )
        for index, (dim, milk) in enumerate(zip(reference_dims, reference_actuals, strict=True), start=1)
    )

    predictions = [LactationExpectationModel(observations).predict(observation) for observation in observations[:9]]

    assert len({prediction.expected_milk_kg for prediction in predictions}) > 1
    assert predictions[0].model_name == "empirical_bayes_record_prior"
    assert predictions[-1].model_name == "empirical_bayes_prefix_residual"


def test_analysis_metrics_use_expected_minus_actual_loss_formula() -> None:
    farm_id = uuid4()
    observations = [
        _observation(cow_id="101", days_in_milk=42, milk_kg=31, parity=2, farm_id=farm_id),
        _observation(cow_id="102", days_in_milk=50, milk_kg=33, parity=2, farm_id=farm_id),
        _observation(cow_id="103", days_in_milk=58, milk_kg=35, parity=2, farm_id=farm_id),
        _observation(cow_id="104", days_in_milk=55, milk_kg=25, parity=2, farm_id=farm_id),
    ]
    service = FarmAnalysisService(
        InMemoryAnalysisRepository(InMemoryImportRepository()),
        InMemorySettingsRepository(),
    )

    metrics = service._build_metrics(  # noqa: SLF001 - targeted unit coverage for deterministic metric math.
        observations,
        FarmSettingsRead(farm_id=farm_id, milk_price_per_kg=0.5),
    )
    weak_cow_metric = next(metric for metric in metrics if metric.cow_id == "104")

    assert weak_cow_metric.actual_milk_kg == 25
    assert weak_cow_metric.expected_milk_kg == 31
    assert weak_cow_metric.milk_gap_kg == 6
    assert weak_cow_metric.milk_loss_kg == 6
    assert weak_cow_metric.milk_loss_pct == 19.35
    assert weak_cow_metric.revenue_loss_eur_per_day == 3
    assert weak_cow_metric.estimated_revenue_loss == 3
