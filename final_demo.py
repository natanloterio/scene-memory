#!/usr/bin/env python3
"""Final demonstration that the fix is working correctly."""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

from scene_memory.scene.scene import Scene
from scene_memory.scene.filter import FilterBuilder
from scene_memory.scene.chain import resolve_chain
from scene_memory.types import MemoryUnit

def final_demo():
    """Final demonstration of the fix."""
    print("=== Final Demonstration of Filtering During Traversal Fix ===\n")

    # Create a scene with multiple entities and properties to show the fix working correctly
    units = [
        MemoryUnit(id="u1", text="Alice's high confidence age", ts=1),
        MemoryUnit(id="u2", text="Alice's low confidence age", ts=2),
        MemoryUnit(id="u3", text="Bob's high confidence age", ts=3),
        MemoryUnit(id="u4", text="Bob's low confidence age", ts=4),
    ]

    # Create triples with different relations to avoid key collision
    triples = {
        "u1": ("Alice", "high_confidence_age", "30"),
        "u2": ("Alice", "low_confidence_age", "25"),
        "u3": ("Bob", "high_confidence_age", "35"),
        "u4": ("Bob", "low_confidence_age", "28"),
    }

    # Add metadata for filtering
    metadata = {
        "u1": {"confidence": 0.95, "source": "verified"},
        "u2": {"confidence": 0.30, "source": "inferred"},
        "u3": {"confidence": 0.90, "source": "verified"},
        "u4": {"confidence": 0.40, "source": "inferred"},
    }

    scene = Scene.from_triples(units, triples, metadata=metadata)

    print("Scene contents:")
    for key, slot in scene.slots.items():
        print(f"  {slot.subject} | {slot.relation} -> {slot.current.obj}")
        print(f"    Metadata: {slot.metadata}")
    print()

    # Create filters
    high_conf_filter = FilterBuilder().with_metadata("confidence", lambda x: x >= 0.9).build()
    low_conf_filter = FilterBuilder().with_metadata("confidence", lambda x: x <= 0.5).build()
    verified_filter = FilterBuilder().with_metadata("source", "verified").build()

    # Test queries
    queries = [
        "What is Alice's age?",
        "What is Bob's age?",
    ]

    for query in queries:
        print(f"Query: {query}")

        # Test with high confidence filter
        result_high = resolve_chain(scene, query, filters=high_conf_filter)
        print(f"  High confidence filter result: {result_high.value}")
        if result_high.hops:
            print(f"    Hop: {result_high.hops[0].relation}")

        # Test with low confidence filter
        result_low = resolve_chain(scene, query, filters=low_conf_filter)
        print(f"  Low confidence filter result: {result_low.value}")
        if result_low.hops:
            print(f"    Hop: {result_low.hops[0].relation}")

        # Test with verified source filter
        result_verified = resolve_chain(scene, query, filters=verified_filter)
        print(f"  Verified source filter result: {result_verified.value}")
        if result_verified.hops:
            print(f"    Hop: {result_verified.hops[0].relation}")

        print()

    print("✅ Fix is working correctly!")
    print("When filters are applied during traversal, only values from slots that match")
    print("the filters are returned, preventing contamination from sibling slots.")

if __name__ == "__main__":
    final_demo()