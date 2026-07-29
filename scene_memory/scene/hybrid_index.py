"""Hybrid indexing for scene memory slots."""
from typing import List, Tuple, Dict, Set, Any, Optional, Union
from dataclasses import dataclass, field
import numpy as np

from .rtree_index import RTree
from .hnsw_index import HNSWGraph, cosine_similarity
from .quadtree_octree_index import QuadtreeOctreeIndex

@dataclass
class HybridQueryResult:
    """Result from a hybrid query."""
    slot_key: str
    score: float
    index_types: Set[str]  # Which indices contributed to this result

@dataclass
class HybridIndexConfig:
    """Configuration for hybrid indexing."""
    # Weight factors for different index types
    rtree_weight: float = 0.3
    hnsw_weight: float = 0.4
    quadtree_octree_weight: float = 0.3

    # Thresholds for index usage
    rtree_threshold: float = 0.1
    hnsw_threshold: float = 0.1
    quadtree_octree_threshold: float = 0.1

class HybridIndex:
    """Hybrid index combining R-tree, HNSW, and Quadtree/Octree indexing."""

    def __init__(self, config: HybridIndexConfig | None = None):
        """Initialize the hybrid index."""
        self.config = config or HybridIndexConfig()
        self.rtree_index = RTree()
        self.hnsw_index = HNSWGraph()
        self.quadtree_octree_index = QuadtreeOctreeIndex()
        self.slot_metadata: Dict[str, Dict[str, Any]] = {}

    def add_slot(self, slot_key: str,
                 bounding_box: Tuple[float, float, float, float] | None = None,
                 embedding: List[float] | None = None,
                 coordinates: Tuple[float, ...] | None = None,
                 metadata: Dict[str, Any] | None = None):
        """Add a slot to all relevant indices."""
        # Add to R-tree if bounding box is provided
        if bounding_box:
            self.rtree_index.insert(slot_key, bounding_box)

        # Add to HNSW if embedding is provided
        if embedding:
            self.hnsw_index.add_node(slot_key, embedding)

        # Add to Quadtree/Octree if coordinates are provided
        if coordinates:
            self.quadtree_octree_index.insert(slot_key, coordinates)

        # Store metadata
        if metadata:
            self.slot_metadata[slot_key] = metadata

    def query_hybrid(self,
                     query_bounding_box: Tuple[float, float, float, float] | None = None,
                     query_embedding: List[float] | None = None,
                     query_coordinates: Tuple[float, float, float, float] | Tuple[float, float, float, float, float, float] | None = None,
                     k: int = 10) -> List[HybridQueryResult]:
        """Perform a hybrid query across all indices."""
        results: Dict[str, HybridQueryResult] = {}

        # Query R-tree if bounding box is provided
        if query_bounding_box:
            rtree_results = self._query_rtree(query_bounding_box)
            self._aggregate_results(rtree_results, results, "rtree", self.config.rtree_weight)

        # Query HNSW if embedding is provided
        if query_embedding:
            hnsw_results = self._query_hnsw(query_embedding, k)
            self._aggregate_results(hnsw_results, results, "hnsw", self.config.hnsw_weight)

        # Query Quadtree/Octree if coordinates are provided
        if query_coordinates:
            quadtree_octree_results = self._query_quadtree_octree(query_coordinates)
            self._aggregate_results(quadtree_octree_results, results, "quadtree_octree", self.config.quadtree_octree_weight)

        # Normalize scores and filter by thresholds
        normalized_results = self._normalize_and_filter(results, k)

        return normalized_results

    def _query_rtree(self, query_bounding_box: Tuple[float, float, float, float]) -> List[Tuple[str, float]]:
        """Query the R-tree index."""
        # For R-tree, we'll use a simple scoring based on overlap
        # This is a simplified implementation - in practice, you might want a more sophisticated scoring
        slot_keys = self.rtree_index.query_range(query_bounding_box)
        # Return all results with a score of 1.0 for simplicity
        return [(key, 1.0) for key in slot_keys]

    def _query_hnsw(self, query_embedding: List[float], k: int) -> List[Tuple[str, float]]:
        """Query the HNSW index."""
        results = self.hnsw_index.search(query_embedding, k)
        # Convert distances to similarities (lower distance = higher similarity)
        max_dist = max((dist for _, dist in results), default=1.0)
        if max_dist == 0:
            max_dist = 1.0
        return [(key, 1.0 - (dist / max_dist)) for key, dist in results]

    def _query_quadtree_octree(self, query_coordinates: Union[Tuple[float, float, float, float], Tuple[float, float, float, float, float, float]]) -> List[Tuple[str, float]]:
        """Query the Quadtree/Octree index."""
        slot_keys = []
        if len(query_coordinates) == 4:  # 2D range query
            # Extract the range boundary
            slot_keys = self.quadtree_octree_index.query_range_2d(query_coordinates)
        elif len(query_coordinates) == 6:  # 3D range query
            # Extract the range boundary
            slot_keys = self.quadtree_octree_index.query_range_3d(query_coordinates)

        # Return all results with a score of 1.0 for simplicity
        return [(key, 1.0) for key in slot_keys]

    def _aggregate_results(self, index_results: List[Tuple[str, float]],
                          aggregated_results: Dict[str, HybridQueryResult],
                          index_type: str, weight: float):
        """Aggregate results from a single index into the overall results."""
        for slot_key, score in index_results:
            if score >= getattr(self.config, f"{index_type}_threshold"):
                weighted_score = score * weight
                if slot_key in aggregated_results:
                    aggregated_results[slot_key].score += weighted_score
                    aggregated_results[slot_key].index_types.add(index_type)
                else:
                    aggregated_results[slot_key] = HybridQueryResult(
                        slot_key=slot_key,
                        score=weighted_score,
                        index_types={index_type}
                    )

    def _normalize_and_filter(self, results: Dict[str, HybridQueryResult],
                             k: int) -> List[HybridQueryResult]:
        """Normalize scores and filter results."""
        if not results:
            return []

        # Find max score for normalization
        max_score = max(result.score for result in results.values())

        # Normalize scores and convert to list
        normalized_results = []
        for result in results.values():
            if max_score > 0:
                result.score /= max_score
            normalized_results.append(result)

        # Sort by score and return top k
        normalized_results.sort(key=lambda r: r.score, reverse=True)
        return normalized_results[:k]

    def get_slot_metadata(self, slot_key: str) -> Dict[str, Any] | None:
        """Get metadata for a slot."""
        return self.slot_metadata.get(slot_key)