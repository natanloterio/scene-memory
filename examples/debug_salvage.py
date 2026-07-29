"""Debug script to understand salvage functionality."""

from scene_memory.scene.salvage import salvage_session_facts
from scene_memory.scene.gated_salvage import gated_salvage_session_facts
from scene_memory.memory import MemoryUnit


def main():
    """Debug salvage functionality."""
    print("=== Debug Salvage Functionality ===\n")

    # Create a simple memory unit with proper format
    unit = MemoryUnit(
        id="test_unit",
        session_id="test_session",
        ts=1,
        text="""user: Alice works at Google. Bob is Alice's colleague.
user: Alice moved to Microsoft last year.
assistant: I see you mentioned Alice works at different companies."""
    )

    print(f"Unit text:\n{unit.text}\n")

    # Try standard salvage
    print("1. Standard salvage:")
    try:
        facts = salvage_session_facts(unit)
        print(f"   Result: {facts}")
    except Exception as e:
        print(f"   Error: {e}")

    print()

    # Try gated salvage
    print("2. Gated salvage with query 'Alice work':")
    try:
        facts = gated_salvage_session_facts(unit, "Alice work")
        print(f"   Result: {facts}")
    except Exception as e:
        print(f"   Error: {e}")

    print()

    # Try gated salvage with different query
    print("3. Gated salvage with query 'Google':")
    try:
        facts = gated_salvage_session_facts(unit, "Google")
        print(f"   Result: {facts}")
    except Exception as e:
        print(f"   Error: {e}")

    print()

    # Let's check what _user_turns returns
    print("4. Checking _user_turns function:")
    try:
        from scene_memory.scene.salvage import _user_turns
        turns = list(_user_turns(unit.text))
        print(f"   User turns: {turns}")
    except Exception as e:
        print(f"   Error: {e}")

    print()

    # Let's also check what _named_spans finds
    print("5. Checking _named_spans function:")
    try:
        from scene_memory.scene.salvage import _named_spans
        if turns:
            sentence = turns[0].split('.')[0] + "."  # First sentence
            spans = list(_named_spans(sentence))
            print(f"   Named spans in '{sentence}': {spans}")
    except Exception as e:
        print(f"   Error: {e}")


if __name__ == "__main__":
    main()