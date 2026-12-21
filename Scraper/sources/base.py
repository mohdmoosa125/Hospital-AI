"""Source registry and configuration loader for healthcare data acquisition."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@dataclass(frozen=True)
class SourceSpec:
    id: str
    name: str
    organization: str
    category: str
    crawl_type: str
    url: str
    seed_urls: list[str] = field(default_factory=list)
    state: str = "ALL"
    city: str = "National"
    language: str = "en"
    license_status: str = "official_public_reference"
    authority_score: float = 0.85
    enabled: bool = True

    def to_metadata(self) -> dict[str, Any]:
        return {
            "source_id": self.id,
            "source_name": self.name,
            "organization": self.organization,
            "category": self.category,
            "crawl_type": self.crawl_type,
            "source_url": self.url,
            "state": self.state,
            "city": self.city,
            "language": self.language,
            "license_status": self.license_status,
            "authority_score": self.authority_score,
        }


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_all_sources(config_path: Path | None = None, *, category: str | None = None) -> list[SourceSpec]:
    data = load_yaml(config_path or (CONFIG_DIR / "sources.yaml"))
    out: list[SourceSpec] = []
    for row in data.get("sources") or []:
        if not row.get("enabled", True):
            continue
        if category and row.get("category") != category:
            continue
        out.append(
            SourceSpec(
                id=str(row["id"]),
                name=str(row["name"]),
                organization=str(row["organization"]),
                category=str(row["category"]),
                crawl_type=str(row.get("crawl_type", "website")),
                url=str(row["url"]),
                seed_urls=list(row.get("seed_urls") or [row["url"]]),
                state=str(row.get("state", "ALL")),
                city=str(row.get("city", "National")),
                language=str(row.get("language", "en")),
                license_status=str(row.get("license_status", "official_public_reference")),
                authority_score=float(row.get("authority_score", 0.85)),
                enabled=bool(row.get("enabled", True)),
            )
        )
    return out


def load_scraper_config(config_path: Path | None = None) -> dict[str, Any]:
    return load_yaml(config_path or (CONFIG_DIR / "scraper_config.yaml"))


def load_categories(config_path: Path | None = None) -> dict[str, Any]:
    return (load_yaml(config_path or (CONFIG_DIR / "categories.yaml")).get("categories") or {})
