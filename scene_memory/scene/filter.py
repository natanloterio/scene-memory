"""Advanced filtering utilities for scene memory traversal.

This module implements Qdrant-like filtering during graph traversal for the scene memory architecture.
Filters can be applied during traversal to prune irrelevant paths early, improving performance
and precision of multi-hop reasoning.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Set, Union
from .scene import Slot, Scene


class FilterBuilder:
    """Builder for complex filters that can be applied during traversal."""

    def __init__(self):
        self.filters: Dict[str, Any] = {}

    def with_relation_type(self, relation_types: Union[str, Set[str], List[str]]) -> FilterBuilder:
        """Filter by relation type (e.g., 'person', 'city', 'country')."""
        if isinstance(relation_types, (list, set)):
            self.filters["relation_type"] = set(relation_types)
        else:
            self.filters["relation_type"] = relation_types
        return self

    def with_metadata(self, key: str, value: Any) -> FilterBuilder:
        """Filter by slot metadata."""
        self.filters[key] = value
        return self

    def with_recency(self, min_timestamp: int) -> FilterBuilder:
        """Filter by minimum timestamp (recency)."""
        self.filters["recency"] = min_timestamp
        return self

    def with_custom_filter(self, key: str, filter_func: Callable[[Any], bool]) -> FilterBuilder:
        """Filter with a custom function."""
        self.filters[key] = filter_func
        return self

    def build(self) -> Dict[str, Any]:
        """Build the filter dictionary."""
        return self.filters.copy()


def apply_filters_during_traversal(slot: Slot, filters: Dict[str, Any]) -> bool:
    """Apply filters during graph traversal, similar to Qdrant's approach.

    This function implements filtering during traversal, pruning irrelevant paths early
    in the search process rather than filtering after traversal.

    Args:
        slot: The slot to check
        filters: Dictionary of filters to apply

    Returns:
        True if the slot matches all filters, False otherwise
    """
    from .chain import relation_target_type

    for filter_key, filter_value in filters.items():
        # Check if filter applies to slot metadata
        if filter_key in slot.metadata:
            slot_value = slot.metadata[filter_key]
            # Handle different filter types during traversal
            if isinstance(filter_value, set):
                # Set membership filter during traversal
                if slot_value not in filter_value:
                    return False
            elif isinstance(filter_value, (list, tuple)):
                # List containment filter during traversal
                if slot_value not in filter_value:
                    return False
            elif callable(filter_value):
                # Custom filter function during traversal
                if not filter_value(slot_value):
                    return False
            else:
                # Direct equality filter during traversal
                if slot_value != filter_value:
                    return False
        elif filter_key == "relation_type":
            # Special filter for relation type during traversal
            target_type = relation_target_type(slot.relation)
            if isinstance(filter_value, set):
                if target_type not in filter_value:
                    return False
            else:
                if target_type != filter_value:
                    return False
        elif filter_key == "recency":
            # Special filter for recency during traversal
            current = slot.current
            if current and isinstance(filter_value, int):
                # Filter by minimum timestamp
                if current.unit.ts < filter_value:
                    return False
        else:
            # Filter key not present in slot metadata - exclude during traversal
            return False
    return True


def filter_scene_slots(scene: Scene, filters: Dict[str, Any]) -> List[Slot]:
    """Filter scene slots with the given filters.

    This is a post-processing filter, less efficient than filtering during traversal
    but useful for certain use cases.

    Args:
        scene: The scene to filter
        filters: Dictionary of filters to apply

    Returns:
        List of slots that match all filters
    """
    return [slot for slot in scene.slots.values()
            if apply_filters_during_traversal(slot, filters)]


# Predefined filter builders for common use cases
def person_relation_filter() -> Dict[str, Any]:
    """Filter for person-related relations."""
    return FilterBuilder().with_relation_type("person").build()


def location_relation_filter(location_types: Set[str] = None) -> Dict[str, Any]:
    """Filter for location-related relations."""
    if location_types is None:
        location_types = {"city", "country", "continent"}
    return FilterBuilder().with_relation_type(location_types).build()


def recent_filter(min_timestamp: int) -> Dict[str, Any]:
    """Filter for recent slots."""
    return FilterBuilder().with_recency(min_timestamp).build()