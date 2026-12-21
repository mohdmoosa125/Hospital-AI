"""Government healthcare sources (MoHFW, NHA, NHM MP, NIC hospital directories, CGHS)."""

from .base import SourceSpec, load_all_sources


def get_government_sources() -> list[SourceSpec]:
    return load_all_sources(category="government")
