"""User and activity-log composition models."""

from datetime import date, datetime
from typing import Any, Iterator

from ..utils.exceptions import InvalidInputError
from ..utils.validators import validate_date
from .activity import Activity


class ActivityLog:
    """Encapsulate a collection of activities.

    Composition is demonstrated by User owning an ActivityLog, while shallow
    copies protect the internal activity list from external mutation.
    """

    def __init__(self, activities: list[Activity] | None = None) -> None:
        """Initialize an empty log or validate an initial activity list."""
        self._activities: list[Activity] = []
        if activities is not None:
            for activity in activities:
                self.add(activity)

    def add(self, activity: Activity) -> None:
        """Add an Activity instance to the log."""
        if not isinstance(activity, Activity):
            raise InvalidInputError("Activity log entries must be Activity instances")
        self._activities.append(activity)

    def get_all(self) -> list[Activity]:
        """Return a shallow copy of the activity list."""
        return list(self._activities)

    def filter_by_category(self, category: str) -> list[Activity]:
        """Return activities in the requested category."""
        if not isinstance(category, str) or not category.strip():
            raise InvalidInputError("Category must be a non-empty string")
        normalized = category.strip().lower()
        return [activity for activity in self._activities if activity.category.lower() == normalized]

    def filter_by_date_range(self, start_date: date, end_date: date) -> list[Activity]:
        """Return activities whose dates fall inclusively within the range."""
        start = validate_date(start_date)
        end = validate_date(end_date)
        if start > end:
            raise InvalidInputError("Start date must not be after end date")
        return [activity for activity in self._activities if start <= activity.activity_date <= end]

    def __len__(self) -> int:
        """Return the number of logged activities."""
        return len(self._activities)

    def __iter__(self) -> Iterator[Activity]:
        """Iterate over the encapsulated activities."""
        return iter(self._activities)


class User:
    """Represent a hostel or city student and compose an ActivityLog."""

    def __init__(
        self,
        user_id: int | None = None,
        name: str = "",
        hostel_or_city: str = "",
        created_at: datetime | str | None = None,
        diet_type: str = "mixed",
        home_type: str = "hostel",
    ) -> None:
        """Initialize user state and create a private activity log."""
        self._user_id = user_id
        self.name = name
        self.hostel_or_city = hostel_or_city
        self.diet_type = diet_type
        self.home_type = home_type
        self._created_at = self._validate_created_at(created_at)
        self._activity_log = ActivityLog()

    @staticmethod
    def _validate_created_at(value: datetime | str | None) -> datetime:
        """Normalize an optional creation timestamp to a datetime."""
        if value is None:
            return datetime.now()
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value)
            except ValueError as exc:
                raise InvalidInputError("Created-at must be a valid ISO datetime") from exc
        raise InvalidInputError("Created-at must be a datetime or ISO string")

    @property
    def user_id(self) -> int | None:
        """Return the optional user identifier."""
        return self._user_id

    @user_id.setter
    def user_id(self, value: int | None) -> None:
        """Set the generated or deserialized user identifier."""
        self._user_id = value

    @property
    def name(self) -> str:
        """Return the user's stripped name."""
        return self._name

    @name.setter
    def name(self, value: object) -> None:
        """Set a non-empty stripped name."""
        if not isinstance(value, str) or not value.strip():
            raise InvalidInputError("Name must be a non-empty string")
        self._name = value.strip()

    @property
    def hostel_or_city(self) -> str:
        """Return the user's stripped hostel or city."""
        return self._hostel_or_city

    @hostel_or_city.setter
    def hostel_or_city(self, value: object) -> None:
        """Set a non-empty stripped hostel or city."""
        if not isinstance(value, str) or not value.strip():
            raise InvalidInputError("Hostel or city must be a non-empty string")
        self._hostel_or_city = value.strip()

    @property
    def created_at(self) -> datetime:
        """Return the creation timestamp."""
        return self._created_at

    @property
    def diet_type(self) -> str:
        return self._diet_type

    @diet_type.setter
    def diet_type(self, value: str) -> None:
        if value not in {"veg", "non-veg", "mixed"}:
            raise InvalidInputError("Diet type must be veg, non-veg, or mixed")
        self._diet_type = value

    @property
    def home_type(self) -> str:
        return self._home_type

    @home_type.setter
    def home_type(self, value: str) -> None:
        if value not in {"hostel", "home"}:
            raise InvalidInputError("Home type must be hostel or home")
        self._home_type = value

    @property
    def activity_log(self) -> ActivityLog:
        """Return the read-only composed activity log."""
        return self._activity_log

    def to_dict(self) -> dict[str, Any]:
        """Serialize the user and retain activity-log contents."""
        return {
            "user_id": self.user_id,
            "name": self.name,
            "hostel_or_city": self.hostel_or_city,
            "diet_type": self.diet_type,
            "home_type": self.home_type,
            "created_at": self.created_at.isoformat(),
            "activities": [activity.to_dict() for activity in self.activity_log],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "User":
        """Rebuild a user from a dictionary."""
        if not isinstance(data, dict):
            raise InvalidInputError("User data must be a dictionary")
        payload = dict(data)
        activities = payload.pop("activities", None)
        payload.pop("activity_log", None)
        user = cls(
            user_id=payload.get("user_id"),
            name=payload.get("name", ""),
            hostel_or_city=payload.get("hostel_or_city", ""),
            created_at=payload.get("created_at"),
            diet_type=payload.get("diet_type", "mixed"),
            home_type=payload.get("home_type", "hostel"),
        )
        if activities is not None:
            if not isinstance(activities, list):
                raise InvalidInputError("Activities must be a list")
            for activity_data in activities:
                if not isinstance(activity_data, dict):
                    raise InvalidInputError("Activity data must be a dictionary")
                activity_type = activity_data.get("type")
                from .electricity import ElectricityActivity
                from .food import FoodActivity
                from .transport import TransportActivity
                from .waste import WasteActivity
                activity_classes = {
                    "TransportActivity": TransportActivity,
                    "ElectricityActivity": ElectricityActivity,
                    "FoodActivity": FoodActivity,
                    "WasteActivity": WasteActivity,
                }
                activity_class = activity_classes.get(activity_type)
                if activity_class is not None:
                    user.activity_log.add(activity_class.from_dict(activity_data))
        return user
