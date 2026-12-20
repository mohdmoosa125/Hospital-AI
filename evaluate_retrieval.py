"""Print observed held-out retrieval evaluation vs exact keyword baseline."""

from __future__ import annotations

import json
from app.db import CatalogRepository, seed_database
from app.retrieval import GuideRetriever


def main() -> None:
    seed_database()
    repo = CatalogRepository()
    retriever = GuideRetriever()
    result = retriever.run_evaluation(
        repo.get_facilities(),
        repo.get_prices(),
        repo.get_schemes(),
        repo.get_cards(),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
