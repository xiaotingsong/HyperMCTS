import json
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class TravelState:
    total_days: int
    current_stage: str = "choose_outbound_transport"
    current_day: int = 1
    outbound_transport: dict | None = None
    hotel: dict | None = None
    day_plans: dict[int, dict] = field(default_factory=dict)
    return_transport: dict | None = None

    def is_complete(self) -> bool:
        return self.current_stage == "finalized"

    def advance(self, choice: dict | None) -> "TravelState":
        if self.current_stage == "choose_outbound_transport":
            return replace(self, outbound_transport=choice, current_stage="choose_hotel")
        if self.current_stage == "choose_hotel":
            return replace(self, hotel=choice, current_stage="plan_day")
        if self.current_stage == "plan_day":
            final_day = self.current_day == self.total_days
            plans = self.day_plans.copy()
            if choice is not None:
                plans[self.current_day] = choice
            return replace(
                self,
                day_plans=plans,
                current_day=self.current_day if final_day else self.current_day + 1,
                current_stage="choose_return_transport" if final_day else "plan_day",
            )
        if self.current_stage == "choose_return_transport":
            return replace(self, return_transport=choice, current_stage="finalized")
        raise ValueError("Cannot extend a finalized trip")

    def summary(self) -> str:
        decisions = {
            "outbound_transport": self.outbound_transport,
            "hotel": self.hotel,
            "daily_attractions": self.day_plans,
            "return_transport": self.return_transport,
        }
        return json.dumps({k: v for k, v in decisions.items() if v}, ensure_ascii=False)
