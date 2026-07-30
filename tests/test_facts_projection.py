"""The derived view: grouping statements and deciding which are still live.

The projection is recomputed from the log, never maintained. That is what lets
grouping change without re-extracting anything — which matters because
canonicalisation is imperfect (7.4% near-duplicate pairs measured) and the
extraction cache is expensive and has no content hash.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Cardinality, Qualifier, Statement, TextSpan  # noqa: E402
from scene_memory.facts.projection import (  # noqa: E402
    default_group_key,
    project,
)
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
FUNCTIONAL = RelationRegistry().with_spec(
    "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))


def _statement(obj: str, minutes: int = 0, relation: str = "lives_in",
               subject: str = "user", quals: tuple = ()) -> Statement:
    return Statement(
        subject=subject, relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"t{minutes}", start=0, end=len(obj), text=obj),
        qualifiers=quals,
    )


def test_statements_about_one_thing_share_a_group():
    groups = project([_statement("Lisbon"), _statement("Porto", 10)], FUNCTIONAL)
    assert len(groups) == 1


def test_group_key_ignores_case_and_space():
    assert default_group_key(_statement("Lisbon", subject="  User ")) == \
           default_group_key(_statement("Lisbon", subject="user"))


def test_a_functional_relation_supersedes():
    """Moving house replaces the old address."""
    groups = project([_statement("Lisbon"), _statement("Porto", 10)], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert [s.object for s in group.current] == ["Porto"]
    assert [s.object for s in group.superseded] == ["Lisbon"]


def test_a_cumulative_relation_accumulates():
    """Two visits are two events, not a correction."""
    groups = project([_statement("MoMA", relation="visited"),
                      _statement("the Met", 10, relation="visited")], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert sorted(s.object for s in group.current) == ["MoMA", "the Met"]
    assert group.superseded == ()


def test_superseded_statements_are_kept_not_deleted():
    groups = project([_statement("Lisbon"), _statement("Porto", 10)], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert len(group.statements) == 2


def test_identifying_qualifiers_keep_functional_statements_apart():
    """Two employers, two salaries, neither overwriting the other."""
    registry = RelationRegistry().with_spec(
        "salary_at", RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                                  identifying_qualifiers=frozenset({"place"})))
    statements = [
        _statement("50k", relation="salary_at", quals=(Qualifier("place", "Acme"),)),
        _statement("60k", 10, relation="salary_at", quals=(Qualifier("place", "Globex"),)),
    ]
    group = next(iter(project(statements, registry).values()))
    assert sorted(s.object for s in group.current) == ["50k", "60k"]


def test_statements_are_ordered_by_observation_time():
    groups = project([_statement("Porto", 10), _statement("Lisbon", 0)], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert [s.object for s in group.statements] == ["Lisbon", "Porto"]


def test_a_custom_group_key_regroups_without_re_extraction():
    """Changing canonicalisation must be free — the whole point of a projection."""
    statements = [_statement("Lisbon", subject="user"),
                  _statement("Porto", 10, subject="the user")]
    assert len(project(statements, FUNCTIONAL)) == 2
    merged = project(statements, FUNCTIONAL,
                     group_key=lambda s: s.relation.strip().lower())
    assert len(merged) == 1


def test_an_empty_log_projects_to_nothing():
    assert project([], FUNCTIONAL) == {}
