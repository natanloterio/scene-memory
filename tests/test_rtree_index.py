"""Tests for R-tree indexing."""
import unittest
from scene_memory.scene.rtree_index import RTree, RTreeNode, RTreeEntry

class TestRTree(unittest.TestCase):
    def test_insert_and_query(self):
        """Test inserting slots and querying by bounding box."""
        rtree = RTree()

        # Insert some slots with bounding boxes
        rtree.insert("slot1", (0.0, 0.0, 1.0, 1.0))
        rtree.insert("slot2", (2.0, 2.0, 3.0, 3.0))
        rtree.insert("slot3", (0.5, 0.5, 1.5, 1.5))

        # Query a bounding box that should contain slot1 and slot3
        results = rtree.query_range((0.0, 0.0, 2.0, 2.0))
        self.assertIn("slot1", results)
        self.assertIn("slot3", results)
        self.assertNotIn("slot2", results)

    def test_overlaps(self):
        """Test the overlaps function."""
        rtree = RTree()

        # Test overlapping boxes
        self.assertTrue(rtree._overlaps((0.0, 0.0, 2.0, 2.0), (1.0, 1.0, 3.0, 3.0)))

        # Test non-overlapping boxes
        self.assertFalse(rtree._overlaps((0.0, 0.0, 1.0, 1.0), (2.0, 2.0, 3.0, 3.0)))

        # Test touching boxes (should not overlap)
        self.assertFalse(rtree._overlaps((0.0, 0.0, 1.0, 1.0), (1.0, 1.0, 2.0, 2.0)))

if __name__ == "__main__":
    unittest.main()