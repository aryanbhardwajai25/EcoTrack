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

    def get_factor(self, category: str, item: str) -> dict[str, Any]:
        """Return a factor entry or raise FactorNotFoundError when absent."""
        category_data = self._data.get(category)
        if not isinstance(category_data, dict) or item not in category_data:
            raise FactorNotFoundError(f"Emission factor not found: {category}/{item}")
        return category_data[item]
