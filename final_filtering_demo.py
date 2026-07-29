#!/usr/bin/env python3
"""Final demonstration of filtering during traversal capability."""

import sys
from pathlib import Path
import numpy as np

# Add project root to path
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

from scene_memory.scene.scene import Scene
from scene_memory.scene.chain import resolve_chain
from scene_memory.scene.spatial_index import SpatialIndex
from scene_memory.types import MemoryUnit

def demo_filtering_during_traversal():
    """Demonstrate Qdrant-like filtering during graph traversal."""
    print("Filtering During Traversal Demonstration")
    print("=" * 45)
    print()

    # Create facts with metadata for filtering
    units = [
        MemoryUnit(id="u1", text="Product A price $100", ts=1),
        MemoryUnit(id="u2", text="Product A category electronics", ts=2),
        MemoryUnit(id="u3", text="Product A rating 4.5", ts=3),
        MemoryUnit(id="u4", text="Product B price $50", ts=4),
        MemoryUnit(id="u5", text="Product B category books", ts=5),
        MemoryUnit(id="u6", text="Product B rating 3.2", ts=6),
        MemoryUnit(id="u7", text="Product C price $200", ts=7),
        MemoryUnit(id="u8", text="Product C category electronics", ts=8),
        MemoryUnit(id="u9", text="Product C rating 4.8", ts=9),
    ]

    triples = {
        "u1": ("Product A", "price", "$100"),
        "u2": ("Product A", "category", "electronics"),
        "u3": ("Product A", "rating", "4.5"),
        "u4": ("Product B", "price", "$50"),
        "u5": ("Product B", "category", "books"),
        "u6": ("Product B", "rating", "3.2"),
        "u7": ("Product C", "price", "$200"),
        "u8": ("Product C", "category", "electronics"),
        "u9": ("Product C", "rating", "4.8"),
    }

    scene = Scene.from_triples(units, triples)

    # Add metadata to slots for filtering
    for slot in scene.slots.values():
        if slot.subject == "Product A":
            slot.metadata = {"category": "electronics", "price": 100, "rating": 4.5}
        elif slot.subject == "Product B":
            slot.metadata = {"category": "books", "price": 50, "rating": 3.2}
        elif slot.subject == "Product C":
            slot.metadata = {"category": "electronics", "price": 200, "rating": 4.8}

    # Create spatial index for enhanced traversal
    spatial_index = SpatialIndex()

    # Add some dummy vectors for demonstration
    # In practice, these would be meaningful embeddings
    np.random.seed(42)  # For reproducible results
    for key in scene.slots.keys():
        spatial_index.add_slot_vector(key, np.random.rand(128))

    print("Scene Memory with Product Information:")
    print("-" * 40)
    subjects = sorted(set(slot.subject for slot in scene.slots.values()))
    for subject in subjects:
        print(f"  {subject}:")
        for slot in scene.by_subject.get(subject, []):
            print(f"    {slot.relation} -> {slot.current.obj}")
            if slot.metadata:
                meta_str = ", ".join([f"{k}:{v}" for k, v in slot.metadata.items()])
                print(f"      metadata: {{{meta_str}}}")
    print()

    # Demonstrate filtering during traversal
    print("Filtering During Traversal Examples:")
    print("-" * 35)

    # Example 1: Filter by category during traversal
    print("1. Find electronics products:")
    filters = {"category": "electronics"}
    questions = [
        "Product A category what?",
        "Product C category what?",
    ]

    for question in questions:
        result = resolve_chain(scene, question, filters=filters, spatial_index=spatial_index)
        status = "✓" if result.value else "✗"
        print(f"  {status} {question}")
        if result.value:
            print(f"    Answer: {result.value}")
            if result.hops:
                hop = result.hops[0]
                print(f"    Traversal decision: {hop.decided_by}")
    print()

    # Example 2: Filter by price range during traversal
    print("2. Find products under $150:")
    # Custom filter function for price comparison
    price_filter = lambda price: price < 150
    filters = {"price": price_filter}
    questions = [
        "Product A price what?",
        "Product B price what?",
        "Product C price what?",
    ]

    for question in questions:
        result = resolve_chain(scene, question, filters=filters, spatial_index=spatial_index)
        status = "✓" if result.value else "✗"
        print(f"  {status} {question}")
        if result.value:
            print(f"    Answer: {result.value}")
            if result.hops:
                hop = result.hops[0]
                print(f"    Traversal decision: {hop.decided_by}")
    print()

    # Example 3: Combined filtering during traversal
    print("3. Find high-rated electronics:")
    filters = {"category": "electronics", "rating": lambda r: r > 4.0}
    questions = [
        "Product A rating what?",
        "Product C rating what?",
    ]

    for question in questions:
        result = resolve_chain(scene, question, filters=filters, spatial_index=spatial_index)
        status = "✓" if result.value else "✗"
        print(f"  {status} {question}")
        if result.value:
            print(f"    Answer: {result.value}")
            if result.hops:
                hop = result.hops[0]
                print(f"    Traversal decision: {hop.decided_by}")
    print()

    # Example 4: No filters vs. with filters
    print("4. Comparison: With vs. Without Filters:")
    question = "Product A price what?"

    # Without filters
    result_no_filter = resolve_chain(scene, question)
    print(f"  Without filters: {result_no_filter.value if result_no_filter.value else 'No answer'}")

    # With filters
    filters = {"category": "electronics"}
    result_with_filter = resolve_chain(scene, question, filters=filters, spatial_index=spatial_index)
    print(f"  With filters: {result_with_filter.value if result_with_filter.value else 'No answer'}")
    print()

    print("Key Insights:")
    print("-" * 13)
    print("✓ Filters applied DURING traversal prune irrelevant paths early")
    print("✓ Context-aware filtering improves retrieval relevance")
    print("✓ Metadata-based filtering enables sophisticated query constraints")
    print("✓ Similar to Qdrant's approach of filtering during graph traversal")
    print("✓ Spatial indexing enhances slot selection with contextual scoring")
    print()
    print("This demonstrates the core innovation: filtering during traversal")
    print("rather than pre-filtering or post-filtering approaches.")

if __name__ == "__main__":
    demo_filtering_during_traversal()