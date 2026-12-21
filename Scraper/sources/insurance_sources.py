"""Public health insurance & government scheme policy sources."""

from .base import SourceSpec, load_all_sources


def get_insurance_sources() -> list[SourceSpec]:
    return load_all_sources(category="insurance")
