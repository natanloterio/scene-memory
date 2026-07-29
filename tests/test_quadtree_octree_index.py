"""Tests for Quadtree/Octree indexing."""
import unittest
from scene_memory.scene.quadtree_octree_index import QuadtreeNode, OctreeNode, QuadtreeOctreeIndex

class TestQuadtreeOctreeIndex(unittest.TestCase):
    def test_quadtree_insert_and_query(self):
        """Test inserting slots and querying by 2D bounding box."""
        # Create a quadtree with boundary (0, 0, 10, 10)
        quadtree = QuadtreeNode((0, 0, 10, 10))

        # Insert some points
        self.assertTrue(quadtree.insert((2.0, 2.0), "slot1"))
        self.assertTrue(quadtree.insert((8.0, 8.0), "slot2"))
        self.assertTrue(quadtree.insert((3.0, 3.0), "slot3"))

        # Query a bounding box that should contain slot1 and slot3
        results = quadtree.query_range((1.0, 1.0, 4.0, 4.0))
        self.assertIn("slot1", results)
        self.assertIn("slot3", results)
        self.assertNotIn("slot2", results)

    def test_octree_insert_and_query(self):
        """Test inserting slots and querying by 3D bounding box."""
        # Create an octree with boundary (0, 0, 0, 10, 10, 10)
        octree = OctreeNode((0, 0, 0, 10, 10, 10))

        # Insert some points
        self.assertTrue(octree.insert((2.0, 2.0, 2.0), "slot1"))
        self.assertTrue(octree.insert((8.0, 8.0, 8.0), "slot2"))
        self.assertTrue(octree.insert((3.0, 3.0, 3.0), "slot3"))

        # Query a bounding box that should contain slot1 and slot3
        results = octree.query_range((1.0, 1.0, 1.0, 4.0, 4.0, 4.0))
        self.assertIn("slot1", results)
        self.assertIn("slot3", results)
        self.assertNotIn("slot2", results)

    def test_quadtree_octree_index(self):
        """Test the combined quadtree/octree index."""
        # Create index with both 2D and 3D boundaries
        index = QuadtreeOctreeIndex(
            boundary_2d=(0, 0, 10, 10),
            boundary_3d=(0, 0, 0, 10, 10, 10)
        )

        # Insert 2D point
        index.insert("slot1", (2.0, 2.0))

        # Insert 3D point
        index.insert("slot2", (8.0, 8.0, 8.0))

        # Query 2D range
        results_2d = index.query_range_2d((1.0, 1.0, 4.0, 4.0))
        self.assertIn("slot1", results_2d)
        self.assertNotIn("slot2", results_2d)

        # Query 3D range
        results_3d = index.query_range_3d((7.0, 7.0, 7.0, 9.0, 9.0, 9.0))
        self.assertIn("slot2", results_3d)
        self.assertNotIn("slot1", results_3d)

if __name__ == "__main__":
    unittest.main()