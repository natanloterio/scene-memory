"""Example usage of spatial indexing in scene memory."""
import numpy as np
from typing import List, Dict, Any
from .spatial_index import HNSWGraph, SpatialSlotMixin, cosine_similarity
from .scene import Slot, Scene
from . import canon

class SpatialIndex:
    """Spatial index for scene memory slots."""

    def __init__(self):
        self.hnsw_graph = HNSWGraph()
        self.slot_vectors: Dict[str, List[float]] = {}
        self.metadata_index: Dict[str, Dict[Any, set]] = {}

    def add_slot(self, slot: Slot, embedding: List[float] | None = None) -> None:
        """Add a slot to the spatial index."""
        # Generate embedding if not provided
        if embedding is None:
            embedding = self._generate_embedding(slot)

        # Store embedding
        self.slot_vectors[slot.key] = embedding

        # Add to HNSW graph
        self.hnsw_graph.add_node(slot.key, embedding)

        # Index metadata
        self._index_metadata(slot)

    def _generate_embedding(self, slot: Slot) -> List[float]:
        """Generate a simple embedding for a slot."""
        # Simple hash-based embedding for demonstration
        text = f"{slot.subject} {slot.relation}"
        tokens = text.split()
        embedding = [0.0] * 128

        for i, token in enumerate(tokens):
            if i < 128:
                # Simple hash-based value
                hash_val = hash(token) % 1000
                embedding[i] = hash_val / 1000.0

        # Normalize
        norm = sum(x * x for x in embedding) ** 0.5
        if norm > 0:
            embedding = [x / norm for x in embedding]

        return embedding

    def _index_metadata(self, slot: Slot) -> None:
        """Index slot metadata for filtering."""
        # Index relation type
        relation_type = self._get_relation_type(slot.relation)
        if relation_type:
            if "relation_type" not in self.metadata_index:
                self.metadata_index["relation_type"] = {}
            if relation_type not in self.metadata_index["relation_type"]:
                self.metadata_index["relation_type"][relation_type] = set()
            self.metadata_index["relation_type"][relation_type].add(slot.key)

    def _get_relation_type(self, relation: str) -> str | None:
        """Get the type of a relation."""
        tokens = canon.canon_relation(relation)

        # Location types
        location_types = [
            ({"city", "capital", "headquarters"}, "city"),
            ({"country", "citizen"}, "country"),
            ({"continent"}, "continent"),
            ({"language"}, "language"),
            ({"sport"}, "sport"),
            ({"position"}, "position"),
            ({"educated", "university"}, "university"),
            ({"genre", "music"}, "genre"),
            ({"religion", "affiliated"}, "religion"),
            ({"field"}, "field")
        ]

        person_tokens = {"spouse", "child", "author", "director", "chairperson", "officer",
                        "executive", "minister", "head", "founded", "founder", "developed",
                        "performed", "produced", "created"}

        for keys, target in location_types:
            if keys & tokens:
                return target
        if tokens & person_tokens:
            return "person"
        return None

    def find_similar_slots(self, query_embedding: List[float], k: int = 10) -> List[tuple]:
        """Find slots similar to query embedding."""
        return self.hnsw_graph.search(query_embedding, k)

    def filter_slots(self, filters: Dict[str, Any]) -> set:
        """Filter slots based on metadata criteria."""
        if not filters:
            return set()

        # Start with all slots
        result_slots = None

        for filter_key, filter_value in filters.items():
            if filter_key in self.metadata_index:
                matching_slots = set()

                if isinstance(filter_value, set):
                    # Match any value in the set
                    for value in filter_value:
                        if value in self.metadata_index[filter_key]:
                            matching_slots.update(self.metadata_index[filter_key][value])
                elif filter_value in self.metadata_index[filter_key]:
                    matching_slots = self.metadata_index[filter_key][filter_value]

                if result_slots is None:
                    result_slots = matching_slots
                else:
                    result_slots &= matching_slots

        return result_slots or set()

class SpatialSlotCandidate:
    """Candidate slot with spatial scoring."""

    def __init__(self, slot: Slot, spatial_score: float = 0.0,
                 context_score: float = 0.0, metadata_score: float = 0.0):
        self.slot = slot
        self.spatial_score = spatial_score
        self.context_score = context_score
        self.metadata_score = metadata_score

    @property
    def total_score(self) -> float:
        """Combined score from all factors."""
        # Weighted combination of scores
        return (
            0.5 * self.spatial_score +
            0.3 * self.context_score +
            0.2 * self.metadata_score
        )

# Example usage
def create_spatial_scene_example():
    """Create an example scene with spatial indexing."""
    # Create scene (this would normally be populated with real data)
    scene = Scene()

    # Create spatial index
    spatial_index = SpatialIndex()

    # Example: Add some slots to the spatial index
    # In practice, these would come from the scene
    example_slots = [
        Slot("Paris", "capital of", "paris|capital+of"),
        Slot("France", "citizen of", "france|citizen+of"),
        Slot("Shakespeare", "author of", "shakespeare|author+of"),
        Slot("Hamlet", "written by", "hamlet|written+by")
    ]

    # Add slots to spatial index
    for slot in example_slots:
        spatial_index.add_slot(slot)

    # Example query embedding (in practice, this would be generated from the query)
    query_embedding = [0.1, 0.2, 0.3] + [0.0] * 125  # Simple example

    # Find similar slots
    similar_slots = spatial_index.find_similar_slots(query_embedding, k=5)
    print("Similar slots:", similar_slots)

    # Example filtering
    filters = {"relation_type": {"city", "country"}}
    filtered_slots = spatial_index.filter_slots(filters)
    print("Filtered slots:", filtered_slots)

    return scene, spatial_index

if __name__ == "__main__":
    scene, spatial_index = create_spatial_scene_example()
