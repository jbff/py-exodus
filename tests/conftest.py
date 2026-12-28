"""Shared pytest fixtures for py-exodus test suite."""
import os

# No test is to be heard, or to touch the machine's sound system.
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["SDL_VIDEODRIVER"] = "dummy"  # no test opens a window on the screen of who runs it

import pytest
import pygame
from py_exodus.assets import AssetManager


@pytest.fixture(autouse=True)
def _saves_stay_in_the_test_dir(monkeypatch, tmp_path):
    """Saves go to ``saves/`` in the test's own temp folder, never the
    player's per-user save folder and never a folder another test left
    files in (the roster screen saves as soon as a character is made)."""
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


@pytest.fixture(autouse=True)
def _dungeon_random_is_put_back():
    """A batch run swaps ``world.dungeon.random`` for a proxy that seeds
    each dungeon from the global stream (batch._seed_dungeon_rngs) and
    leaves it there: put the module's own back, so no test's dice depend
    on which tests ran before it."""
    from py_exodus.world import dungeon

    real = dungeon.random
    yield
    dungeon.random = real


@pytest.fixture(scope="module")
def pygame_setup():
    """Ensure pygame is initialized once for test session."""
    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield
    pygame.quit()


@pytest.fixture
def asset_mgr():
    """Load AssetManager with standard assets."""
    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    return am


def play_out_ending(sm, key=pygame.K_SPACE):
    """Play the victory ending through to the title: the fourth card's
    flicker and the flashes run their time, ``key`` closes the victory page,
    the epilogue fades in, ``key`` again, and the fade out ends at the title."""
    scr = sm.current_screen
    for _ in range(1200):
        if sm.current_screen is not scr:
            return
        if scr.phase in ("page", "epilogue"):
            scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
        sm.update(1 / 60)
    raise AssertionError(f"the ending never finished (phase {scr.phase})")
