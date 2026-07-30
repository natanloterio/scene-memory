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


def test_regrouping_also_changes_who_supersedes_whom():
    """The teeth behind the previous test. Grouping two statements together for
    DISPLAY while still computing liveness on the raw subject would report a
    moved-from address as still current — silent corruption, and it would
    falsify the reason this is a recomputed projection rather than maintained
    state."""
    statements = [_statement("Lisbon", subject="user"),
                  _statement("Porto", 10, subject="the user")]
    merged = project(statements, FUNCTIONAL,
                     group_key=lambda s: s.relation.strip().lower())
    group = next(iter(merged.values()))
    assert [s.object for s in group.current] == ["Porto"]
    assert [s.object for s in group.superseded] == ["Lisbon"]


def test_identifying_qualifiers_key_on_kind_not_just_value():
    """Keying on bare values lets place=Acme,role=Manager collide with
    place=Manager,role=Acme — two different facts superseding each other."""
    registry = RelationRegistry().with_spec(
        "salary_at", RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                                  identifying_qualifiers=frozenset({"place", "role"})))
    statements = [
        _statement("50k", relation="salary_at",
                   quals=(Qualifier("place", "Acme"), Qualifier("role", "Manager"))),
        _statement("60k", 10, relation="salary_at",
                   quals=(Qualifier("place", "Manager"), Qualifier("role", "Acme"))),
    ]
    group = next(iter(project(statements, registry).values()))
    assert sorted(s.object for s in group.current) == ["50k", "60k"]
    assert group.superseded == ()


def test_qualifier_kinds_are_matched_case_insensitively():
    """A capitalisation mismatch between the registered spec and the emitted
    kind silently evicted a live fact: the qualifier stopped counting as
    identifying, so two different employers collapsed into one bucket."""
    registry = RelationRegistry().with_spec(
        "salary_at", RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                                  identifying_qualifiers=frozenset({"place"})))
    for emitted in ("place", "Place", " place "):
        statements = [
            _statement("100k", relation="salary_at",
                       quals=(Qualifier(emitted, "Acme"),)),
            _statement("200k", 10, relation="salary_at",
                       quals=(Qualifier(emitted, "Globex"),)),
        ]
        group = next(iter(project(statements, registry).values()))
        assert sorted(s.object for s in group.current) == ["100k", "200k"], \
            f"kind {emitted!r} lost a live fact"


def test_a_spec_registered_with_a_capitalised_kind_also_matches():
    """The mirror case: normalising only the statement side would still break."""
    registry = RelationRegistry().with_spec(
        "salary_at", RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                                  identifying_qualifiers=frozenset({"Place"})))
    statements = [
        _statement("100k", relation="salary_at", quals=(Qualifier("place", "Acme"),)),
        _statement("200k", 10, relation="salary_at", quals=(Qualifier("place", "Globex"),)),
    ]
    group = next(iter(project(statements, registry).values()))
    assert sorted(s.object for s in group.current) == ["100k", "200k"]


def test_two_equal_but_distinct_statements_both_survive_grouping():
    """Statement is a frozen dataclass, so two separate assertions of one fact
    compare EQUAL. Partitioning by equality instead of identity would collapse
    them; this pins the invariant the _split comment describes."""
    first, second = _statement("Lisbon"), _statement("Lisbon")
    assert first == second and first is not second
    group = next(iter(project([first, second], FUNCTIONAL).values()))
    assert len(group.statements) == 2
    assert len(group.current) == 1
    assert len(group.superseded) == 1


def test_a_coarse_group_key_cannot_make_one_relation_supersede_another():
    """Merging two subjects for one relation is the point of a custom group_key.
    Letting two DIFFERENT relations evict each other is not: cardinality is per
    relation, so a bucket spanning relations is incoherent. Regression — an
    earlier fix threaded group_key into the key and made this possible."""
    registry = (RelationRegistry()
                .with_spec("lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
                .with_spec("works_as", RelationSpec(cardinality=Cardinality.FUNCTIONAL)))
    statements = [_statement("Lisbon", 0, relation="lives_in"),
                  _statement("Engineer", 10, relation="works_as")]
    group = next(iter(project(statements, registry,
                              group_key=lambda s: s.subject.strip().lower()).values()))
    assert sorted(s.object for s in group.current) == ["Engineer", "Lisbon"]
    assert group.superseded == ()


def test_an_exact_timestamp_tie_resolves_to_the_last_written():
    """Ties are possible at real granularity — two facts from one turn. The
    rule is last-written-wins; pin it so a future sort change cannot flip it."""
    first, second = _statement("Porto", 5), _statement("Faro", 5)
    group = next(iter(project([first, second], FUNCTIONAL).values()))
    assert [s.object for s in group.current] == ["Faro"]


def test_an_empty_log_projects_to_nothing():
    assert project([], FUNCTIONAL) == {}
