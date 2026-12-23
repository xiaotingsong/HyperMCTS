from typing import Any, Dict, Optional, Tuple

from .constraints_commonsense import eval_commonsense, EVALUATION_DIMENSIONS
from .constraints_hard import eval_hard


def calculate_weighted_score(commonsense_results: Dict[str, Tuple[bool, Optional[str]]]) -> Dict[str, Any]:
    dimension_scores = {}
    dimension_details = {}
    total_weighted_score = 0.0

    for dim_name, dim_config in EVALUATION_DIMENSIONS.items():
        weight = dim_config["weight"]
        checks = dim_config["checks"]

        passed_count = 0
        total_count = 0
        check_details = []

        for check_name in checks:
            if check_name in commonsense_results:
                passed, msg = commonsense_results[check_name]
                if passed is not None:
                    total_count += 1
                    if passed:
                        passed_count += 1
                    check_details.append({
                        "name": check_name,
                        "passed": passed,
                        "message": msg
                    })

        dim_score = 1.0 if (total_count > 0 and passed_count == total_count) else 0.0
        dimension_scores[dim_name] = dim_score

        dimension_details[dim_name] = {
            "passed": passed_count,
            "total": total_count,
            "weight": weight,
            "score": dim_score,
            "weighted_score": dim_score * weight,
            "checks": check_details
        }

        total_weighted_score += dim_score * weight
    return {
        "total_weighted_score": total_weighted_score,
        "dimension_scores": dimension_scores,
        "dimension_details": dimension_details
    }


def calculate_hard_score(hard_results: Dict[str, Tuple[bool, Optional[str]]]) -> Dict[str, Any]:
    passed_count = 0
    total = 0
    constraints = {}

    for constraint_name, (ok, msg) in hard_results.items():
        if ok is None:
            continue
        total += 1
        constraints[constraint_name] = {
            "passed": ok,
            "message": msg
        }
        if ok:
            passed_count += 1

    score = 1.0 if (total > 0 and passed_count == total) else 0.0
    return {
        "score": score,
        "constraints": constraints
    }


def score_plan(plan, meta_info, case_dir):
    checks = eval_commonsense(plan, meta_info, database_dir=case_dir)
    commonsense = calculate_weighted_score(checks)["total_weighted_score"]
    personalized = calculate_hard_score(eval_hard(plan, meta_info))["score"]
    return {
        "commonsense": commonsense,
        "personalized": personalized,
        "composite": (commonsense + personalized) / 2,
        "case": float(commonsense == personalized == 1.0),
    }
