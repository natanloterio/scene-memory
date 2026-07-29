"""More comprehensive tests for spatial indexing functionality."""
import unittest
import numpy as np
from scene_memory.scene.spatial_index import HNSWGraph, cosine_similarity, SpatialSlotMixin

class TestHNSWGraphComprehensive(unittest.TestCase):
    """Comprehensive test for HNSW graph implementation."""

    def test_hnsw_search_quality(self):
        """Test HNSW graph search quality with known data."""
        # Create graph with small M for deterministic behavior
        graph = HNSWGraph(max_level=2, ef_construction=50, M=4)

        # Add nodes in a pattern where we know the nearest neighbors
        nodes = {
            "center": [0.0, 0.0, 0.0],
            "near1": [0.1, 0.0, 0.0],
            "near2": [0.0, 0.1, 0.0],
            "far1": [1.0, 0.0, 0.0],
            "far2": [0.0, 1.0, 0.0]
        }

        # Add all nodes
        for node_id, embedding in nodes.items():
            graph.add_node(node_id, embedding)

        # Search for neighbors of center point
        results = graph.search([0.0, 0.0, 0.0], k=3)

        # Should find the center point and two nearest neighbors
        self.assertEqual(len(results), 3)

        # First result should be the center point (distance 0)
        self.assertEqual(results[0][0], "center")
        self.assertEqual(results[0][1], 0.0)

    def test_hnsw_scaling(self):
        """Test HNSW graph with larger dataset."""
        graph = HNSWGraph(max_level=3, ef_construction=100, M=8)

        # Add 100 random nodes
        for i in range(100):
            embedding = [np.random.random() for _ in range(10)]
            graph.add_node(f"node_{i}", embedding)

        # Search should still work
        query = [0.5] * 10
        results = graph.search(query, k=5)

        self.assertEqual(len(results), 5)

        # All distances should be non-negative
        for node_id, distance in results:
            self.assertGreaterEqual(distance, 0.0)

class TestSpatialSlotMixin(unittest.TestCase):
    """Test SpatialSlotMixin functionality."""

    def test_spatial_slot_mixin_creation(self):
        """Test creation of spatial slot mixin."""
        mixin = SpatialSlotMixin(
            embedding=[0.1, 0.2, 0.3],
            metadata={"type": "location", "confidence": 0.95},
            coordinates=(48.8566, 2.3522),  # Paris coordinates
            relation_type="city"
        )

        self.assertEqual(mixin.embedding, [0.1, 0.2, 0.3])
        self.assertEqual(mixin.metadata["type"], "location")
        self.assertEqual(mixin.coordinates, (48.8566, 2.3522))
        self.assertEqual(mixin.relation_type, "city")

    def test_spatial_slot_default_values(self):
        """Test spatial slot mixin with default values."""
        mixin = SpatialSlotMixin()

        self.assertIsNone(mixin.embedding)
        self.assertEqual(mixin.metadata, {})
        self.assertIsNone(mixin.coordinates)
        self.assertIsNone(mixin.context_vector)
        self.assertIsNone(mixin.relation_type)
        self.assertIsNone(mixin.first_seen)
        self.assertIsNone(mixin.last_updated)

if __name__ == "__main__":
    unittest.main()