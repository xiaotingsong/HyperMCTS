import math
import operator
from collections import Counter

from .cart import VALID_COUPONS


SEARCH_FIELDS = (
    "brand", "color", "size", "thickness", "elasticity", "version_type",
    "collar_type", "suitable_season", "target_demographic", "name",
)
COMPARISONS = {
    ">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "==": operator.eq,
}
FILTERS = {
    "filter_by_brand": ("brand", "brand_names"),
    "filter_by_size": ("size", "sizes"),
    "filter_by_color": ("color", "colors"),
}


class ProductSearch:
    def __init__(self, products: dict):
        self.documents = {}
        counts = Counter()
        for pid, product in products.items():
            text = " ".join(str(product.get(key) or "") for key in SEARCH_FIELDS)
            tokens = text.lower().split()
            frequencies = Counter(tokens)
            counts.update(frequencies.keys())
            self.documents[pid] = len(tokens), frequencies
        n = len(self.documents)
        self.average_length = sum(len_doc for len_doc, _ in self.documents.values()) / max(n, 1)
        self.idf = {term: math.log((n - df + 0.5) / (df + 0.5)) for term, df in counts.items()}
        floor = 0.25 * sum(self.idf.values()) / max(len(self.idf), 1)
        for term, score in self.idf.items():
            if score < 0:
                self.idf[term] = floor

    def search(self, query: str, limit: int = 20) -> list[str]:
        tokens = query.lower().split()
        scores = {}
        for pid, (length, frequencies) in self.documents.items():
            norm = 1.5 * (0.25 + 0.75 * length / (self.average_length or 1))
            score = sum(
                self.idf.get(word, 0) * frequencies[word] * 2.5 / (frequencies[word] + norm)
                for word in tokens
            )
            if score > 2:
                scores[pid] = score
        return sorted(scores, key=scores.get, reverse=True)[:max(0, limit)]


def _nested_value(product: dict, field: str):
    value = product
    for key in field.split("."):
        value = value[key]
    return value.lower() if isinstance(value, str) else value


def query_catalog(products: dict, name: str, args: dict) -> dict:
    ids = args.get("product_ids")
    if name == "get_product_details":
        return {"products": [products[pid] for pid in ids if pid in products]}
    rows = [products[pid] for pid in ids] if ids else products.values()
    if name in FILTERS:
        field, argument = FILTERS[name]
        values = {v.lower() for v in args[argument]}
        rows = [row for row in rows if row.get(field, "").lower() in values]
    elif name == "filter_by_applicable_coupons":
        coupons = set(args["coupon_names"])
        if not coupons.issubset(VALID_COUPONS):
            raise ValueError("Invalid coupon names")
        rows = [
            row for row in rows
            if coupons and coupons.issubset(row.get("applicable_coupons", []))
        ]
    elif name == "filter_by_range":
        compare = COMPARISONS[args["operator"]]
        rows = [
            row for row in rows
            if compare(float(_nested_value(row, args["condition_key"])), float(args["value"]))
        ]
    elif name == "sort_products":
        ordered = sorted(
            rows,
            key=lambda row: _nested_value(row, args["sort_by"]),
            reverse=args.get("order", "desc") == "desc",
        )
        return {"sorted_product_ids": [row["product_id"] for row in ordered]}
    else:
        raise ValueError(f"Unknown catalog operation {name}")
    return {"filtered_products_ids": [row["product_id"] for row in rows]}
