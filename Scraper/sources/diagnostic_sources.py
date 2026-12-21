"""Diagnostic center & laboratory reference catalog sources."""

from .base import SourceSpec, load_all_sources


def get_diagnostic_sources() -> list[SourceSpec]:
    return load_all_sources(category="diagnostics")
