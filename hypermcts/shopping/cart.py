import re
from copy import deepcopy


VALID_COUPONS = [
    "Cross-store: ¥30 off every ¥300",
    "Cross-store: ¥60 off every ¥500",
    "Cross-store: ¥120 off every ¥900",
    "Cross-store: ¥200 off every ¥1,200",
    "Cross-store: ¥300 off every ¥1,500",
    "Same-brand: ¥25 off every ¥200",
    "Same-brand: ¥60 off every ¥400",
    "Same-brand: ¥180 off every ¥1,000",
    "Same-brand: ¥300 off every ¥1,200",
    "VIP: ¥200 off every ¥1,000",
]


def empty_cart() -> dict:
    return {
        "items": [],
        "used_coupons": [],
        "summary": {"total_items_count": 0, "total_price": 0.0},
    }


def _coupon_values(name: str) -> tuple[float, float]:
    match = re.search(r"¥([\d,]+)\s+off\s+every\s+¥([\d,]+)", name)
    if name not in VALID_COUPONS or not match:
        raise ValueError("Invalid coupon name")
    return tuple(float(value.replace(",", "")) for value in match.groups())


def _update_summary(cart: dict) -> None:
    items = cart["items"]
    subtotal = round(sum(item["price"] * item["quantity"] for item in items), 2)
    total_discount = 0.0
    threshold = 0.0
    for coupon in cart["used_coupons"]:
        discount, minimum = _coupon_values(coupon["coupon_name"])
        total_discount += discount * coupon["quantity"]
        threshold += minimum * coupon["quantity"]
    if subtotal < threshold:
        raise ValueError(f"Cart total is below the required coupon threshold of {threshold}")
    cart["summary"] = {
        "total_items_count": sum(item["quantity"] for item in items),
        "total_price": round(max(0.0, subtotal - total_discount), 2),
    }


def update_cart(cart: dict, name: str, args: dict, products: dict, user: dict) -> dict:
    updated = deepcopy(cart)
    quantity = args.get("quantity", 1)
    if type(quantity) is not int or quantity < 1:
        raise ValueError("Quantity must be a positive integer")
    coupon = "coupon" in name
    key = "coupon_name" if coupon else "product_id"
    records = updated["used_coupons" if coupon else "items"]
    value = args[key]
    item = next((row for row in records if row[key] == value), None)
    if name.startswith("delete_"):
        if item is None:
            raise ValueError(f"{value} is not in the cart")
        item["quantity"] -= quantity
        if item["quantity"] <= 0:
            records.remove(item)
    else:
        total = quantity + (item["quantity"] if item else 0)
        if coupon:
            if total > user.get("coupons", {}).get(value, 0):
                raise ValueError("Insufficient coupon quantity")
            if value.startswith("VIP:") and not user.get("is_vip"):
                raise ValueError("This coupon requires VIP status")
            details = {}
        else:
            product = products[value]
            if total > int(product.get("stock_quantity", 0)):
                raise ValueError(f"Insufficient stock for {value}")
            details = {"name": product["name"], "price": float(product["price"])}
        if item is None:
            records.append({key: value, "quantity": quantity, **details})
        else:
            item["quantity"] = total
    _update_summary(updated)
    return updated
