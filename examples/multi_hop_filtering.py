"""Example demonstrating filtering during multi-hop traversal in scene memory."""

from scene_memory.scene.filter import FilterBuilder
from scene_memory.scene.scene import Scene
from scene_memory.types import MemoryUnit


def demonstrate_multi_hop_filtering():
    """Demonstrate how filtering during multi-hop traversal works."""
    print("=== Multi-Hop Traversal with Filtering Example ===\n")

    # Create a more complex scene with interconnected entities
    units = [
        MemoryUnit(id="u0", text="Charles Dickens' spouse", ts=1),
        MemoryUnit(id="u1", text="Charles Dickens born in Portsmouth", ts=2),
        MemoryUnit(id="u2", text="Charles Dickens friend", ts=3),
        MemoryUnit(id="u3", text="Portsmouth is in England", ts=4),
        MemoryUnit(id="u4", text="England is in Europe", ts=5)
    ]

    triples = {
        "u0": ("Charles Dickens", "spouse", "Catherine Dickens"),
        "u1": ("Charles Dickens", "born in city", "Portsmouth"),
        "u2": ("Charles Dickens", "friend", "John Smith"),
        "u3": ("Portsmouth", "country", "England"),
        "u4": ("England", "continent", "Europe")
    }

    # Add metadata for filtering during traversal
    metadata = {
        "u0": {"confidence": 0.95, "source": "biography", "type": "personal", "recency": 1},
        "u1": {"confidence": 0.90, "source": "biography", "type": "biographical", "recency": 2},
        "u2": {"confidence": 0.70, "source": "inference", "type": "personal", "recency": 3},
        "u3": {"confidence": 0.98, "source": "geography", "type": "geographical", "recency": 4},
        "u4": {"confidence": 0.99, "source": "geography", "type": "geographical", "recency": 5}
    }

    scene = Scene.from_triples(units, triples, metadata)

    print("Scene created with interconnected entities:")
    for key, slot in scene.slots.items():
        print(f"  {slot.subject} | {slot.relation} -> {slot.current.obj if slot.current else 'None'}")
        print(f"    Metadata: confidence={slot.metadata.get('confidence', 'N/A')}, "
              f"type={slot.metadata.get('type', 'N/A')}")

    # Demonstrate multi-hop traversal with filtering

    print("\n=== Multi-Hop Traversal Examples ===")

    # 1. Standard traversal without filters
    print("\n1. Standard traversal (no filters):")
    print("   Question: 'Where was Charles Dickens born?'")
    from scene_memory.scene.chain import resolve_chain
    result = resolve_chain(scene, "Where was Charles Dickens born?")
    if result.value:
        print(f"   Answer: {result.value}")
        print(f"   Hops: {len(result.hops)}")
        for i, hop in enumerate(result.hops):
            print(f"     Hop {i+1}: {hop.entity} -> {hop.relation} -> {hop.value}")
    else:
        print("   No answer found")

    # 2. Traversal with confidence filter
    print("\n2. Traversal with high confidence filter (>= 0.9):")
    print("   Question: 'Where was Charles Dickens born?'")
    high_conf_filters = FilterBuilder().with_metadata("confidence", lambda x: x >= 0.9).build()
    result = resolve_chain(scene, "Where was Charles Dickens born?", filters=high_conf_filters)
    if result.value:
        print(f"   Answer: {result.value}")
        print(f"   Hops: {len(result.hops)}")
        for i, hop in enumerate(result.hops):
            print(f"     Hop {i+1}: {hop.entity} -> {hop.relation} -> {hop.value}")
            slot_key = f"{hop.entity.lower()}|{hop.relation.replace(' ', '+')}"
            if slot_key in scene.slots:
                slot = scene.slots[slot_key]
                print(f"       Confidence: {slot.metadata.get('confidence', 'N/A')}")
    else:
        print("   No answer found with high confidence filter")

    # 3. Traversal with type filter
    print("\n3. Traversal with geographical filter:")
    print("   Question: 'Which continent is Portsmouth in?'")
    geo_filters = FilterBuilder().with_metadata("type", "geographical").build()
    result = resolve_chain(scene, "Which continent is Portsmouth in?", filters=geo_filters)
    if result.value:
        print(f"   Answer: {result.value}")
        print(f"   Hops: {len(result.hops)}")
        for i, hop in enumerate(result.hops):
            print(f"     Hop {i+1}: {hop.entity} -> {hop.relation} -> {hop.value}")
            slot_key = f"{hop.entity.lower()}|{hop.relation.replace(' ', '+')}"
            if slot_key in scene.slots:
                slot = scene.slots[slot_key]
                print(f"       Type: {slot.metadata.get('type', 'N/A')}")
    else:
        print("   No answer found with geographical filter")

    print("\n=== Benefits of Filtering During Traversal ===")
    print("1. Performance: Irrelevant paths are pruned early during traversal")
    print("2. Precision: Results are more relevant to the query context")
    print("3. Qdrant-like: Filters applied during graph traversal rather than post-processing")
    print("4. Compatible: Works with existing canonical slot resolution system")
    print("5. Flexible: Supports complex filter combinations (confidence, type, recency, etc.)")
    print("6. Scalable: As knowledge base grows, filtering becomes increasingly important")


if __name__ == "__main__":
    demonstrate_multi_hop_filtering()