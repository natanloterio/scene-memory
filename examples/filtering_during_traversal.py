"""Example demonstrating filtering during traversal in scene memory."""

from scene_memory.scene.filter import FilterBuilder
from scene_memory.scene.scene import Scene
from scene_memory.types import MemoryUnit


def demonstrate_filtering():
    """Demonstrate how filtering during traversal works."""
    print("=== Filtering During Traversal Example ===\n")

    # Create a scene with sample data
    units = [
        MemoryUnit(id="u0", text="User mentioned spouse", ts=1),
        MemoryUnit(id="u1", text="User mentioned friend", ts=2),
        MemoryUnit(id="u2", text="User mentioned colleague", ts=3)
    ]

    triples = {
        "u0": ("user", "spouse", "Alice"),
        "u1": ("user", "friend", "Bob"),
        "u2": ("user", "colleague", "Charlie")
    }

    # Add metadata for filtering
    metadata = {
        "u0": {"confidence": 0.95, "source": "direct_statement", "type": "personal"},
        "u1": {"confidence": 0.85, "source": "inference", "type": "personal"},
        "u2": {"confidence": 0.75, "source": "inference", "type": "professional"}
    }

    scene = Scene.from_triples(units, triples, metadata)

    print("Scene created with 3 slots:")
    for key, slot in scene.slots.items():
        print(f"  {slot.relation}: confidence={slot.metadata.get('confidence', 'N/A')}, "
              f"type={slot.metadata.get('type', 'N/A')}")

    # Demonstrate different filtering approaches

    # 1. Filter by confidence
    print("\n1. Filtering by high confidence (>= 0.9):")
    high_conf_filters = FilterBuilder().with_metadata("confidence", lambda x: x >= 0.9).build()
    from scene_memory.scene.query import matching_slots
    high_conf_slots = matching_slots(scene, "relationship", filters=high_conf_filters)
    print(f"   Found {len(high_conf_slots)} high confidence slots")
    for slot in high_conf_slots:
        print(f"   - {slot.relation} (confidence: {slot.metadata['confidence']})")

    # 2. Filter by type
    print("\n2. Filtering by personal relationships:")
    personal_filters = FilterBuilder().with_metadata("type", "personal").build()
    personal_slots = matching_slots(scene, "relationship", filters=personal_filters)
    print(f"   Found {len(personal_slots)} personal relationship slots")
    for slot in personal_slots:
        print(f"   - {slot.relation} (type: {slot.metadata['type']})")

    # 3. Combined filters
    print("\n3. Filtering by high confidence AND personal type:")
    combined_filters = (
        FilterBuilder()
        .with_metadata("confidence", lambda x: x >= 0.9)
        .with_metadata("type", "personal")
        .build()
    )
    combined_slots = matching_slots(scene, "relationship", filters=combined_filters)
    print(f"   Found {len(combined_slots)} slots matching both criteria")
    for slot in combined_slots:
        print(f"   - {slot.relation} (confidence: {slot.metadata['confidence']}, "
              f"type: {slot.metadata['type']})")

    print("\n=== Benefits of Filtering During Traversal ===")
    print("1. Performance: Irrelevant slots are pruned early during traversal")
    print("2. Precision: Results are more relevant to the query context")
    print("3. Similar to Qdrant: Filters applied during graph traversal rather than post-processing")
    print("4. Compatible: Works with existing canonical slot resolution system")


if __name__ == "__main__":
    demonstrate_filtering()