"""Autoplay never carries queued keys into a fight."""
from __future__ import annotations


def test_keys_queued_before_a_fight_never_reach_it():
    """A light spell queues its member and spell after the C; a fight that
    starts on that step got them, opened the Cleric's spell menu, and
    waited forever (baseline 672848a: 24 of 92 seeds)."""
    import pygame

    from py_exodus.autoplay.controller import AutoPlayController

    class _Arena:
        is_finished = False

    class CombatScreen:  # the controller dispatches on the class name
        party = None
        arena = _Arena()
        auto_combat = True

    class _SM:
        current_screen = CombatScreen()
        autoplay_enabled = True
        autoplay_step_interval = 0.08

    ctrl = AutoPlayController(enabled=True, step_interval=0.08)
    ctrl._screen_name = "DungeonScreen"
    ctrl._queue_text("3d", enter=False)
    assert list(ctrl._key_queue) == [pygame.K_3, pygame.K_d]
    assert ctrl._step(_SM()) is None
    assert not ctrl._key_queue
