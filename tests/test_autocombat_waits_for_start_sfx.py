"""Tab auto-combat waits for the opening warbles when the player is watching;
Full Autoplay does not (user 2026-12-02: the start sound was cut off)."""
from __future__ import annotations

from types import SimpleNamespace

from tests.test_combat_autoexit import _fight
from tests.test_game_loop import sample_party  # noqa: F401  (fixture)


class _Audio:
    def __init__(self):
        self.busy = True
        self.played = []

    def play_sfx(self, name, volume=None):
        self.played.append(name)
        return True

    def sfx_busy(self):
        return self.busy

    def __getattr__(self, name):  # songs, stop_music, etc.
        return lambda *a, **k: None


def _armed(asset_mgr, party, autoplay):
    sm, ow, combat = _fight(asset_mgr, party)
    combat.audio = _Audio()
    combat._combat_start_played = False
    combat.on_enter()
    combat.auto_combat = True
    combat._auto_combat_timer = 0.0
    sm.autoplay_enabled = autoplay
    acted = []
    combat._execute_action = lambda action: acted.append(action)
    return combat, acted


def test_waits_while_the_start_sound_plays(pygame_setup, asset_mgr, sample_party):
    combat, acted = _armed(asset_mgr, sample_party, autoplay=False)
    assert combat._await_start_sfx
    for _ in range(5):
        combat.update(0.1)
    assert acted == []
    combat.audio.busy = False
    combat.update(0.1)
    assert acted


def test_full_autoplay_does_not_wait(pygame_setup, asset_mgr, sample_party):
    combat, acted = _armed(asset_mgr, sample_party, autoplay=True)
    combat.update(0.1)
    assert not combat._await_start_sfx
