from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .hypergraph import TrajectoryHypergraph
from .tree import Decision, MCTSNode


@dataclass
class HyperMCTS:
    n_branches: int = 3
    max_iterations: int = 5
    exploration_weight: float = 1.414
    lambda_hyper: float = 0.5
    merge_threshold: float = 0.8
    stop_reward: float | None = 0.95

    root: MCTSNode = field(init=False, repr=False, compare=False)
    hypergraph: TrajectoryHypergraph = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.max_iterations < 1 or self.n_branches < 1:
            raise ValueError("max_iterations and n_branches must be positive")
        if any(not math.isfinite(w) or w < 0 for w in (self.exploration_weight, self.lambda_hyper)):
            raise ValueError("search weights must be finite and nonnegative")
        if self.stop_reward is not None and not math.isfinite(self.stop_reward):
            raise ValueError("stop_reward must be finite or None")

    def _hyperuct(self, node: MCTSNode) -> float:
        if node.visits == 0:
            return float("inf")

        q_tree = node.value
        q_hyper = self.hypergraph.get_q_hyper(node.action_id)

        if node.parent is None or node.parent.visits == 0:
            exploration = 0.0
        else:
            exploration = self.exploration_weight * math.sqrt(
                math.log(node.parent.visits) / node.visits
            )

        return q_tree + self.lambda_hyper * q_hyper + exploration

    def _select(self, root: MCTSNode) -> MCTSNode:
        node = root
        while node.children:
            node = max(node.children, key=self._hyperuct)
        return node

    def _expand(self, node: MCTSNode, expand: Callable[[Any], Iterable[Decision]]) -> None:
        seen = set()
        for decision in expand(deepcopy(node.state)):
            if not isinstance(decision.action_id, str) or not decision.action_id:
                raise ValueError("action_id must be a nonempty string")
            if decision.action_id in seen:
                continue
            seen.add(decision.action_id)
            child = MCTSNode(
                state=deepcopy(decision.next_state),
                action_id=decision.action_id,
                objectives=tuple(decision.objectives),
                terminal=decision.terminal,
                parent=node,
            )
            node.children.append(child)
            if len(node.children) == self.n_branches:
                break
        node.terminal = not node.children

    def _update_hypergraph(self, node: MCTSNode, reward: float) -> None:
        actions: dict[str, set[str]] = {}
        while node.parent is not None:
            actions.setdefault(node.action_id, set()).update(node.objectives)
            node = node.parent
        self.hypergraph.update(actions, reward)

    def search(
        self,
        initial_state: Any,
        expand: Callable[[Any], Iterable[Decision]],
        rollout: Callable[[Any], tuple[Any, float]],
    ) -> tuple[Any, float]:
        self.root = MCTSNode(state=deepcopy(initial_state))
        self.hypergraph = TrajectoryHypergraph(self.merge_threshold)
        best_reward = -math.inf
        best_trajectory = None

        for _ in range(self.max_iterations):
            node = self._select(self.root)
            if not node.terminal:
                self._expand(node, expand)

            if node.children:
                sim_node = max(node.children, key=self._hyperuct)
            else:
                sim_node = node

            trajectory, reward = rollout(deepcopy(sim_node.state))
            if not math.isfinite(reward):
                raise ValueError("reward must be finite")
            sim_node.backpropagate(reward)
            self._update_hypergraph(sim_node, reward)

            if reward > best_reward:
                best_reward = reward
                best_trajectory = deepcopy(trajectory)
            if self.stop_reward is not None and best_reward >= self.stop_reward:
                break

        return best_trajectory, best_reward
