"""Tests for spatial indexing functionality."""
import unittest
import numpy as np
from scene_memory.scene.spatial_index import HNSWGraph, cosine_similarity

class TestHNSWGraph(unittest.TestCase):
    """Test HNSW graph implementation."""

    def test_hnsw_basic_functionality(self):
        """Test basic HNSW graph functionality."""
        # Create graph
        graph = HNSWGraph(max_level=3, ef_construction=100, M=16)

        # Add some nodes
        graph.add_node("node1", [1.0, 0.0, 0.0])
        graph.add_node("node2", [0.0, 1.0, 0.0])
        graph.add_node("node3", [0.0, 0.0, 1.0])
        graph.add_node("node4", [0.9, 0.1, 0.0])  # Similar to node1

        # Search for nearest neighbors
        results = graph.search([1.0, 0.0, 0.0], k=2)
        
        # Should find node1 and node4 as closest to [1.0, 0.0, 0.0]
        self.assertEqual(len(results), 2)
        self.assertIn(results[0][0], ["node1", "node4"])  # Closest should be one of these

    def test_cosine_similarity(self):
        """Test cosine similarity function."""
        # Test identical vectors
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [1.0, 0.0, 0.0]
        self.assertEqual(cosine_similarity(vec1, vec2), 1.0)

        # Test orthogonal vectors
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [0.0, 1.0, 0.0]
        self.assertEqual(cosine_similarity(vec1, vec2), 0.0)

        # Test opposite vectors
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [-1.0, 0.0, 0.0]
        self.assertEqual(cosine_similarity(vec1, vec2), -1.0)

        # Test empty vectors
        self.assertEqual(cosine_similarity([], []), 0.0)
        self.assertEqual(cosine_similarity([1.0], []), 0.0)

class TestSpatialIndexing(unittest.TestCase):
    """Test spatial indexing integration."""

    def test_spatial_index_creation(self):
        """The spatial mixin still imports.

        This used to also import SpatialIndex/SpatialSlotCandidate from
        scene_memory.scene.spatial_example. That module was the only place
        those two names ever existed, nothing in the package imported it, and
        the one branch that named SpatialSlotCandidate looked for it in
        spatial_index instead — where it was never defined. Module deleted;
        this test now asserts what actually ships.
        """
        from scene_memory.scene.spatial_index import SpatialSlotMixin

        self.assertTrue(callable(getattr(SpatialSlotMixin, "__init__", None)))

if __name__ == "__main__":
    unittest.main()
