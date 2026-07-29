"""Tests for Hybrid indexing."""
import unittest
from scene_memory.scene.hybrid_index import HybridIndex, HybridIndexConfig, HybridQueryResult

class TestHybridIndex(unittest.TestCase):
    def test_add_slot(self):
        """Test adding slots to the hybrid index."""
        config = HybridIndexConfig()
        hybrid_index = HybridIndex(config)

        # Add a slot with all types of data
        hybrid_index.add_slot(
            slot_key="slot1",
            bounding_box=(0.0, 0.0, 1.0, 1.0),
            embedding=[1.0, 0.0, 0.0],
            coordinates=(0.5, 0.5),
            metadata={"type": "test"}
        )

        # Add a slot with only some data
        hybrid_index.add_slot(
            slot_key="slot2",
            embedding=[0.0, 1.0, 0.0]
        )

        # Check that metadata was stored
        metadata = hybrid_index.get_slot_metadata("slot1")
        self.assertEqual(metadata, {"type": "test"})

        metadata = hybrid_index.get_slot_metadata("slot2")
        self.assertIsNone(metadata)

    def test_query_hybrid(self):
        """Test hybrid querying."""
        config = HybridIndexConfig()
        hybrid_index = HybridIndex(config)

        # Add some slots
        hybrid_index.add_slot(
            slot_key="slot1",
            bounding_box=(0.0, 0.0, 1.0, 1.0),
            embedding=[1.0, 0.0, 0.0],
            coordinates=(0.5, 0.5)
        )

        hybrid_index.add_slot(
            slot_key="slot2",
            bounding_box=(2.0, 2.0, 3.0, 3.0),
            embedding=[0.0, 1.0, 0.0],
            coordinates=(2.5, 2.5)
        )

        hybrid_index.add_slot(
            slot_key="slot3",
            bounding_box=(0.5, 0.5, 1.5, 1.5),
            embedding=[0.9, 0.1, 0.0],
            coordinates=(1.0, 1.0)
        )

        # Perform a hybrid query
        results = hybrid_index.query_hybrid(
            query_bounding_box=(0.0, 0.0, 2.0, 2.0),
            query_embedding=[1.0, 0.0, 0.0],
            query_coordinates=(0.0, 0.0, 2.0, 2.0),
            k=3
        )

        # Check that we get results
        self.assertIsInstance(results, list)
        for result in results:
            self.assertIsInstance(result, HybridQueryResult)

        # Check that slot1 is likely to be the top result (matches all query types)
        if results:
            # At least slot1 should be in the results
            slot_keys = [result.slot_key for result in results]
            self.assertIn("slot1", slot_keys)

    def test_normalize_and_filter(self):
        """Test the normalize and filter function."""
        config = HybridIndexConfig()
        hybrid_index = HybridIndex(config)

        # Test with empty results
        empty_results = hybrid_index._normalize_and_filter({}, 10)
        self.assertEqual(empty_results, [])

    def test_aggregate_results(self):
        """Test the aggregate results function."""
        config = HybridIndexConfig()
        hybrid_index = HybridIndex(config)

        # Test aggregating results from different indices
        aggregated_results = {}
        hybrid_index._aggregate_results(
            [("slot1", 0.8), ("slot2", 0.6)],
            aggregated_results,
            "rtree",
            0.5
        )

        # Check that results were aggregated correctly
        self.assertIn("slot1", aggregated_results)
        self.assertIn("slot2", aggregated_results)
        self.assertEqual(aggregated_results["slot1"].score, 0.8 * 0.5)
        self.assertEqual(aggregated_results["slot1"].index_types, {"rtree"})

if __name__ == "__main__":
    unittest.main()