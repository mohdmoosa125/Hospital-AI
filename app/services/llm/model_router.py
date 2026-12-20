from .model_config import MODEL, FALLBACK


def candidates(rows):
    available = {}
    for row in rows:
        arch = row.get("architecture") or {}
        if "text" in arch.get("input_modalities", []) and "text" in arch.get("output_modalities", []):
            available[row["id"]] = row
    free = [key for key, row in available.items()
            if all(float(row["pricing"].get(k, 1)) == 0 for k in ("prompt", "completion"))]
    return list(dict.fromkeys(k for k in [MODEL, FALLBACK, *free] if k in available))[:2]
