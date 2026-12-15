"""Loading and access helpers for emission factors."""

import json
from pathlib import Path
from typing import Any

from .exceptions import FactorNotFoundError


class EmissionFactors:
    """Load emission factors from the configuration JSON file."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        """Initialize the loader and load factor data."""
        if config_path is None:
            config_path = Path(__file__).resolve().parents[2] / "config" / "emission_factors.json"
        self.config_path = Path(config_path)
        with self.config_path.open("r", encoding="utf-8") as factor_file:
            self._data: dict[str, Any] = json.load(factor_file)

    @property
    def version(self) -> str:
        """Return the loaded factor configuration version."""
        version = self._data.get("version")
        if not isinstance(version, str):
            return "unknown"
        return version

    def get_factor_metadata(self, category: str, item: str) -> dict[str, Any]:
        """Return full factor metadata while preserving get_factor behavior."""
        factor = self.get_factor(category, item)
        if not isinstance(factor, dict):
            return {"value": factor}
        return factor

    def is_verified(self, category: str, item: str) -> bool:
        """Return whether a factor entry is marked as verified."""
        metadata = self.get_factor_metadata(category, item)
        return metadata.get("verified") is True

    def get_diet_type(self, category: str, item: str) -> str | None:
        """Return optional diet metadata without requiring it in older configs."""
        return self.get_factor_metadata(category, item).get("diet_type")

    def get_category_items(self, category: str) -> list[str]:
        """Return ordered item names available for a category."""
        category_data = self._data.get(category)
        if not isinstance(category_data, dict):
            return []
        return list(category_data.keys())

    def get_factor(self, category: str, item: str) -> dict[str, Any]:
        """Return a factor entry or raise FactorNotFoundError when absent."""
        category_data = self._data.get(category)
        if not isinstance(category_data, dict):
            raise FactorNotFoundError(f"Emission factor not found: {category}/{item}")
        if item in category_data:
            return category_data[item]
        if category == "electricity":
            matching_item = next(
                (key for key in category_data if key.casefold() == item.casefold()),
                None,
            )
            if matching_item is not None:
                return category_data[matching_item]
        raise FactorNotFoundError(f"Emission factor not found: {category}/{item}")
