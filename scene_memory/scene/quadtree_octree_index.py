"""Quadtree and Octree indexing for scene memory slots."""
import math
from typing import List, Tuple, Dict, Set, Any, Optional, Union
from dataclasses import dataclass, field

@dataclass
class QuadtreeOctreeSlotMixin:
    """Mixin to add quadtree/octree indexing capabilities to slots."""
    coordinates: Tuple[float, ...] | None = field(default=None, kw_only=True)
    metadata: Dict[str, Any] = field(default_factory=dict, kw_only=True)

class QuadtreeNode:
    """Node in a quadtree structure for 2D spatial indexing."""

    def __init__(self, boundary: Tuple[float, float, float, float], capacity: int = 4):
        """
        Initialize a quadtree node.

        Args:
            boundary: (x, y, width, height) representing the boundary of this node
            capacity: Maximum number of points before subdivision
        """
        self.boundary = boundary
        self.capacity = capacity
        self.points: List[Tuple[Tuple[float, float], str]] = []  # [(coordinates, slot_key), ...]
        self.divided = False
        self.children: List[QuadtreeNode] = []

    def contains(self, point: Tuple[float, float]) -> bool:
        """Check if a point is within this node's boundary."""
        x, y = point
        bx, by, bw, bh = self.boundary
        return bx <= x < bx + bw and by <= y < by + bh

    def intersects(self, range_boundary: Tuple[float, float, float, float]) -> bool:
        """Check if a range boundary intersects with this node's boundary."""
        bx, by, bw, bh = self.boundary
        rx, ry, rw, rh = range_boundary
        return not (rx > bx + bw or rx + rw < bx or ry > by + bh or ry + rh < by)

    def subdivide(self):
        """Subdivide this node into four quadrants."""
        x, y, w, h = self.boundary
        hw, hh = w / 2, h / 2

        # Northwest
        self.children.append(QuadtreeNode((x, y, hw, hh), self.capacity))
        # Northeast
        self.children.append(QuadtreeNode((x + hw, y, hw, hh), self.capacity))
        # Southwest
        self.children.append(QuadtreeNode((x, y + hh, hw, hh), self.capacity))
        # Southeast
        self.children.append(QuadtreeNode((x + hw, y + hh, hw, hh), self.capacity))

        self.divided = True

    def insert(self, point: Tuple[float, float], slot_key: str) -> bool:
        """Insert a point into the quadtree."""
        if not self.contains(point):
            return False

        if len(self.points) < self.capacity and not self.divided:
            self.points.append((point, slot_key))
            return True

        if not self.divided:
            self.subdivide()

        for child in self.children:
            if child.insert(point, slot_key):
                return True

        return False

    def query_range(self, range_boundary: Tuple[float, float, float, float]) -> List[str]:
        """Query all slot keys within a boundary."""
        found = []

        if not self.intersects(range_boundary):
            return found

        for point, slot_key in self.points:
            px, py = point
            rx, ry, rw, rh = range_boundary
            if rx <= px < rx + rw and ry <= py < ry + rh:
                found.append(slot_key)

        if self.divided:
            for child in self.children:
                found.extend(child.query_range(range_boundary))

        return found

