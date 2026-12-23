import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

from .. import Decision
from .prompts import get_system_prompt
from .reward import compute_travel_reward
from .state import TravelState
from .tools import TravelTools


def extract_plan(content: str) -> str:
    text = content.split("</think>")[-1].strip()
    plans = re.findall(r"<plan>(.*?)</plan>", text, re.DOTALL | re.IGNORECASE)
    if plans:
        return "\n\n".join(plan.strip() for plan in plans if plan.strip())
    if re.search(r"Day\s*1\s*[:：]|第\s*1\s*天", text, re.IGNORECASE) and len(text) > 100:
        return text
    return ""


class TravelTask:
    def __init__(
        self,
        case_dir: Path,
        query: str,
        meta_info: dict,
        language: str,
        client,
        judge=None,
        max_steps: int = 80,
    ):
        if max_steps < 1 or meta_info["days"] < 1:
            raise ValueError("max_steps and days must be positive")
        self.case_dir = Path(case_dir)
        self.query = query
        self.meta_info = meta_info
        self.language = language
        self.client = client
        self.judge = client if judge is None else judge
        self.max_steps = max_steps
        self.tools = TravelTools(self.case_dir, language)
        self.initial_state = TravelState(total_days=meta_info["days"])
        self.objectives = tuple(meta_info.get("hard_constraints", {}))
        self.departure = date.fromisoformat(meta_info["depart_date"])
        self.candidates = self._prefetch_candidates()

    def _prefetch_candidates(self) -> dict:
        origin = self.meta_info["org"]
        destination = self.meta_info["dest"][0]
        depart = self.meta_info["depart_date"]
        end = self.meta_info["return_date"]
        modes = ("train", "flight")
        required = [m for m in modes if any(key.startswith(m + "_") for key in self.objectives)]

        def transport(start, finish, day):
            params = {"origin": start, "destination": finish, "depDate": day}
            return [
                (mode, {"mode": mode, **route})
                for mode in required or modes
                for route in self.tools.query(f"query_{mode}_info", params)
            ]

        stays = self.tools.query(
            "query_hotel_info",
            {"destination": destination, "checkinDate": depart, "checkoutDate": end},
        )
        attractions = self.tools.query("recommend_attractions", {"city": destination})
        return {
            "choose_outbound_transport": transport(origin, destination, depart),
            "choose_hotel": [("hotel", hotel) for hotel in stays],
            "plan_day": [("attraction", place) for place in attractions],
            "choose_return_transport": transport(destination, origin, end),
        }

    def expand(self, state: TravelState) -> Iterator[Decision]:
        visited = {place["attraction_name"] for place in state.day_plans.values()}
        while not state.is_complete():
            candidates = [
                (family, choice)
                for family, choice in self.candidates[state.current_stage]
                if family != "attraction" or choice["attraction_name"] not in visited
            ]
            if candidates:
                break
            state = state.advance(None)
        else:
            return
        stage = state.current_stage
        day = self.departure.isoformat()
        if stage == "choose_return_transport":
            day = self.meta_info["return_date"]
        elif stage == "plan_day":
            day = (self.departure + timedelta(days=state.current_day - 1)).isoformat()
        for family, choice in candidates:
            objectives = tuple(
                key for key in self.objectives if key.startswith((family + "_", "budget_"))
            )
            identity = json.dumps([stage, day, choice], sort_keys=True, ensure_ascii=False)
            next_state = state.advance(choice)
            yield Decision(identity, next_state, objectives, next_state.is_complete())

    def rollout(self, state: TravelState) -> tuple[str, float]:
        if self.language == "zh":
            instruction = "保留下列已从工具中选定的行程安排。使用工具补全其他交通、住宿、景点、餐饮、时间和费用，在 <plan></plan> 中输出完整行程。"
        else:
            instruction = (
                "Keep these choices from the travel database. Use tools to complete the "
                "itinerary including transportation, accommodation, attractions, meals, "
                "times and costs. Return the full itinerary inside <plan></plan>."
            )
        messages = [
            {"role": "system", "content": get_system_prompt(self.language)},
            {"role": "user", "content": f"{self.query}\n\n{instruction}\n{state.summary()}"},
        ]
        for step in range(self.max_steps):
            if step == self.max_steps - 5 and step > 10:
                finish = "请立即输出完整行程。" if self.language == "zh" else "Return the final plan now."
                messages.append({"role": "user", "content": finish})
            message = self.client.complete(messages, tools=self.tools.schemas)
            messages.append(message)
            calls = message.get("tool_calls") or []
            if not calls:
                plan = extract_plan(message.get("content") or "")
                if plan:
                    reward = compute_travel_reward(
                        plan, self.meta_info, self.case_dir, self.language, self.judge
                    )
                    return plan, reward
                reminder = "请在 <plan></plan> 标签内输出行程。" if self.language == "zh" else (
                    "Return your complete itinerary inside <plan></plan>."
                )
                messages.append({"role": "user", "content": reminder})
            for call in calls:
                function = call["function"]
                output = self.tools.call(function["name"], function["arguments"])
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": output})
        return "", 0.0
