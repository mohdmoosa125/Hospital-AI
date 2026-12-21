"""Open-access clinical guideline and patient education sources."""

from .base import SourceSpec, load_all_sources


def get_medical_guideline_sources() -> list[SourceSpec]:
    return load_all_sources(category="medical_guidelines")
