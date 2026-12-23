import json
from pathlib import Path

from .cart import update_cart
from .catalog import ProductSearch, query_catalog
from .shipping import calculate_transport_time


CART_ACTIONS = {
    "add_product_to_cart", "delete_product_from_cart",
    "add_coupon_to_cart", "delete_coupon_from_cart",
}
SCHEMA = json.loads(Path(__file__).with_name("shopping_tool_schema.json").read_text(encoding="utf-8"))
PARAMETERS = {entry["function"]["name"]: entry["function"]["parameters"] for entry in SCHEMA}


class ShoppingTools:
    def __init__(self, case_dir: Path):
        with (case_dir / "products.jsonl").open(encoding="utf-8") as stream:
            rows = (json.loads(line) for line in stream if line.strip())
            self.products = {row["product_id"]: row for row in rows}
        self.search = ProductSearch(self.products)
        profile = case_dir / "user_info.json"
        user = json.loads(profile.read_text(encoding="utf-8") or "{}") if profile.exists() else {}
        self.user_id = user.get("user_id")
        self.profile = {k: user[k] for k in ("coupons", "is_vip", "body_profile") if k in user}
        for field, keys in (("demographics", ("gender", "age")), ("shipping_addresses", ("province",))):
            source = user.get(field, {})
            if isinstance(source, dict):
                self.profile[field] = {key: source[key] for key in keys if key in source}

    def call(self, name: str, args: dict, cart: dict) -> dict:
        if name not in PARAMETERS:
            raise ValueError(f"Unknown shopping tool {name}")
        if not isinstance(args, dict):
            raise ValueError("Tool arguments must be a JSON object")
        for key in PARAMETERS[name]["required"]:
            if key not in args:
                raise ValueError(f"Missing parameter {key}")
        if name in CART_ACTIONS:
            return update_cart(cart, name, args, self.products, self.profile)
        if name == "get_cart_info":
            return cart
        if name == "get_user_info":
            if args.get("user_id") and args["user_id"] != self.user_id:
                raise ValueError("User not found")
            return self.profile
        if name == "calculate_transport_time":
            return calculate_transport_time(
                self.products[args["product_id"]], args["destination_address"], args.get("provider", "")
            )
        if name == "search_products":
            return {"product_ids": self.search.search(args["query"], args.get("limit", 20))}
        return query_catalog(self.products, name, args)
