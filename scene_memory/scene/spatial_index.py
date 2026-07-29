"""Spatial indexing for scene memory slots."""
import math
import heapq
import random
from typing import List, Tuple, Dict, Set, Any, Optional
from dataclasses import dataclass, field

@dataclass
class SpatialSlotMixin:
    """Mixin to add spatial indexing capabilities to slots."""
    embedding: List[float] | None = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    coordinates: Tuple[float, float] | None = None
    context_vector: List[float] | None = None
    relation_type: str | None = None
    first_seen: int | None = None
    last_updated: int | None = None

class HNSWGraph:
    """HNSW-like graph structure for approximate nearest neighbor search."""

    def __init__(self, max_level: int = 5, ef_construction: int = 200, M: int = 16):
        self.max_level = max_level
        self.ef_construction = ef_construction
        self.M = M
        self.entry_point = None
        self.nodes: Dict[str, dict] = {}
        self.level_mult = 1 / math.log(M)

    def _get_random_level(self) -> int:
        """Generate random level for a new node."""
        level = 0
        while random.random() < self.level_mult and level < self.max_level:
            level += 1
        return level

    def add_node(self, node_id: str, embedding: List[float]) -> None:
        """Add a node to the graph."""
        level = self._get_random_level()

        node = {
            "embedding": embedding,
            "level": level,
            "neighbors": [[] for _ in range(level + 1)]
        }

        self.nodes[node_id] = node

        if self.entry_point is None:
            self.entry_point = node_id
            return

        # Find entry point for the node"s level
        entry_point = self.entry_point

        # Connect to neighbors at each level
        for l in range(min(level, self.nodes[self.entry_point]["level"]), -1, -1):
            neighbors = self._search_layer(embedding, entry_point, l, self.ef_construction)
            self._select_neighbors(node_id, neighbors, l)

            # Update neighbors" connections back to this node
            for neighbor_id in node["neighbors"][l]:
                if len(self.nodes[neighbor_id]["neighbors"][l]) < self.M:
                    self.nodes[neighbor_id]["neighbors"][l].append(node_id)

    def _search_layer(self, query_embedding: List[float],
                     entry_point: str, level: int, ef: int = 1) -> List[str]:
        """Search for nearest neighbors at a specific level."""
        candidates = [(self._distance(query_embedding, self.nodes[entry_point]["embedding"]), entry_point)]
        visited: Set[str] = {entry_point}
        results = [(self._distance(query_embedding, self.nodes[entry_point]["embedding"]), entry_point)]

        while candidates:
            dist, current_id = heapq.heappop(candidates)

            if len(results) >= ef and dist > results[-1][0]:
                break

            for neighbor_id in self.nodes[current_id]["neighbors"][level]:
                if neighbor_id not in visited:
                    visited.add(neighbor_id)
                    neighbor_dist = self._distance(query_embedding, self.nodes[neighbor_id]["embedding"])
                    if len(results) < ef or neighbor_dist < results[-1][0]:
                        heapq.heappush(candidates, (neighbor_dist, neighbor_id))
                        heapq.heappush(results, (neighbor_dist, neighbor_id))
                        if len(results) > ef:
                            results.pop()

        results.sort()
        return [node_id for _, node_id in results]

    def _select_neighbors(self, node_id: str, candidates: List[str], level: int) -> None:
        """Select neighbors for a node at a specific level."""
        candidates_with_distances = []
        node_embedding = self.nodes[node_id]["embedding"]

        for candidate_id in candidates:
            if candidate_id != node_id:
                dist = self._distance(node_embedding, self.nodes[candidate_id]["embedding"])
                candidates_with_distances.append((dist, candidate_id))

        candidates_with_distances.sort()
        selected = candidates_with_distances[:self.M]

        self.nodes[node_id]["neighbors"][level] = [node_id for _, node_id in selected]

    def _distance(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate Euclidean distance between two vectors."""
        return sum((a - b) ** 2 for a, b in zip(vec1, vec2)) ** 0.5

    def search(self, query_embedding: List[float], k: int = 10, ef: int = 50) -> List[Tuple[str, float]]:
        """Search for k nearest neighbors."""
        if not self.entry_point:
            return []

        current_node = self.entry_point
        for level in range(self.nodes[self.entry_point]["level"], 0, -1):
            neighbors = self._search_layer(query_embedding, current_node, level, 1)
            if neighbors:
                current_node = neighbors[0]

        candidates = self._search_layer(query_embedding, current_node, 0, ef)

        results = []
        for node_id in candidates:
            dist = self._distance(query_embedding, self.nodes[node_id]["embedding"])
            results.append((node_id, dist))

        results.sort(key=lambda x: x[1])
        return results[:k]

def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    if not vec1 or not vec2:
        return 0.0

    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    magnitude1 = sum(a * a for a in vec1) ** 0.5
    magnitude2 = sum(b * b for b in vec2) ** 0.5

    if magnitude1 == 0 or magnitude2 == 0:
        return 0.0

    return dot_product / (magnitude1 * magnitude2)
