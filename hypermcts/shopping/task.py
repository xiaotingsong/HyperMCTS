from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from .. import Decision
from .cart import empty_cart
from .prompts import SYSTEM_PROMPTS
from .reward import evaluate_cart, objectives, parse_requirements
from .tools import CART_ACTIONS, SCHEMA, ShoppingTools


@dataclass
class ShoppingState:
    messages: list[dict]
    cart: dict = field(default_factory=empty_cart)
    pending: list[dict] = field(default_factory=list)
    path: tuple[str, ...] = ()
    steps: int = 0


def _recent_products(messages: list[dict]) -> Iterator[str]:
    seen = set()
    for msg in reversed(messages):
        if msg["role"] != "tool":
            continue
        data = json.loads(msg["content"])
        product_ids = [p["product_id"] for p in data.get("products", [])]
        for key in ("product_ids", "filtered_products_ids", "sorted_product_ids"):
            product_ids.extend(data.get(key, []))
        for pid in product_ids:
            if pid not in seen:
                seen.add(pid)
                yield pid
                if len(seen) >= 20:
                    return


def _record(state: ShoppingState, call: dict, result: dict) -> None:
    state.messages.append({"role": "assistant", "content": "", "tool_calls": [call]})
    state.messages.append({
        "role": "tool",
        "tool_call_id": call["id"],
        "content": json.dumps(result, ensure_ascii=False),
    })


class ShoppingTask:
    def __init__(
        self,
        case_dir: Path,
        query: str,
        level: int,
        client,
        judge=None,
        max_steps: int = 60,
    ):
        if level not in SYSTEM_PROMPTS or max_steps < 1:
            raise ValueError("Use level 1, 2 or 3 and a positive step limit")
        self.query = query
        self.client = client
        self.judge = judge if judge is not None else client
        self.max_steps = max_steps
        self.tools = ShoppingTools(Path(case_dir))
        self.requirements = parse_requirements(query)
        self.initial_state = ShoppingState([
            {"role": "system", "content": SYSTEM_PROMPTS[level]},
            {"role": "user", "content": query},
        ])
        self._finished: set[tuple[str, ...]] = set()

    def _next_call(self, state: ShoppingState) -> dict | None:
        if not state.pending and state.steps < self.max_steps:
            message = self.client.complete(state.messages, tools=SCHEMA)
            state.steps += 1
            state.pending = list(message.get("tool_calls") or [])
        if not state.pending:
            return None
        call = state.pending.pop(0)
        function = call["function"]
        arguments = function.get("arguments", "{}")
        return {
            "id": call.get("id") or f"call_{len(state.messages)}",
            "type": "function",
            "function": {
                "name": function["name"],
                "arguments": arguments if isinstance(arguments, str) else json.dumps(arguments),
            },
        }

    def _decision(self, state: ShoppingState, call: dict, args: dict, cart: dict) -> Decision:
        name = call["function"]["name"]
        key = "product_id" if "product" in name else "coupon_name"
        value = args[key]
        quantity = args.get("quantity", 1)
        action_id = f"{name}:{value}:{quantity}"
        labels = ()
        if name == "add_product_to_cart":
            labels = objectives(self.tools.products[value], self.requirements)
        child = ShoppingState(
            messages=list(state.messages),
            cart=cart,
            pending=list(state.pending),
            path=(*state.path, action_id),
            steps=state.steps,
        )
        _record(child, call, cart)
        terminal = child.steps >= self.max_steps and not child.pending
        return Decision(action_id, child, labels, terminal)

    def _decisions(self, state: ShoppingState, branch: bool) -> Iterator[Decision]:
        while (call := self._next_call(state)) is not None:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"]["arguments"])
                result = self.tools.call(name, args, state.cart)
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                _record(state, call, {"error": str(exc)})
                continue
            if name not in CART_ACTIONS:
                _record(state, call, result)
                continue
            yield self._decision(state, call, args, result)
            if branch and name == "add_product_to_cart":
                existing = {item["product_id"] for item in state.cart["items"]}
                for pid in _recent_products(state.messages):
                    if pid == args["product_id"] or pid in existing:
                        continue
                    alternative = dict(args, product_id=pid)
                    try:
                        cart = self.tools.call(name, alternative, state.cart)
                    except (KeyError, ValueError):
                        continue
                    changed = deepcopy(call)
                    changed["function"]["arguments"] = json.dumps(alternative)
                    yield self._decision(state, changed, alternative, cart)
            return
        if branch:
            self._finished.add(state.path)

    def expand(self, state: ShoppingState) -> Iterator[Decision]:
        if state.path not in self._finished:
            yield from self._decisions(deepcopy(state), branch=True)

    def rollout(self, state: ShoppingState) -> tuple[dict, float]:
        state = deepcopy(state)
        while state.path not in self._finished:
            choice = next(self._decisions(state, branch=False), None)
            if choice is None:
                break
            state = choice.next_state
        reward = evaluate_cart(self.query, state.cart, self.tools.products, self.judge)
        return state.cart, reward
