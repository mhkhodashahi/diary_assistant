from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import ceil

from backend.app.domain.imports import CowObservation


MODEL_VERSION = "empirical_bayes_residual_v2"
EMPIRICAL_BAYES_SHRINKAGE = 30.0
FIRST_FORECAST_ORIGIN = 1
LAST_FORECAST_ORIGIN = 5
ARTICLE_TARGET_RECORDS = 9
APPROX_MONTH_DAYS = 30


@dataclass(frozen=True)
class LactationExpectation:
    expected_milk_kg: float | None
    confidence_level: str
    confidence_note: str
    model_name: str
    model_version: str = MODEL_VERSION


@dataclass(frozen=True)
class LactationForecast:
    target_record_number: int
    target_days_in_milk: int | None
    expected_milk_kg: float | None
    prior_milk_kg: float | None
    predicted_residual_kg: float | None
    confidence_level: str
    confidence_note: str
    model_name: str
    model_version: str = MODEL_VERSION


@dataclass(frozen=True)
class _CurveKey:
    cow_id: str
    lactation_number: int


@dataclass(frozen=True)
class _PriorKey:
    parity: int | None
    record_number: int


@dataclass(frozen=True)
class _CurvePoint:
    observation: CowObservation
    curve_key: _CurveKey
    parity: int | None
    record_number: int


@dataclass(frozen=True)
class _PriorCell:
    expected_milk_kg: float
    count: int
    raw_mean: float
    global_record_mean: float
    shrinkage_weight: float


