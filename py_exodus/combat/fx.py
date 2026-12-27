"""Combat feedback in LairWare's order: sound, missile, burst, sound.

Every blow and spell in a fight is a short timeline of steps, played in
game time by the combat screen (user ruling 2026-12-02, LairWare
UltimaSpellCombat.c):

- A member's swing (CombatAttack, 1276-1352): the slot's warble, then the
  missile for a missile weapon (Shoot, 708-731: the ball one square at a
  time, DrawMapPause each), then the ball on the target and $F7 while it
  shows (1342-1346), then the ball comes off and the damage lands.
- A bolt (Projectile, 456-473): the spell's sparkle and warble with the
  screen inverted (Flashriek, 543-574), the missile, then the burst and $F7
  on the monster struck, or FAILED!'s chirp when none is.
- A spell that strikes the whole field (BigDeath, 475-498; Necorp,
  500-521): the sparkle and warble, then a burst and $F7 on each monster
  struck, in turn; a monster the roll spares shows nothing.
- A monster's blow (afternext, 1196-1250): POISONED! or PILFERED!'s chirp
  first (Poison/Pilfer run before the blow, 1197-1201), the swoosh, then
  the ball on the member and $F7 while it shows.
- A monster's spell (monmagic, 1145-1153): the screen inverted under the
  monster-spell warble, then its blow as above with the magic ball.
- A monster's fire (monshoot, 1165-1194): the cannon sweep (played async,
  1166), the ball across the board, then the burst and $F7 on the member it
  reaches (c8777, 1226-1232).

The user's ruling adds one thing LairWare does not draw: a blow that
misses still shows its burst on the square it was aimed at (LairWare's
Missed() draws nothing); only the field spells burst on hits alone.

The sounds are this port's regenerated C64 effects; LairWare only fixes
their order and where the waits fall. Its sounds are synchronous, so a step
that plays one lasts as long as the sound; with sound off a burst shows for
ShowHit's 10 ticks (1462-1476) and the sounds take no time.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from py_exodus import audio as sfx

#: LairWare's clock: Mac ticks, 60 a second.
TICK = 1.0 / 60.0
#: DrawMapPause (UltimaMain.c:3559-3562): four ticks per missile square and
#: after each burst's sound.
MISSILE_STEP = 4 * TICK
BURST_PAUSE = 4 * TICK
#: ShowHit's flash with sound off (ThreadSleepTicks(10)).
SILENT_BURST = 10 * TICK
#: The inverted screen of a cast with sound off (InverseTiles twice; one
#: frame would not show, so the port's old 0.15 s flash stays).
SILENT_FLASH = 0.15

#: The ball a weapon or a monster's blow leaves (0x7A) and a spell's (0x78),
#: as this port's tiles.
FIRE_TILE = "fire"
MAGIC_TILE = "magic"


@dataclass
class FxStep:
    """One step of a combat timeline.

    ``kind``:
      - ``sound``: play ``sound``; with ``wait`` the step lasts as long as it
        (LairWare's synchronous PlaySoundFile), else it takes no time.
      - ``flash``: the board inverted while ``sound`` plays (Flashriek,
        monmagic's InverseTiles); ``share`` of it, when the sound runs on
        into the next step. ``pos`` (a moongate's) is the square the map
        shows centred on.
      - ``missile``: ``tile``'s ball one square of ``path`` at a time.
      - ``burst``: ``tile`` drawn on ``pos`` while ``sound`` plays (None for
        a miss), then DrawMapPause.
      - ``log``: ``text`` goes to the message log (no time).
    """

    kind: str
    sound: str | None = None
    wait: bool = True
    path: list[tuple[int, int]] = field(default_factory=list)
    pos: tuple[int, int] | None = None
    tile: str = FIRE_TILE
    text: str = ""
    #: The part of ``sound`` the step lasts (a flash).
    share: float = 1.0
    #: Whether the step starts ``sound``; False: it goes on under the sound
    #: the step before it started.
    starts: bool = True


def moongate_steps(gate: tuple[int, int], dest: tuple[int, int]) -> list[FxStep]:
    """Stepping into a moongate (LairWare HandleMoonStep, UltimaMisc.c:
    1587-1596; the C64's $778F): the map at the gate, inverted, under the
    first warble; then the map at the destination, inverted, under the
    second. The u3_moongate asset holds both warbles, the same $FD($C0,$20)
    twice with the inverts' gap between them (sound_effects.py),
    so each map shows for half of it, the halfway point in that gap."""
    half = 1 / 2
    return [
        FxStep("flash", sound=sfx.MOONGATE, pos=tuple(gate), share=half),
        FxStep("flash", sound=sfx.MOONGATE, pos=tuple(dest), share=half, starts=False),
    ]


def sound_step(name: str | None, wait: bool = True) -> list[FxStep]:
    return [FxStep("sound", sound=name, wait=wait)] if name else []


def attack_steps(slot: int, ares: Any, refused: bool = False, tile: str = FIRE_TILE) -> list[FxStep]:
    """A member's swing: warble, missile (a missile weapon), burst on the
    target with $F7 on a hit. A swing refused at Exodus is the warble alone
    (the warble comes before any check, CombatAttack 1294-1302)."""
    steps = sound_step(sfx.attack_sound(slot))
    if refused or ares is None:
        return steps
    path = list(getattr(ares, "projectile_path", None) or [])
    if path:
        steps.append(FxStep("missile", path=path, tile=tile))
    target = getattr(ares, "target_pos", None)
    if target is not None:
        steps.append(FxStep("burst", pos=tuple(target), tile=tile,
                            sound=sfx.HIT if getattr(ares, "hit", False) else None))
    return steps


def spell_steps(res: Any, spell: Any = None) -> list[FxStep]:
    """A member's cast: the cast sound(s) under the inverted board, then the
    bolt (missile, burst and $F7, or FAILED!), a burst and $F7 per monster a
    field spell strikes, or the cast's other sounds (FAILED!, M.P. TOO
    LOW!) in order. A cast refused before it ran has no flash."""
    from py_exodus.combat.magic import PROJECTILE_SPELLS

    sounds = sfx.spell_cast_sounds(res, spell)
    casts: list[str] = []
    for name in sounds:
        if not name.startswith("u3_spell_"):
            break
        casts.append(name)
    rest = sounds[len(casts):]
    if res is None or not casts:
        return [s for name in rest for s in sound_step(name)]
    steps = [FxStep("flash", sound=name) for name in casts]
    named = getattr(res, "spell", None) or spell
    if named in PROJECTILE_SPELLS and getattr(res, "executed", True) and getattr(res, "success", False):
        path = list(getattr(res, "projectile_path", None) or [])
        if path:
            steps.append(FxStep("missile", path=path, tile=MAGIC_TILE))
        target = getattr(res, "target_pos", None)
        if getattr(res, "hit", False) and target is not None:
            steps.append(FxStep("burst", pos=tuple(target), tile=MAGIC_TILE, sound=sfx.HIT))
        else:
            steps.extend(sound_step(sfx.FAIL))  # Projectile's Failed()
        return steps
    struck = list(getattr(res, "struck", None) or [])
    if struck:
        for pos in struck:
            steps.append(FxStep("burst", pos=tuple(pos), tile=MAGIC_TILE, sound=sfx.HIT))
        rest = [name for name in rest if name != sfx.HIT]
    for name in rest:
        steps.extend(sound_step(name))
    return steps


def monster_steps(result: Any) -> list[FxStep]:
    """One monster's turn (``MonsterTurnResult``): its lines, then its
    attack's sounds, missile and burst. A step forward has none."""
    kind = getattr(result, "fx", "") or ""
    if not kind:
        return []
    steps: list[FxStep] = []
    message = getattr(result, "message", "") or ""
    if message:
        steps.append(FxStep("log", text=message))
    ares = getattr(result, "attack_res", None)
    hit = bool(getattr(ares, "hit", False))
    target = getattr(result, "target_pos", None)
    if kind == "shoot":
        steps.extend(sound_step(sfx.CANNON, wait=False))  # PlaySoundFile(.., TRUE)
        path = list(getattr(result, "path", None) or [])
        if path:
            steps.append(FxStep("missile", path=path, tile=FIRE_TILE))
        if hit and target is not None:
            steps.append(FxStep("burst", pos=tuple(target), tile=FIRE_TILE, sound=sfx.HIT))
        return steps
    tile = FIRE_TILE
    if kind == "magic":
        steps.append(FxStep("flash", sound=sfx.MONSTER_SPELL))
        tile = MAGIC_TILE
    if ares is not None and (
        getattr(ares, "poisoned", False) or getattr(ares, "stolen_item", None)
    ):
        steps.extend(sound_step(sfx.FAIL))
    steps.extend(sound_step(sfx.SWOOSH))
    if target is not None:
        steps.append(FxStep("burst", pos=tuple(target), tile=tile, sound=sfx.HIT if hit else None))
    return steps


def waits_for_sound(screen: Any) -> bool:
    """Whether a screen's steps wait for their sounds (LairWare's
    synchronous PlaySoundFile): not without sound or with sound effects
    off, and never under autoplay, which never waits on a sound (user
    2026-12-02)."""
    from py_exodus.world import realtime

    audio = getattr(screen, "audio", None)
    if audio is None or not getattr(audio, "enabled", True):
        return False
    if not getattr(audio, "sfx_audible", True):
        return False
    return not realtime.autoplay_on(screen)


def autoplay_budget(screen: Any, fallback: float = 0.0) -> float | None:
    """Under autoplay a timeline squeezes into one autoplay step (its
    manager's ``autoplay_step_interval``, else ``fallback``); otherwise None,
    and it takes its own time."""
    from py_exodus.world import realtime

    if not realtime.autoplay_on(screen):
        return None
    step = getattr(getattr(screen, "manager", None), "autoplay_step_interval", None)
    return float(step) if step else float(fallback)


def sound_length_of(audio: Any, name: str) -> float:
    """Seconds sound ``name`` plays on ``audio`` (the take it has ready),
    else as sound effects go (sound_length)."""
    length_of = getattr(audio, "sfx_length", None)
    if callable(length_of):
        try:
            return float(length_of(name))
        except Exception:
            return 0.0
    return sfx.sound_length(name)


class FxTimeline:
    """Plays a list of ``FxStep`` in game time.

    ``sound_length(name)`` gives a sound's seconds; with ``sound_on`` False
    the sounds still play but take no time (no sound to wait for, or
    autoplay, which never waits on a sound). ``budget`` (seconds), when set,
    squeezes the whole timeline into that much game time (autoplay).
    """

    def __init__(
        self,
        steps: list[FxStep],
        sound_length: Callable[[str], float],
        sound_on: bool = True,
        budget: float | None = None,
    ) -> None:
        self.steps = list(steps)
        self._sound_length = sound_length
        self._sound_on = sound_on
        self._budget = budget
        self._raw = [self._duration(s, sound_length, sound_on) for s in self.steps]
        self._fit()
        self.index = -1
        self.elapsed = 0.0

    def _fit(self) -> None:
        total = sum(self._raw)
        budget = self._budget
        if budget is not None and total > budget:
            scale = max(0.0, budget) / total if total > 0 else 0.0
            self.durations = [d * scale for d in self._raw]
        else:
            self.durations = list(self._raw)

    def extend(self, steps: list[FxStep]) -> None:
        """Play ``steps`` after those already queued (another shot in the
        same turn); the budget, if any, still holds for the whole. Only a
        timeline still playing is extended (a finished one would never
        start the new steps)."""
        if not steps or self.done:
            return
        self.steps.extend(steps)
        self._raw.extend(self._duration(s, self._sound_length, self._sound_on) for s in steps)
        self._fit()

    @staticmethod
    def _duration(step: FxStep, sound_length: Callable[[str], float], sound_on: bool) -> float:
        length = sound_length(step.sound) if (sound_on and step.sound) else 0.0
        if step.kind == "sound":
            return length if step.wait else 0.0
        if step.kind == "flash":
            return length * step.share if sound_on else SILENT_FLASH
        if step.kind == "missile":
            return MISSILE_STEP * len(step.path)
        if step.kind == "burst":
            return (length if sound_on and step.sound else SILENT_BURST) + BURST_PAUSE
        return 0.0

    @property
    def done(self) -> bool:
        return self.index >= len(self.steps)

    @property
    def current(self) -> FxStep | None:
        if 0 <= self.index < len(self.steps):
            return self.steps[self.index]
        return None

    @property
    def total(self) -> float:
        return sum(self.durations)

    def progress(self) -> float:
        """How far into the current step (0..1)."""
        if self.current is None:
            return 1.0
        d = self.durations[self.index]
        return min(1.0, self.elapsed / d) if d > 0 else 1.0

    def start(self) -> tuple[list[FxStep], list[FxStep]]:
        """Begin: (steps finished, steps started) now: the first step, and
        any after it that take no time."""
        if self.index >= 0:
            return [], []
        self.index = 0
        started = [self.steps[0]] if self.steps else []
        finished: list[FxStep] = []
        started += self._roll(finished)
        return finished, started

    def advance(self, dt: float) -> tuple[list[FxStep], list[FxStep]]:
        """Run ``dt`` seconds: (steps finished, steps started)."""
        if self.index < 0:
            return self.start()
        if self.done:
            return [], []
        self.elapsed += dt
        finished: list[FxStep] = []
        started = self._roll(finished)
        return finished, started

    def _roll(self, finished: list[FxStep] | None = None) -> list[FxStep]:
        started: list[FxStep] = []
        while not self.done and self.elapsed >= self.durations[self.index] - 1e-9:
            self.elapsed = max(0.0, self.elapsed - self.durations[self.index])
            if finished is not None:
                finished.append(self.steps[self.index])
            self.index += 1
            if not self.done:
                started.append(self.steps[self.index])
        if self.done:
            self.elapsed = 0.0
        return started

    def skip(self) -> list[FxStep]:
        """End at once: the steps not yet started (the caller plays their
        sounds as one event and logs their lines)."""
        rest = self.steps[max(0, self.index + 1):] if self.index >= 0 else list(self.steps)
        self.index = len(self.steps)
        self.elapsed = 0.0
        return rest
