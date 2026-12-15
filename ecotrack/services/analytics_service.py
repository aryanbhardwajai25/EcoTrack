"""In-memory analytics for repository activity records."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Iterable

from ..utils.exceptions import InvalidInputError


class AnalyticsService:
    """Aggregate activity records without Flask or SQLite dependencies."""

    _VALID_PERIODS = {"daily", "weekly", "monthly", "this_month", "all"}

    def filter_by_period(
        self,
        records: list[dict],
        period: str = "weekly",
        reference_date: date | None = None,
    ) -> list[dict]:
        """Filter records to a recognized date window inclusive."""
        normalized = period.lower().strip()
        if normalized not in self._VALID_PERIODS:
            raise InvalidInputError("Period must be daily, weekly, monthly, or all")
        reference = reference_date or date.today()

        if normalized == "all":
            return list(records)

        if normalized == "daily":
            start_date = reference
        elif normalized == "weekly":
            start_date = reference - timedelta(days=6)
        elif normalized == "monthly":
            start_date = reference - timedelta(days=29)
        else:
            start_date = reference.replace(day=1)

        filtered: list[dict] = []
        for record in records:
            activity_date = record["activity"].activity_date
            if isinstance(activity_date, date) and start_date <= activity_date <= reference:
                filtered.append(record)
        return filtered

    def category_breakdown(self, records: list[dict]) -> dict[str, float]:
        """Return emissions by category sorted from highest to lowest."""
        totals: dict[str, float] = defaultdict(float)
        for record in records:
            category = record["activity"].category
            totals[category] += float(record["co2e_kg"])
        return {
            category: round(total, 4)
            for category, total in sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        }

    def daily_trend(
        self,
        records: list[dict],
        period: str = "weekly",
        reference_date: date | None = None,
    ) -> list[dict]:
        """Build chronological daily totals and zero-fill bounded windows."""
        normalized = period.lower().strip()
        if normalized not in self._VALID_PERIODS:
            raise InvalidInputError("Period must be daily, weekly, monthly, or all")
        reference = reference_date or date.today()

        totals: dict[date, float] = defaultdict(float)
        for record in records:
            activity_date = record["activity"].activity_date
            totals[activity_date] += float(record["co2e_kg"])

        if normalized == "all":
            dates = sorted(totals)
        else:
            if normalized == "daily":
                start_date = reference
            elif normalized == "weekly":
                start_date = reference - timedelta(days=6)
            elif normalized == "monthly":
                start_date = reference - timedelta(days=29)
            else:
                start_date = reference.replace(day=1)
            dates = [start_date + timedelta(days=offset) for offset in range((reference - start_date).days + 1)]

        return [
            {"date": current_date.isoformat(), "co2e_kg": round(totals[current_date], 4)}
            for current_date in dates
        ]

    @staticmethod
    def _activity_type(activity) -> str:
        """Resolve an activity-specific item label for contributor grouping."""
        if activity.category == "transport":
            return activity.mode
        if activity.category == "electricity":
            return "per_kwh"
        if activity.category == "food":
            return activity.food_item
        if activity.category == "waste":
            return activity.waste_type
        return "unknown"

    def top_contributors(self, records: list[dict], limit: int = 5) -> list[dict]:
        """Rank category/item combinations by estimated emissions."""
        if limit < 0:
            raise InvalidInputError("Contributor limit must be non-negative")

        totals: dict[tuple[str, str], float] = defaultdict(float)
        counts: dict[tuple[str, str], int] = defaultdict(int)
        overall_total = 0.0

        for record in records:
            activity = record["activity"]
            emission = float(record["co2e_kg"])
            key = (activity.category, self._activity_type(activity))
            totals[key] += emission
            counts[key] += 1
            overall_total += emission

        ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0][0], item[0][1]))
        return [
            {
                "category": key[0],
                "activity_type": key[1],
                "total_co2e_kg": round(total, 4),
                "count": counts[key],
                "share_percent": round((total / overall_total * 100.0) if overall_total != 0 else 0.0, 4),
            }
            for key, total in ranked[:limit]
        ]

    def build_dashboard_summary(
        self,
        records: list[dict],
        period: str = "weekly",
        reference_date: date | None = None,
    ) -> dict:
        """Build dashboard totals and analytics for one period window."""
        filtered = self.filter_by_period(records, period, reference_date)
        normalized = period.lower().strip()
        trend = self.daily_trend(filtered, normalized, reference_date)
        total = round(sum(float(record["co2e_kg"]) for record in filtered), 4)

        if normalized == "daily":
            denominator = 1
        elif normalized == "weekly":
            denominator = 7
        elif normalized == "monthly":
            denominator = 30
        elif normalized == "this_month":
            denominator = reference_date.day if reference_date else date.today().day
        else:
            denominator = len(trend) if trend else 0

        daily_average = round(total / denominator, 4) if denominator else 0.0
        breakdown = self.category_breakdown(filtered)
        top_category = next(iter(breakdown), "No data") if breakdown else "No data"

        return {
            "period": normalized,
            "total_co2e_kg": total,
            "activity_count": len(filtered),
            "daily_average_kg": daily_average,
            "top_category": top_category,
            "category_breakdown": breakdown,
            "daily_trend": trend,
            "top_contributors": self.top_contributors(filtered),
        }
