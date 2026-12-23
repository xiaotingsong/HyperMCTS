from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    sample_id: str
    directory: Path
    query: str
    meta_info: dict


def load_cases(
    root: Path,
    domain: str,
    split: str | int,
    sample_ids: list[str] | None = None,
    limit: int | None = None,
) -> list[Case]:
    candidates = (root / f"{domain}planning", root / domain, root)
    if domain == "shopping":
        filename = f"level_{split}_query_meta.json"
        database, prefix = f"database_level{split}", "case_"
    elif domain == "travel":
        filename = f"travelplanning_query_{split}.json"
        database, prefix = f"database/database_{split}", "id_"
    else:
        raise ValueError("Unknown domain")
    base = next((p for p in candidates if (p / "data" / filename).is_file()), None)
    if base is None:
        raise FileNotFoundError(f"Missing {domain} data/{filename}. Check --data-root.")
    rows = json.loads((base / "data" / filename).read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty array of query records")
    index = {}
    for row in rows:
        key = str(row["id"])
        if not key.isdecimal() or key in index:
            raise ValueError("Expected unique numeric case IDs")
        index[key] = row
    keys = list(dict.fromkeys(sample_ids)) if sample_ids else list(index)
    missing = set(keys) - index.keys()
    if missing:
        raise ValueError("Unknown case IDs: " + ", ".join(sorted(missing)))
    cases = []
    for key in keys[:limit]:
        row = index[key]
        query = row.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"Missing query for case {key}")
        if domain == "travel" and not isinstance(row.get("meta_info"), dict):
            raise ValueError(f"Missing travel metadata for case {key}")
        directory = base / database / f"{prefix}{key}"
        if not directory.is_dir():
            raise FileNotFoundError(f"Missing database for {domain} case {key}")
        cases.append(Case(key, directory, query, row.get("meta_info", {})))
    return cases


def check_case(case: Case, domain: str, evaluate: bool) -> None:
    if domain == "shopping":
        paths = ["products.jsonl", "user_info.json"]
        if evaluate:
            paths.append("validation_cases.json")
    else:
        paths = [
            "hotels/hotels.csv", "attractions/attractions.csv", "restaurants/restaurants.csv",
            "locations/locations_coords.csv", "transportation/distance_matrix.csv",
        ]
        if not any((case.directory / name / f"{name}.csv").is_file() for name in ("trains", "flights")):
            raise FileNotFoundError(f"No transport table for case {case.sample_id}")
    for path in paths:
        if not (case.directory / path).is_file():
            raise FileNotFoundError(f"Missing {path} for {domain} case {case.sample_id}")
