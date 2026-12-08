"""The subgoal tracker reads the town rest decision without arming its
latch: a traced game plays as an untraced one."""
from __future__ import annotations

from types import SimpleNamespace

from py_exodus.autoplay.batch import build_party
from py_exodus.autoplay.controller import AutoPlayController


def _party(pct: int):
    party = build_party()
    for m in party.members:
        m.max_hp = 1000
        m.hp = 1000
    party.members[0].hp = pct * 10
    return party


def test_reading_the_town_rest_does_not_arm_it():
    ctrl = AutoPlayController(enabled=True)
    screen = SimpleNamespace()
    assert ctrl._town_heal_wanted(screen, _party(60))  # under 70%: a rest is due
    assert ctrl._town_heal_visit is None  # ...and the reader did not start it
    # So at 80% the party is not held in town until 85%.
    assert not ctrl._town_heal_due(screen, _party(80))


def test_the_reader_agrees_with_the_decision_once_a_rest_started():
    ctrl = AutoPlayController(enabled=True)
    screen = SimpleNamespace()
    assert ctrl._town_heal_due(screen, _party(60))
    assert ctrl._town_heal_wanted(screen, _party(80))  # resting on to 85%
    assert ctrl._town_heal_due(screen, _party(80))
    assert not ctrl._town_heal_wanted(screen, _party(90))


def test_the_tracker_calls_only_the_reader():
    from pathlib import Path

    import py_exodus.autoplay.subgoal as subgoal

    assert "_town_heal_due" not in Path(subgoal.__file__).read_text()
