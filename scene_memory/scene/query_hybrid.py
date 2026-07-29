"""Hybrid query resolution for scene memory."""
from typing import List, Tuple, Dict, Set, Any, Optional, Union
from dataclasses import dataclass, field

from .scene import Scene, Slot
from .hybrid_index import HybridQueryResult

@dataclass
class HybridQueryResolution:
    """Result of a hybrid query resolution."""
    slot: Slot | None
    score: float
    index_types_used: Set[str]
    metadata: Dict[str, Any] | None = None

def resolve_query_hybrid(scene: Scene,
                         query_bounding_box: Tuple[float, float, float, float] | None = None,
                         query_embedding: List[float] | None = None,
                         query_coordinates: Tuple[float, float, float, float] | Tuple[float, float, float, float, float, float] | None = None,
                         k: int = 10) -> List[HybridQueryResolution]:
    """Resolve a query using the hybrid index."""
    # Perform hybrid query
    hybrid_results = scene.hybrid_index.query_hybrid(
        query_bounding_box=query_bounding_box,
        query_embedding=query_embedding,
        query_coordinates=query_coordinates,
        k=k
    )

    # Convert hybrid results to slot resolutions
    resolutions = []
    for result in hybrid_results:
        slot = scene.slots.get(result.slot_key)
        if slot:
            metadata = scene.hybrid_index.get_slot_metadata(result.slot_key)
            resolutions.append(HybridQueryResolution(
                slot=slot,
                score=result.score,
                index_types_used=result.index_types,
                metadata=metadata
            ))

    return resolutions

def resolve_query_hybrid_best(scene: Scene,
                              query_bounding_box: Tuple[float, float, float, float] | None = None,
                              query_embedding: List[float] | None = None,
                              query_coordinates: Tuple[float, float, float, float] | Tuple[float, float, float, float, float, float] | None = None,
                              k: int = 10) -> HybridQueryResolution | None:
    """Resolve a query using the hybrid index and return the best result."""
    resolutions = resolve_query_hybrid(
        scene=scene,
        query_bounding_box=query_bounding_box,
        query_embedding=query_embedding,
        query_coordinates=query_coordinates,
        k=k
    )

    if not resolutions:
        return None

    # Return the resolution with the highest score
    return max(resolutions, key=lambda r: r.score)