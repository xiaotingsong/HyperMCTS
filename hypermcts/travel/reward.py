import json
import re
from pathlib import Path

from .evaluation import score_plan
from .prompts import get_format_convert_prompt


def _convert_plan_to_json(plan_text: str, language: str, judge) -> dict | None:
    messages = [
        {"role": "system", "content": get_format_convert_prompt(language)},
        {"role": "user", "content": plan_text},
    ]
    for _ in range(3):
        response = judge.complete(messages)
        content = (response.get("content") or "").split("</think>")[-1].strip()
        tagged = re.search(r"<JSON>(.*?)</JSON>", content, re.DOTALL | re.IGNORECASE)
        payload = tagged.group(1).strip() if tagged else content
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", payload, re.DOTALL | re.IGNORECASE)
        try:
            plan = json.loads(fenced.group(1) if fenced else payload)
        except json.JSONDecodeError:
            continue
        if isinstance(plan, dict):
            return plan
    return None


def evaluate_travel(
    plan_text: str, meta_info: dict, case_dir: Path, language: str, judge
) -> dict[str, float]:
    failed = dict.fromkeys(("commonsense", "personalized", "composite", "case"), 0.0)
    if not plan_text or len(plan_text.strip()) < 50 or not Path(case_dir).is_dir():
        return failed
    plan = _convert_plan_to_json(plan_text, language, judge)
    if not plan or not isinstance(plan.get("daily_plans"), list) or not plan["daily_plans"]:
        return failed
    try:
        return score_plan(plan, meta_info, case_dir)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        return failed


def compute_travel_reward(
    plan_text: str, meta_info: dict, case_dir: Path, language: str, judge
) -> float:
    return evaluate_travel(plan_text, meta_info, case_dir, language, judge)["composite"]