class LactationExpectationModel:
    """Article-aligned empirical-Bayes prior plus prefix-residual milk model.

    The article models monthly test-day milk as:
        y_i,m = mu_p(i),m + r_i,m

    where mu is an empirical-Bayes parity-by-record prior:
        w_p,m = n_p,m / (n_p,m + lambda)
        mu_p,m = w_p,m * mean_y_p,m + (1 - w_p,m) * mean_y_.,m

    For app usage, `predict()` estimates the expected value for one observed
    record. For article-style future prediction, `forecast_curve()` uses the
    available prefix records and adds the mean observed prefix residual to each
    future parity-record prior, matching the paper's prefix-residual baseline.
    """

    def __init__(
        self,
        observations: Sequence[CowObservation],
        *,
        shrinkage_lambda: float = EMPIRICAL_BAYES_SHRINKAGE,
    ) -> None:
        self._shrinkage_lambda = max(float(shrinkage_lambda), 0.0)
        usable = [
            observation for observation in observations if self._usable(observation)
        ]

        self._points = self._build_curve_points(usable)
        self._points_by_id = {point.observation.id: point for point in self._points}
        self._points_by_curve: dict[_CurveKey, list[_CurvePoint]] = defaultdict(list)
        self._cow_observation_counts: dict[str, int] = defaultdict(int)
        for point in self._points:
            self._points_by_curve[point.curve_key].append(point)
            self._cow_observation_counts[point.observation.cow_id] += 1

        self._global_record_means = self._build_record_means(
            (point.record_number for point in self._points),
            self._points,
        )
        self._parity_record_means = self._build_parity_record_means(self._points)
        self._prior_cells = self._build_prior_cells()
        self._parity_averages = self._build_parity_averages(self._points)
        self._herd_average = self._average(
            point.observation.milk_kg for point in self._points
        )
        self._mean_dim_by_record = self._build_mean_dim_by_record(self._points)

    def predict(self, observation: CowObservation) -> LactationExpectation:
        if observation.milk_kg is None:
            return LactationExpectation(
                expected_milk_kg=None,
                confidence_level="low",
                confidence_note="Confidence: low. Milk value is missing, so expected-vs-actual milk cannot be calculated.",
                model_name="missing_milk",
            )
        if observation.dry:
            return LactationExpectation(
                expected_milk_kg=0.0,
                confidence_level="high",
                confidence_note="Confidence: high. Dry cow records expect 0 kg milk.",
                model_name="dry_cow_zero",
            )

        record_number = self._record_number_for(observation)
        if record_number is None:
            fallback = self._fallback_average(observation)
            return LactationExpectation(
                expected_milk_kg=fallback,
                confidence_level="low",
                confidence_note="Confidence: low. Monthly record number could not be inferred, so a parity/herd average is used.",
                model_name="empirical_bayes_prior_fallback",
            )

        parity = self._parity_for(observation)
        prior = self._prior_value(parity, record_number)
        if prior is None:
            fallback = self._fallback_average(observation)
            return LactationExpectation(
                expected_milk_kg=fallback,
                confidence_level="low",
                confidence_note="Confidence: low. No usable herd prior was available for this monthly record, so a parity/herd average is used.",
                model_name="empirical_bayes_prior_fallback",
            )

        prefix_residual = self._mean_prefix_residual(observation, record_number)
        expected = prior + (prefix_residual or 0.0)
        confidence, note = self._confidence_note(
            observation=observation,
            parity=parity,
            record_number=record_number,
            used_prefix_residual=prefix_residual is not None,
        )
        model_name = (
            "empirical_bayes_prefix_residual"
            if prefix_residual is not None
            else "empirical_bayes_record_prior"
        )

        return LactationExpectation(
            expected_milk_kg=round(max(0.0, expected), 2),
            confidence_level=confidence,
            confidence_note=note,
            model_name=model_name,
        )

    def forecast_curve(
        self,
        observations: Sequence[CowObservation],
        *,
        forecast_origin: int | None = None,
        max_target_record: int = ARTICLE_TARGET_RECORDS,
    ) -> list[LactationForecast]:
        """Forecast future monthly records from an observed current-lactation prefix.

        `forecast_origin` is the article's k. When omitted, the method uses the
        number of provided records capped at k = 5. Future target records are
        predicted independently for m = k + 1, ..., max_target_record.
        """

        curve_points = self._build_curve_points(
            [observation for observation in observations if self._usable(observation)]
        )
        if not curve_points:
            return []

        curve_points.sort(key=lambda point: point.record_number)
        k = (
            forecast_origin
            if forecast_origin is not None
            else min(len(curve_points), LAST_FORECAST_ORIGIN)
        )
        k = max(
            FIRST_FORECAST_ORIGIN, min(k, LAST_FORECAST_ORIGIN, max_target_record - 1)
        )
        prefix_points = [point for point in curve_points if point.record_number <= k]
        if not prefix_points:
            return []

        parity = prefix_points[-1].parity
        prefix_residual = self._mean_residual_for_points(prefix_points)
        predicted_residual = prefix_residual if prefix_residual is not None else 0.0

        forecasts: list[LactationForecast] = []
        for target_record_number in range(k + 1, max_target_record + 1):
            prior = self._prior_value(parity, target_record_number)
            if prior is None:
                expected = self._fallback_average(prefix_points[-1].observation)
                confidence = "low"
                note = "Confidence: low. The target monthly record lacks a herd prior, so a parity/herd average is used."
                model_name = "empirical_bayes_prior_fallback"
            else:
                expected = max(0.0, prior + predicted_residual)
                confidence = "medium" if prefix_residual is not None else "low"
                note = (
                    "Confidence: medium. Forecast uses the empirical-Bayes parity-record prior plus the cow's observed mean prefix residual."
                    if prefix_residual is not None
                    else "Confidence: low. Forecast uses the empirical-Bayes parity-record prior without cow-specific prefix residuals."
                )
                model_name = (
                    "empirical_bayes_prefix_residual_forecast"
                    if prefix_residual is not None
                    else "empirical_bayes_record_prior"
                )

            forecasts.append(
                LactationForecast(
                    target_record_number=target_record_number,
                    target_days_in_milk=self._mean_dim_by_record.get(
                        target_record_number
                    ),
                    expected_milk_kg=round(expected, 2)
                    if expected is not None
                    else None,
                    prior_milk_kg=round(prior, 2) if prior is not None else None,
                    predicted_residual_kg=round(predicted_residual, 2)
                    if prior is not None
                    else None,
                    confidence_level=confidence,
                    confidence_note=note,
                    model_name=model_name,
                )
            )
        return forecasts

    @staticmethod
    def _usable(observation: CowObservation) -> bool:
        return (
            observation.milk_kg is not None
            and observation.milk_kg > 0
            and observation.days_in_milk is not None
            and observation.days_in_milk > 0
            and not observation.dry
        )

    @classmethod
    def _build_curve_points(
        cls, observations: Sequence[CowObservation]
    ) -> list[_CurvePoint]:
        grouped: dict[_CurveKey, list[CowObservation]] = defaultdict(list)
        for observation in observations:
            grouped[cls._curve_key_for(observation)].append(observation)

        points: list[_CurvePoint] = []
        for curve_key, curve_observations in grouped.items():
            curve_observations.sort(
                key=lambda item: (item.observation_date, item.days_in_milk, item.id)
            )
            for sequence_number, observation in enumerate(curve_observations, start=1):
                points.append(
                    _CurvePoint(
                        observation=observation,
                        curve_key=curve_key,
                        parity=cls._parity_for(observation),
                        record_number=cls._record_number_for_curve(
                            observation,
                            sequence_number=sequence_number,
                            curve_observations=curve_observations,
                        ),
                    )
                )
        return points

    @staticmethod
    def _curve_key_for(observation: CowObservation) -> _CurveKey:
        return _CurveKey(
            cow_id=observation.cow_id, lactation_number=observation.lactation_number
        )

    @staticmethod
    def _parity_for(observation: CowObservation) -> int | None:
        if observation.parity is not None:
            return observation.parity
        if observation.lactation_number > 0:
            return observation.lactation_number
        return None

    @staticmethod
    def _record_number_from_observation(observation: CowObservation) -> int | None:
        if (
            observation.lactation_record_number is not None
            and observation.lactation_record_number > 0
        ):
            return observation.lactation_record_number
        return None

    @classmethod
    def _record_number_for_curve(
        cls,
        observation: CowObservation,
        *,
        sequence_number: int,
        curve_observations: Sequence[CowObservation],
    ) -> int:
        explicit = cls._record_number_from_observation(observation)
        explicit_values = [
            value
            for value in (
                cls._record_number_from_observation(candidate)
                for candidate in curve_observations
            )
            if value is not None
        ]
        if len(explicit_values) > 1 and len(set(explicit_values)) == 1:
            return sequence_number
        return explicit or sequence_number

    def _record_number_for(self, observation: CowObservation) -> int | None:
        point = self._points_by_id.get(observation.id)
        if point:
            return point.record_number

        explicit_record = self._record_number_from_observation(observation)
        if explicit_record is not None:
            return explicit_record

        if observation.days_in_milk is None or observation.days_in_milk <= 0:
            return None
        if self._mean_dim_by_record:
            return min(
                self._mean_dim_by_record,
                key=lambda record_number: abs(
                    self._mean_dim_by_record[record_number] - observation.days_in_milk
                ),
            )
        return max(1, ceil(observation.days_in_milk / APPROX_MONTH_DAYS))

    @staticmethod
    def _average(values: Iterable[float | None]) -> float | None:
        cleaned = [float(value) for value in values if value is not None]
        if not cleaned:
            return None
        return sum(cleaned) / len(cleaned)

    def _build_record_means(
        self,
        record_numbers: Iterable[int],
        points: Sequence[_CurvePoint],
    ) -> dict[int, tuple[float, int]]:
        wanted = set(record_numbers)
        means: dict[int, tuple[float, int]] = {}
        for record_number in wanted:
            values = [
                float(point.observation.milk_kg)
                for point in points
                if point.record_number == record_number
                and point.observation.milk_kg is not None
            ]
            average = self._average(values)
            if average is not None:
                means[record_number] = (average, len(values))
        return means

    def _build_parity_record_means(
        self, points: Sequence[_CurvePoint]
    ) -> dict[_PriorKey, tuple[float, int]]:
        grouped: dict[_PriorKey, list[float]] = defaultdict(list)
        for point in points:
            if point.observation.milk_kg is None:
                continue
            grouped[
                _PriorKey(parity=point.parity, record_number=point.record_number)
            ].append(float(point.observation.milk_kg))
        return {
            key: (sum(values) / len(values), len(values))
            for key, values in grouped.items()
        }

    def _build_prior_cells(self) -> dict[_PriorKey, _PriorCell]:
        cells: dict[_PriorKey, _PriorCell] = {}
        for key, (raw_mean, count) in self._parity_record_means.items():
            global_record = self._global_record_means.get(key.record_number)
            if global_record is None:
                continue
            global_mean = global_record[0]
            weight = (
                count / (count + self._shrinkage_lambda)
                if self._shrinkage_lambda > 0
                else 1.0
            )
            expected = weight * raw_mean + (1.0 - weight) * global_mean
            cells[key] = _PriorCell(
                expected_milk_kg=expected,
                count=count,
                raw_mean=raw_mean,
                global_record_mean=global_mean,
                shrinkage_weight=weight,
            )
        return cells

    def _build_parity_averages(
        self, points: Sequence[_CurvePoint]
    ) -> dict[int | None, tuple[float, int]]:
        grouped: dict[int | None, list[float]] = defaultdict(list)
        for point in points:
            if point.observation.milk_kg is not None:
                grouped[point.parity].append(float(point.observation.milk_kg))
        return {
            parity: (sum(values) / len(values), len(values))
            for parity, values in grouped.items()
        }

    def _build_mean_dim_by_record(
        self, points: Sequence[_CurvePoint]
    ) -> dict[int, int]:
        grouped: dict[int, list[int]] = defaultdict(list)
        for point in points:
            grouped[point.record_number].append(point.observation.days_in_milk)
        return {
            record_number: round(sum(values) / len(values))
            for record_number, values in grouped.items()
            if values
        }

    def _prior_value(self, parity: int | None, record_number: int) -> float | None:
        exact = self._prior_cells.get(
            _PriorKey(parity=parity, record_number=record_number)
        )
        if exact is not None:
            return exact.expected_milk_kg

        global_record = self._global_record_means.get(record_number)
        if global_record is not None:
            return global_record[0]

        return None

    def _fallback_average(self, observation: CowObservation) -> float | None:
        parity_average = self._parity_averages.get(self._parity_for(observation))
        if parity_average:
            return round(parity_average[0], 2)
        return round(self._herd_average, 2) if self._herd_average is not None else None

    def _mean_prefix_residual(
        self, observation: CowObservation, record_number: int
    ) -> float | None:
        point = self._points_by_id.get(observation.id)
        if point is None:
            return None
        prefix_points = [
            candidate
            for candidate in self._points_by_curve.get(point.curve_key, [])
            if candidate.record_number < record_number
        ]
        return self._mean_residual_for_points(prefix_points)

    def _mean_residual_for_points(self, points: Sequence[_CurvePoint]) -> float | None:
        residuals: list[float] = []
        for point in points:
            prior = self._prior_value(point.parity, point.record_number)
            if prior is None or point.observation.milk_kg is None:
                continue
            residuals.append(float(point.observation.milk_kg) - prior)
        return self._average(residuals)

    def _confidence_note(
        self,
        *,
        observation: CowObservation,
        parity: int | None,
        record_number: int,
        used_prefix_residual: bool,
    ) -> tuple[str, str]:
        cell = self._prior_cells.get(
            _PriorKey(parity=parity, record_number=record_number)
        )
        cell_count = cell.count if cell else 0
        cow_records = self._cow_observation_counts.get(observation.cow_id, 0)

        if used_prefix_residual and cow_records >= 3:
            return (
                "high" if cell_count >= self._shrinkage_lambda else "medium",
                "Confidence: high. Expected milk uses the empirical-Bayes parity-record prior plus this cow's observed prefix residual pattern."
                if cell_count >= self._shrinkage_lambda
                else "Confidence: medium. Expected milk uses this cow's prefix residual pattern, but the parity-record prior is still sparse.",
            )
        if cell_count > 0:
            return (
                "medium",
                "Confidence: medium. Expected milk uses the empirical-Bayes parity-record prior from monthly herd records.",
            )
        return (
            "low",
            "Confidence: low. Expected milk uses the global monthly-record prior because this parity-record cell was unobserved.",
        )
