"""Tests for HNSW indexing."""
import unittest
import math
from scene_memory.scene.hnsw_index import HNSWGraph, cosine_similarity

class TestHNSW(unittest.TestCase):
    def test_add_node_and_search(self):
        """Test adding nodes to the HNSW graph and searching for nearest neighbors."""
        hnsw = HNSWGraph(max_level=3, ef_construction=100, M=16)

        # Add some nodes with embeddings
        hnsw.add_node("node1", [1.0, 0.0, 0.0])
        hnsw.add_node("node2", [0.0, 1.0, 0.0])
        hnsw.add_node("node3", [0.0, 0.0, 1.0])
        hnsw.add_node("node4", [0.9, 0.1, 0.0])  # Should be close to node1

        # Search for nearest neighbors to [1.0, 0.0, 0.0]
        results = hnsw.search([1.0, 0.0, 0.0], k=2)

        # Check that we get results
        self.assertGreater(len(results), 0)

        # Check that node1 is the closest (distance should be 0)
        self.assertEqual(results[0][0], "node1")
        self.assertAlmostEqual(results[0][1], 0.0, places=5)

        # Check that node4 is the second closest
        self.assertEqual(results[1][0], "node4")

    def test_cosine_similarity(self):
        """Test cosine similarity calculation."""
        # Test identical vectors
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0, 0.0], [1.0, 0.0, 0.0]), 1.0, places=5)

        # Test orthogonal vectors
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0, 0.0], [0.0, 1.0, 0.0]), 0.0, places=5)

        # Test opposite vectors
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]), -1.0, places=5)

        # Test some other vectors
        self.assertAlmostEqual(cosine_similarity([1.0, 1.0], [1.0, 1.0]), 1.0, places=5)
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [0.5, math.sqrt(3)/2]), 0.5, places=5)

if __name__ == "__main__":
    unittest.main()