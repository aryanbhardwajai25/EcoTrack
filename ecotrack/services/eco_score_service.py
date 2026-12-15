"""EcoScore calculation from recent daily emissions and category balance."""

from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path


@dataclass(frozen=True)
class EcoScore:
    score: int
    grade: str
    trend_vs_last_week: float | None
    breakdown: dict[str, float]


class EcoScoreService:
    def __init__(self, benchmark_path: str | Path | None = None):
        path = Path(benchmark_path) if benchmark_path else Path(__file__).resolve().parents[2] / "config" / "benchmarks.json"
        self.benchmarks = json.loads(path.read_text(encoding="utf-8"))

    def calculate(self, records: list[dict], reference_date: date | None = None) -> EcoScore:
        reference = reference_date or date.today()
        recent_start = reference - timedelta(days=6)
        previous_start = reference - timedelta(days=13)
        recent = [r for r in records if recent_start <= r["activity"].activity_date <= reference]
        previous = [r for r in records if previous_start <= r["activity"].activity_date < recent_start]
        daily = {recent_start + timedelta(days=i): 0.0 for i in range(7)}
        for r in recent:
            daily[r["activity"].activity_date] += float(r["co2e_kg"])
        average = sum(daily.values()) / 7
        benchmark = max(float(self.benchmarks["daily_emissions_kg"]), 0.0001)
        emission_score = max(0.0, min(100.0, 100.0 * (1.0 - average / benchmark)))
        category_totals: dict[str, float] = {}
        for r in recent:
            category = r["activity"].category
            category_totals[category] = category_totals.get(category, 0.0) + float(r["co2e_kg"])
        if not recent or average == 0 or not category_totals:
            balance = 1.0
        else:
            shares = [value / sum(category_totals.values()) for value in category_totals.values()]
            target = float(self.benchmarks["category_balance_target_share"])
            imbalance = min(1.0, sum(abs(share - target) for share in shares) / 2)
            balance = 1.0 - float(self.benchmarks["category_balance_penalty"]) * imbalance
        score = int(round(max(0, min(100, emission_score * balance))))
        grade = "A" if score >= 80 else "B" if score >= 60 else "C" if score >= 40 else "D"
        prev_daily: dict[date, float] = {}
        for r in previous:
            day = r["activity"].activity_date
            prev_daily[day] = prev_daily.get(day, 0.0) + float(r["co2e_kg"])
        trend = None if not previous else round(average - sum(prev_daily.values()) / 7, 4)
        breakdown = {key: round(value, 4) for key, value in sorted(category_totals.items())}
        return EcoScore(score, grade, trend, breakdown)
