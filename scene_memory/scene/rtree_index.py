"""R-tree indexing for scene memory slots."""
import math
from typing import List, Tuple, Dict, Set, Any, Optional
from dataclasses import dataclass, field

@dataclass
class RTreeSlotMixin:
    """Mixin to add R-tree indexing capabilities to slots."""
    bounding_box: Tuple[float, float, float, float] | None = field(default=None, kw_only=True)
    metadata: Dict[str, Any] = field(default_factory=dict, kw_only=True)

class RTreeNode:
    """Node in an R-tree structure."""

    def __init__(self, is_leaf: bool = False):
        self.is_leaf = is_leaf
        self.entries: List['RTreeEntry'] = []
        self.mbr: Tuple[float, float, float, float] | None = None  # Minimum Bounding Rectangle

    def update_mbr(self):
        """Update the minimum bounding rectangle of this node."""
        if not self.entries:
            self.mbr = None
            return

        min_x = min(entry.mbr[0] for entry in self.entries)
        min_y = min(entry.mbr[1] for entry in self.entries)
        max_x = max(entry.mbr[2] for entry in self.entries)
        max_y = max(entry.mbr[3] for entry in self.entries)
        self.mbr = (min_x, min_y, max_x, max_y)

class RTreeEntry:
    """Entry in an R-tree node."""

    def __init__(self, mbr: Tuple[float, float, float, float], child_node=None, slot_key=None):
        self.mbr = mbr  # (min_x, min_y, max_x, max_y)
        self.child = child_node  # For internal nodes
        self.slot_key = slot_key  # For leaf nodes

class RTree:
    """R-tree implementation for spatial indexing of scene memory slots."""

    def __init__(self, max_entries: int = 10):
        self.max_entries = max_entries
        self.root = RTreeNode(is_leaf=True)
        self.slot_key_to_entry: Dict[str, RTreeEntry] = {}

    def _calculate_mbr(self, bounding_box: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
        """Calculate MBR from bounding box."""
        return bounding_box

    def insert(self, slot_key: str, bounding_box: Tuple[float, float, float, float]):
        """Insert a slot into the R-tree."""
        mbr = self._calculate_mbr(bounding_box)
        entry = RTreeEntry(mbr, slot_key=slot_key)
        self.slot_key_to_entry[slot_key] = entry

        # Handle root split if needed
        if len(self.root.entries) >= self.max_entries:
            self._split_root()

        self._insert_entry(self.root, entry)
        self.root.update_mbr()

    def _insert_entry(self, node: RTreeNode, entry: RTreeEntry):
        """Insert an entry into a node."""
        if node.is_leaf:
            node.entries.append(entry)
            if len(node.entries) > self.max_entries:
                self._split_node(node)
        else:
            # Choose best child node
            best_child = self._choose_subtree(node, entry)
            self._insert_entry(best_child, entry)
            node.update_mbr()

            if len(best_child.entries) > self.max_entries:
                self._split_node(best_child)
                node.update_mbr()

    def _choose_subtree(self, node: RTreeNode, entry: RTreeEntry) -> RTreeNode:
        """Choose the best subtree for insertion."""
        if not node.entries:
            return node

        # Find child with minimum area enlargement
        best_child = node.entries[0].child
        min_enlargement = float('inf')

        for child_entry in node.entries:
            enlargement = self._calculate_enlargement(child_entry.mbr, entry.mbr)
            if enlargement < min_enlargement:
                min_enlargement = enlargement
                best_child = child_entry.child

        return best_child

    def _calculate_enlargement(self, mbr1: Tuple[float, float, float, float],
                              mbr2: Tuple[float, float, float, float]) -> float:
        """Calculate the area enlargement needed to include both MBRs."""
        new_min_x = min(mbr1[0], mbr2[0])
        new_min_y = min(mbr1[1], mbr2[1])
        new_max_x = max(mbr1[2], mbr2[2])
        new_max_y = max(mbr1[3], mbr2[3])

        new_area = (new_max_x - new_min_x) * (new_max_y - new_min_y)
        old_area = (mbr1[2] - mbr1[0]) * (mbr1[3] - mbr1[1])

        return new_area - old_area

    def _split_node(self, node: RTreeNode):
        """Split a node that has exceeded its capacity."""
        # Simple split: divide entries into two groups
        entries = node.entries
        node.entries = []

        # Split entries into two groups
        mid = len(entries) // 2
        group1 = entries[:mid]
        group2 = entries[mid:]

        # Create new nodes for each group
        new_node1 = RTreeNode(is_leaf=node.is_leaf)
        new_node1.entries = group1
        new_node1.update_mbr()

        new_node2 = RTreeNode(is_leaf=node.is_leaf)
        new_node2.entries = group2
        new_node2.update_mbr()

        # If this was the root, create a new root
        if node == self.root:
            self.root = RTreeNode(is_leaf=False)
            self.root.entries.append(RTreeEntry(new_node1.mbr, child_node=new_node1))
            self.root.entries.append(RTreeEntry(new_node2.mbr, child_node=new_node2))
            self.root.update_mbr()
        else:
            # Add new nodes to parent
            # This is a simplified implementation - in practice, you'd need to handle parent references
            pass

    def _split_root(self):
        """Split the root node when it exceeds capacity."""
        old_root = self.root
        self.root = RTreeNode(is_leaf=False)

        # Create two new leaf nodes
        new_node1 = RTreeNode(is_leaf=True)
        new_node2 = RTreeNode(is_leaf=True)

        # Split entries
        mid = len(old_root.entries) // 2
        new_node1.entries = old_root.entries[:mid]
        new_node2.entries = old_root.entries[mid:]

        new_node1.update_mbr()
        new_node2.update_mbr()

        # Add new nodes to root
        self.root.entries.append(RTreeEntry(new_node1.mbr, child_node=new_node1))
        self.root.entries.append(RTreeEntry(new_node2.mbr, child_node=new_node2))
        self.root.update_mbr()

    def query_range(self, bounding_box: Tuple[float, float, float, float]) -> List[str]:
        """Query all slot keys within a bounding box."""
        result = []
        self._range_query(self.root, bounding_box, result)
        return result

    def _range_query(self, node: RTreeNode, query_box: Tuple[float, float, float, float],
                     result: List[str]):
        """Perform a range query on the R-tree."""
        if not node.mbr or not self._overlaps(node.mbr, query_box):
            return

        if node.is_leaf:
            for entry in node.entries:
                if self._overlaps(entry.mbr, query_box):
                    result.append(entry.slot_key)
        else:
            for entry in node.entries:
                self._range_query(entry.child, query_box, result)

    def _overlaps(self, box1: Tuple[float, float, float, float],
                  box2: Tuple[float, float, float, float]) -> bool:
        """Check if two bounding boxes overlap (touching does not count as overlapping)."""
        return not (box1[2] <= box2[0] or box1[0] >= box2[2] or
                   box1[3] <= box2[1] or box1[1] >= box2[3])

    def delete(self, slot_key: str):
        """Delete a slot from the R-tree."""
        if slot_key in self.slot_key_to_entry:
            entry = self.slot_key_to_entry[slot_key]
            # In a full implementation, you would remove the entry from the tree
            # This is a simplified version that just removes from the mapping
            del self.slot_key_to_entry[slot_key]