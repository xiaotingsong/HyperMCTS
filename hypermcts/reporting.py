from __future__ import annotations

import json
from pathlib import Path
from statistics import fmean


def evaluate_cart(cart: dict, case_dir: Path) -> dict:
    validation = json.loads((case_dir / "validation_cases.json").read_text(encoding="utf-8"))
    expected = {item["product_id"] for item in validation["ground_truth_products"]}
    selected = {item["product_id"] for item in cart["items"]}
    required = validation.get("ground_truth_coupons", {})
    used = {row["coupon_name"]: int(row["quantity"]) for row in cart.get("used_coupons", [])}
    matched = len(selected & expected) + sum(used.get(k) == v for k, v in required.items())
    total = len(expected) + len(required)
    if total == 0:
        raise ValueError("Empty shopping reference")
    return {
        "matched": matched,
        "expected": total,
        "match": matched / total,
        "case": float(matched == total),
    }


def summarize(records: list[dict]) -> dict:
    summary = {
        "cases": len(records),
        "mean_reward": fmean(r["reward"] for r in records),
        "model_calls": sum(r["model_calls"] for r in records),
    }
    metrics = [r["metrics"] for r in records if "metrics" in r]
    if metrics:
        summary["case_accuracy"] = fmean(m["case"] for m in metrics)
        if "expected" in metrics[0]:
            summary["match"] = sum(m["matched"] for m in metrics) / sum(m["expected"] for m in metrics)
        else:
            for key in ("commonsense", "personalized", "composite"):
                summary[key] = fmean(m[key] for m in metrics)
    return summary
