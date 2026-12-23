from __future__ import annotations

from dataclasses import dataclass


@dataclass
class HyperEdge:
    node_ids: set[str]
    objective: str | None = None
    total_reward: float = 0.0
    visits: int = 0

    @property
    def Q(self) -> float:
        return self.total_reward / self.visits if self.visits > 0 else 0.0


class TrajectoryHypergraph:
    def __init__(self, merge_threshold: float = 0.8):
        if not 0 < merge_threshold <= 1:
            raise ValueError("merge_threshold must be in (0, 1]")
        self.edges: list[HyperEdge] = []
        self.action_to_edges: dict[str, list[HyperEdge]] = {}
        self._edge_signature_index: dict[tuple[frozenset[str], str | None], HyperEdge] = {}
        self._merge_threshold = merge_threshold

    def _try_merge(self, node_ids: set[str]) -> HyperEdge | None:
        for existing in self.edges:
            if existing.objective is not None:
                continue
            intersection = len(existing.node_ids & node_ids)
            union = len(existing.node_ids | node_ids)
            if union == 0:
                continue
            similarity = intersection / union
            if similarity >= self._merge_threshold:
                return existing
        return None

    def _update_edge(
        self, node_ids: set[str], reward: float, objective: str | None = None
    ) -> None:
        signature = frozenset(node_ids), objective
        edge = self._edge_signature_index.get(signature)
        if edge is None:
            if objective is None and self._merge_threshold < 1:
                edge = self._try_merge(node_ids)
            if edge is None:
                edge = HyperEdge(set(), objective)
                self.edges.append(edge)
            for action_id in node_ids - edge.node_ids:
                self.action_to_edges.setdefault(action_id, []).append(edge)
            edge.node_ids.update(node_ids)
            self._edge_signature_index[signature] = edge
            self._edge_signature_index[frozenset(edge.node_ids), objective] = edge

        edge.total_reward += reward
        edge.visits += 1

    def update(self, actions: dict[str, set[str]], reward: float) -> None:
        for action_id, objectives in actions.items():
            for objective in objectives:
                self._update_edge({action_id}, reward, objective)
        if len(actions) >= 2:
            self._update_edge(set(actions), reward)

    def get_q_hyper(self, action_id: str) -> float:
        satisfaction_qs = []
        compatibility_qs = []
        for edge in self.action_to_edges.get(action_id, ()):
            if edge.objective is not None:
                satisfaction_qs.append(edge.Q)
            else:
                compatibility_qs.append(edge.Q)

        satisfaction_score = max(satisfaction_qs) if satisfaction_qs else 0.0
        compatibility_score = (
            sum(compatibility_qs) / len(compatibility_qs) if compatibility_qs else 0.0
        )

        if satisfaction_qs and compatibility_qs:
            return 0.7 * satisfaction_score + 0.3 * compatibility_score
        return satisfaction_score or compatibility_score
