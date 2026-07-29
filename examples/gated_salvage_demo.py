"""Demonstration of gated salvage functionality."""

from scene_memory.scene.gated_salvage import gated_salvage_session_facts, compose_gated_salvage
from scene_memory.scene.salvage import salvage_session_facts
from scene_memory.memory import MemoryUnit


def main():
    """Run gated salvage demonstration."""
    print("=== Gated Salvage Demonstration ===\n")

    # Create sample memory units with proper format
    unit1 = MemoryUnit(
        id="session_1_turn_1",
        session_id="session_1",
        ts=1,
        text="""user: Alice works at Google. She is a software engineer.
user: Alice mentioned she likes working in Mountain View.
assistant: That's interesting. Google is headquartered there."""
    )

    unit2 = MemoryUnit(
        id="session_1_turn_2",
        session_id="session_1",
        ts=2,
        text="""user: Bob is Alice's colleague at Google. He works in the same team.
user: Bob and Alice often have lunch together at the Google campus.
assistant: It sounds like they have a good working relationship."""
    )

    unit3 = MemoryUnit(
        id="session_2_turn_1",
        session_id="session_2",
        ts=3,
        text="""user: Alice moved to Microsoft. She now works as a senior engineer there.
user: Alice says Microsoft has a great work-life balance.
assistant: That's a big change from Google."""
    )

    units = [unit1, unit2, unit3]

    # Show the units
    print("Memory units:")
    for unit in units:
        print(f"  {unit.id}:")
        print(f"    {unit.text}")
    print()

    # Standard salvage (no context awareness)
    print("=== Standard Salvage (no context awareness) ===")
    for unit in units:
        facts = salvage_session_facts(unit)
        if facts:
            print(f"Facts from {unit.id}:")
            for subject, relation, obj in facts:
                print(f"  {subject} | {relation} -> {obj}")
    print()

    # Gated salvage with query awareness
    print("=== Gated Salvage (context-aware) ===\n")

    # 1. Query about Alice's employment
    print("1. Query: 'Where does Alice work?'")
    for unit in units:
        facts = gated_salvage_session_facts(unit, "where does Alice work")
        if facts:
            print(f"  Relevant facts from {unit.id}:")
            for subject, relation, obj in facts:
                print(f"    {subject} | {relation} -> {obj}")
    print()

    # 2. Query about Alice's colleagues
    print("2. Query: 'Who are Alice's colleagues?'")
    for unit in units:
        facts = gated_salvage_session_facts(unit, "Alice colleagues")
        if facts:
            print(f"  Relevant facts from {unit.id}:")
            for subject, relation, obj in facts:
                print(f"    {subject} | {relation} -> {obj}")
    print()

    # 3. Query about Microsoft
    print("3. Query: 'Tell me about Microsoft'")
    for unit in units:
        facts = gated_salvage_session_facts(unit, "Microsoft")
        if facts:
            print(f"  Relevant facts from {unit.id}:")
            for subject, relation, obj in facts:
                print(f"    {subject} | {relation} -> {obj}")
    print()

    # 4. Compose standard and gated salvage
    print("4. Compose standard + gated salvage for query 'Alice work':")
    # First get standard facts
    standard_facts = {unit.id: salvage_session_facts(unit) for unit in units}

    # Then compose with gated salvage
    composed = compose_gated_salvage(units, standard_facts, "Alice work")

    for unit_id, facts in composed.items():
        if facts:
            print(f"  Combined facts for {unit_id}:")
            for subject, relation, obj in facts:
                print(f"    {subject} | {relation} -> {obj}")
    print()

    print("=== Benefits of Gated Salvage ===")
    print("1. Context Awareness: Only retrieves facts relevant to the query context")
    print("2. Reduced Noise: Filters out irrelevant mentions that standard salvage would include")
    print("3. Semantic Relevance: Considers both direct query matching and contextual relevance")
    print("4. Flexible Composition: Can be combined with standard salvage for comprehensive retrieval")
    print("5. Improved Precision: Higher precision in fact retrieval compared to standard salvage")
    print("6. Better Recall: Recovers facts that standard extraction might miss")
    print("7. Session Context: Maintains session information for auditability")


if __name__ == "__main__":
    main()