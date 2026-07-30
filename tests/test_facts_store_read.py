"""Reading: a budgeted recall for prompting, and two inspection views."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Cardinality, Statement, StructuredFacts, TextSpan  # noqa: E402
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402
from scene_memory.facts.store import FactStore  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
FUNCTIONAL = RelationRegistry().with_spec(
    "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))


def _statement(obj: str, minutes: int = 0, relation: str = "lives_in") -> Statement:
    return Statement(
        subject="user", relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"t{minutes}", start=0, end=len(obj), text=obj))


def _store(*statements: Statement) -> FactStore:
    store = FactStore(registry=FUNCTIONAL)
    for index, statement in enumerate(statements):
        store.write(StructuredFacts(id=f"s{index}", statements=(statement,),
                                    at=statement.observed_at))
    return store


def test_recall_fits_the_budget_and_reports_what_it_dropped():
    store = _store(*[_statement(f"item {n}", n, relation="owns") for n in range(20)])
    recollection = store.recall("item", budget_tokens=12)
    assert recollection.tokens <= 12
    assert recollection.dropped == 20 - len(recollection.statements)


def test_recall_prefers_statements_relevant_to_the_query():
    store = _store(_statement("a bicycle", 0, relation="owns"),
                   _statement("Lisbon", 1))
    assert "Lisbon" in store.recall("where does the user live", budget_tokens=50).text


def test_recall_on_an_empty_store_is_empty_not_an_error():
    recollection = FactStore(registry=FUNCTIONAL).recall("anything", budget_tokens=100)
    assert (recollection.text, recollection.statements, recollection.dropped) == ("", (), 0)


def test_recall_shows_only_live_values_of_a_functional_relation():
    """A superseded address must not be presented as current."""
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    text = store.recall("where does the user live", budget_tokens=100).text
    assert "Porto" in text
    assert "Lisbon" not in text


def test_history_returns_every_value_in_order():
    """The superseded value is still inspectable — kept, not deleted."""
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    assert [s.object for s in store.history("user", "lives_in")] == ["Lisbon", "Porto"]


def test_history_of_an_unknown_slot_is_empty():
    assert _store(_statement("Lisbon")).history("user", "eats") == ()


def test_changes_covers_exactly_the_writes_after_an_instant():
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    recent = store.changes(since=AT + timedelta(minutes=5))
    assert [w.source_id for w in recent] == ["s1"]


def test_changes_since_the_beginning_returns_every_write():
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    assert len(store.changes(since=AT - timedelta(minutes=1))) == 2


def test_a_custom_token_counter_is_honoured_by_recall():
    store = _store(_statement("Lisbon"))
    recollection = store.recall("live", budget_tokens=3, count_tokens=len)
    assert recollection.statements == ()
