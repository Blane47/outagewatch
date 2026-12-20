"""Runtime settings, read once from environment variables.

Areas are configuration, not code: a new neighbourhood is added by changing the AREAS
variable (a ConfigMap in Kubernetes), never by editing Python.
"""

import os
from dataclasses import dataclass

DEFAULT_AREAS = (
    "Molyko,Great Soppo,Bonduma,Buea Town,Mile 17,Bokwango,Muea,Bomaka,Check Point,Clerks Quarters"
)
UTILITIES = ("power", "water")


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    areas: tuple[str, ...]
    reports_per_hour: int
    confirm_threshold: int
    restore_threshold: int
    admin_token: str | None
    device_salt: str
    queue_key: str = "outagewatch:reports"


def load() -> Settings:
    areas = os.environ.get("AREAS", DEFAULT_AREAS)
    return Settings(
        database_url=os.environ.get(
            "DATABASE_URL", "postgresql://outagewatch:outagewatch@localhost:55432/outagewatch"
        ),
        redis_url=os.environ.get("REDIS_URL", "redis://localhost:56379/0"),
        areas=tuple(a.strip() for a in areas.split(",") if a.strip()),
        reports_per_hour=int(os.environ.get("REPORTS_PER_HOUR", "5")),
        confirm_threshold=int(os.environ.get("CONFIRM_THRESHOLD", "3")),
        restore_threshold=int(os.environ.get("RESTORE_THRESHOLD", "3")),
        admin_token=os.environ.get("ADMIN_TOKEN") or None,
        device_salt=os.environ.get("DEVICE_SALT", "outagewatch-dev-salt"),
    )
