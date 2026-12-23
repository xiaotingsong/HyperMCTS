import json
import math
import re

from .prompts import judge_prompt


def parse_requirements(query: str) -> list[str]:
    pattern = r"(?:First|Second|Third|Fourth|Fifth|Sixth|Next|Also|Additionally|Lastly|Finally|Then)[,:]?\s+"
    segments = [p.strip() for p in re.split(pattern, query, flags=re.I) if len(p.strip()) > 15]
    indicators = (
        "looking for", "need", "want", "searching", "find", "get",
        "item", "product", "from", "brand", "size", "in size",
    )
    requirements = [seg for seg in segments if any(key in seg.lower() for key in indicators)]
    return requirements if len(segments) > 1 and requirements else [query.strip()]


def objectives(product: dict, requirements: list[str]) -> tuple[str, ...]:
    brand = str(product.get("brand", "")).lower()
    name = str(product.get("name", "")).lower()
    labels = []
    for index, requirement in enumerate(requirements):
        description = requirement.lower()
        quoted = re.findall(r"'([^']{3,40})'", description)
        if (brand and brand in description) or any(term in name for term in quoted):
            labels.append(f"req_{index}")
    return tuple(labels)


def parse_score(content: str) -> float:
    text = content.split("</think>")[-1].strip()
    start = text.find("{")
    if start >= 0:
        try:
            result, _ = json.JSONDecoder().raw_decode(text[start:])
            score = float(result["score"])
            if math.isfinite(score):
                return max(0.0, min(1.0, score))
        except (KeyError, TypeError, ValueError):
            pass
    match = re.search(r"(\d+)\s*/\s*(\d+)", text)
    if match:
        numerator, denominator = map(int, match.groups())
        return numerator / denominator if denominator else 0.0
    return 0.5


def evaluate_cart(query: str, cart: dict, products: dict, judge) -> float:
    if not cart["items"]:
        return 0.0
    fields = (
        "product_id", "name", "brand", "price", "color", "size", "rating",
        "sales_volume", "stock_quantity",
    )
    details = []
    for item in cart["items"]:
        product = products[item["product_id"]]
        details.append({key: product[key] for key in fields if key in product})
    prompt = judge_prompt(query, details, cart["used_coupons"])
    message = judge.complete([{"role": "user", "content": prompt}])
    return parse_score(message.get("content") or "")
