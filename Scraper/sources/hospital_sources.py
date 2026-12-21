"""Hospital profile, service, department, and tariff sources (MP priority)."""

from .base import SourceSpec, load_all_sources


def get_hospital_sources() -> list[SourceSpec]:
    return load_all_sources(category="hospitals")
