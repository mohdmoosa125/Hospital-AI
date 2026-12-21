"""Source provenance and license/permission validator."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

DEFAULT_ALLOWED_LICENSES = {
    "public_government",
    "open_access",
    "cc_by",
    "public_domain",
    "official_public_reference",
    "permission_confirmed",
    "permission_not_confirmed_research_only",
}


def validate_source_metadata(
    meta: dict[str, Any],
    *,
    require_url: bool = True,
    require_org: bool = True,
    allowed_licenses: set[str] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    licenses = allowed_licenses or DEFAULT_ALLOWED_LICENSES

    url = str(meta.get("source_url") or meta.get("download_url") or "").strip()
    if require_url:
        if not url:
            errors.append("missing_source_url")
        elif url.startswith(("http://", "https://")):
            parsed = urlparse(url)
            if not parsed.netloc:
                errors.append("invalid_source_url")
        elif not url.startswith("file://"):
            errors.append("invalid_source_url_scheme")

    org = str(meta.get("organization") or "").strip()
    if require_org and not org:
        errors.append("missing_organization")

    lic = str(meta.get("license_status") or "").strip()
    if not lic:
        warnings.append("missing_license_status")
    elif lic not in licenses:
        errors.append(f"disallowed_license:{lic}")

    if not meta.get("category"):
        warnings.append("missing_category")
    if not meta.get("downloaded_at"):
        warnings.append("missing_download_date")

    completeness_fields = ("source_url", "organization", "category", "license_status", "downloaded_at", "language")
    present = sum(1 for k in completeness_fields if meta.get(k))
    completeness = present / len(completeness_fields)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metadata_completeness": round(completeness, 3),
        "authority_score": float(meta.get("authority_score") or 0.70),
    }
