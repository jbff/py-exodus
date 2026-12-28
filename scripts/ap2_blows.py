"""The blows of a fight, one by one, for ap2_batch.py's ``--blows``.

A ``blows`` line follows each ``fight`` line: ``foes``, each monster's name
and hit points as it was first seen, and ``rows``, each
[round, who, deed, whom, change, left]:

- ``who``: the member's place, 0 to 3; "f0", "f1"... a monster by its place
  in ``foes``; "time" for food, poison and the healing of a round gone by;
- ``deed``: a weapon's name for an attack, a spell's for a cast, else the
  action (move, pass, ready); a monster's melee, magic or shoot;
- ``whom``: who lost or gained hit points, None for a miss or a turn that
  touched nobody; ``change``: how many, as they stood before and after, so a
  blow that kills counts only what was left; ``left``: what it left them.

A spell on many is a row for each. A monster's steps are left out.
It reads hit points round the arena's own steps and changes nothing, so a
seed plays the same game with it or without."""
from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from typing import Any

from py_exodus.combat.arena import ActionType, CombatArena


class Blows:
    def __init__(self) -> None:
        self.rows: list[list] = []
        self._foes: list[tuple[Any, int]] = []  # held, so that none is taken for another

    def taken(self) -> dict:
        """The fight's blows, and a clean sheet for the next."""
        told = {"foes": [[m.name.lower(), hp] for m, hp in self._foes], "rows": self.rows}
        self.rows, self._foes = [], []
        return told

    def _foe(self, monster: Any) -> str:
        for n, (known, _) in enumerate(self._foes):
            if known is monster:
                return f"f{n}"
        self._foes.append((monster, monster.hp))
        return f"f{len(self._foes) - 1}"

    def _standing(self, arena: Any) -> list[tuple[Any, Any, int]]:
        members = [(i, m, 0 if m.is_disabled() else m.hp) for i, m in enumerate(arena.party.members)]
        return members + [(self._foe(m), m, m.hp) for m in arena.monsters]

    def _note(self, who: Any, round_: int, deed: str | None, before: list[tuple[Any, Any, int]]) -> None:
        changed = False
        for whom, one, hp in before:
            now = one.hp if isinstance(whom, str) else (0 if one.is_disabled() else one.hp)
            if now != hp:
                changed = True
                self.rows.append([round_, who, deed, whom, now - hp, now])
        if not changed and deed is not None:
            self.rows.append([round_, who, deed, None, 0, None])

    @contextlib.contextmanager
    def noted(self) -> Iterator[None]:
        """While it is open, each step of every arena is written down."""
        act, monster_acts, age = CombatArena.execute_player_action, CombatArena._execute_single_monster_ai, CombatArena._age_round

        def execute_player_action(arena: Any, member_idx: int, action: Any) -> Any:
            round_, before = arena.round_count, self._standing(arena)
            weapon = arena.party.members[member_idx].weapon.name.lower()
            told = act(arena, member_idx, action)
            self._note(member_idx, round_, _deed(told.action, weapon), before)
            return told

        def _execute_single_monster_ai(arena: Any, monster: Any) -> Any:
            round_, before = arena.round_count, self._standing(arena)
            told = monster_acts(arena, monster)
            self._note(self._foe(monster), round_, (told and told.fx) or None, before)
            return told

        def _age_round(arena: Any) -> None:
            round_, before = arena.round_count, self._standing(arena)
            age(arena)
            self._note("time", round_, None, before)

        steps: dict[str, Callable] = {f.__name__: f for f in (execute_player_action, _execute_single_monster_ai, _age_round)}
        for name, step in steps.items():
            setattr(CombatArena, name, step)
        try:
            yield
        finally:
            for name, step in zip(steps, (act, monster_acts, age)):
                setattr(CombatArena, name, step)


def _deed(action: Any, weapon: str) -> str:
    if action.type == ActionType.ATTACK:
        return weapon
    if action.type == ActionType.CAST:
        return str(getattr(action.spell, "name", action.spell)).lower()
    return str(action.type.value).lower()