class OctreeNode:
    """Node in an octree structure for 3D spatial indexing."""

    def __init__(self, boundary: Tuple[float, float, float, float, float, float], capacity: int = 8):
        """
        Initialize an octree node.

        Args:
            boundary: (x, y, z, width, height, depth) representing the boundary of this node
            capacity: Maximum number of points before subdivision
        """
        self.boundary = boundary
        self.capacity = capacity
        self.points: List[Tuple[Tuple[float, float, float], str]] = []  # [(coordinates, slot_key), ...]
        self.divided = False
        self.children: List[OctreeNode] = []

    def contains(self, point: Tuple[float, float, float]) -> bool:
        """Check if a point is within this node's boundary."""
        x, y, z = point
        bx, by, bz, bw, bh, bd = self.boundary
        return (bx <= x < bx + bw and
                by <= y < by + bh and
                bz <= z < bz + bd)

    def intersects(self, range_boundary: Tuple[float, float, float, float, float, float]) -> bool:
        """Check if a range boundary intersects with this node's boundary."""
        bx, by, bz, bw, bh, bd = self.boundary
        rx, ry, rz, rw, rh, rd = range_boundary
        return not (rx > bx + bw or rx + rw < bx or
                   ry > by + bh or ry + rh < by or
                   rz > bz + bd or rz + rd < bz)

    def subdivide(self):
        """Subdivide this node into eight octants."""
        x, y, z, w, h, d = self.boundary
        hw, hh, hd = w / 2, h / 2, d / 2

        # Top layer
        # Northwest
        self.children.append(OctreeNode((x, y, z, hw, hh, hd), self.capacity))
        # Northeast
        self.children.append(OctreeNode((x + hw, y, z, hw, hh, hd), self.capacity))
        # Southwest
        self.children.append(OctreeNode((x, y + hh, z, hw, hh, hd), self.capacity))
        # Southeast
        self.children.append(OctreeNode((x + hw, y + hh, z, hw, hh, hd), self.capacity))

        # Bottom layer
        # Northwest
        self.children.append(OctreeNode((x, y, z + hd, hw, hh, hd), self.capacity))
        # Northeast
        self.children.append(OctreeNode((x + hw, y, z + hd, hw, hh, hd), self.capacity))
        # Southwest
        self.children.append(OctreeNode((x, y + hh, z + hd, hw, hh, hd), self.capacity))
        # Southeast
        self.children.append(OctreeNode((x + hw, y + hh, z + hd, hw, hh, hd), self.capacity))

        self.divided = True

    def insert(self, point: Tuple[float, float, float], slot_key: str) -> bool:
        """Insert a point into the octree."""
        if not self.contains(point):
            return False

        if len(self.points) < self.capacity and not self.divided:
            self.points.append((point, slot_key))
            return True

        if not self.divided:
            self.subdivide()

        for child in self.children:
            if child.insert(point, slot_key):
                return True

        return False

    def query_range(self, range_boundary: Tuple[float, float, float, float, float, float]) -> List[str]:
        """Query all slot keys within a boundary."""
        found = []

        if not self.intersects(range_boundary):
            return found

        for point, slot_key in self.points:
            px, py, pz = point
            rx, ry, rz, rw, rh, rd = range_boundary
            if (rx <= px < rx + rw and
                ry <= py < ry + rh and
                rz <= pz < rz + rd):
                found.append(slot_key)

        if self.divided:
            for child in self.children:
                found.extend(child.query_range(range_boundary))

        return found

class QuadtreeOctreeIndex:
    """Quadtree/Octree index for spatial indexing of scene memory slots."""

    def __init__(self, boundary_2d: Tuple[float, float, float, float] | None = None,
                 boundary_3d: Tuple[float, float, float, float, float, float] | None = None,
                 capacity: int = 4):
        """
        Initialize the quadtree/octree index.

        Args:
            boundary_2d: Boundary for 2D indexing (x, y, width, height)
            boundary_3d: Boundary for 3D indexing (x, y, z, width, height, depth)
            capacity: Maximum number of points before subdivision
        """
        self.quadtree: QuadtreeNode | None = None
        self.octree: OctreeNode | None = None
        self.slot_key_to_point: Dict[str, Tuple[float, ...]] = {}

        if boundary_2d:
            self.quadtree = QuadtreeNode(boundary_2d, capacity)
        if boundary_3d:
            self.octree = OctreeNode(boundary_3d, capacity)

    def insert(self, slot_key: str, coordinates: Tuple[float, ...]):
        """Insert a slot into the appropriate spatial index."""
        self.slot_key_to_point[slot_key] = coordinates

        if len(coordinates) == 2 and self.quadtree:
            self.quadtree.insert(coordinates, slot_key)
        elif len(coordinates) == 3 and self.octree:
            self.octree.insert(coordinates, slot_key)

    def query_range_2d(self, boundary: Tuple[float, float, float, float]) -> List[str]:
        """Query all slot keys within a 2D boundary."""
        if self.quadtree:
            return self.quadtree.query_range(boundary)
        return []

    def query_range_3d(self, boundary: Tuple[float, float, float, float, float, float]) -> List[str]:
        """Query all slot keys within a 3D boundary."""
        if self.octree:
            return self.octree.query_range(boundary)
        return []

    def delete(self, slot_key: str):
        """Delete a slot from the spatial index."""
        if slot_key in self.slot_key_to_point:
            # In a full implementation, you would remove the point from the tree
            # This is a simplified version that just removes from the mapping
            del self.slot_key_to_point[slot_key]