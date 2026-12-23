from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Decision:
    action_id: str
    next_state: Any
    objectives: tuple[str, ...] = ()
    terminal: bool = False


@dataclass(eq=False)
class MCTSNode:
    state: Any
    action_id: str = ""
    objectives: tuple[str, ...] = ()
    terminal: bool = False
    parent: MCTSNode | None = None
    children: list[MCTSNode] = field(default_factory=list)
    visits: int = 0
    total_reward: float = 0.0

    @property
    def value(self) -> float:
        if self.visits == 0:
            return 0.0
        return self.total_reward / self.visits

    def backpropagate(self, reward: float) -> None:
        node = self
        while node is not None:
            node.visits += 1
            node.total_reward += reward
            node = node.parent
