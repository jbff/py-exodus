"""LairWare's opening (UltimaMain.c Intro/Demo): the intro, then the View,
then the main menu; "Return to the View" from the menu; skipped in headless
and autoplay runs."""
from __future__ import annotations

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.screens import intro as intro_mod
from py_exodus.screens.intro import IntroScreen, fight_frames, load_intro_data, signature_points
from py_exodus.screens.start import StartScreen
from py_exodus.state_machine import StateMachine


@pytest.fixture
def am():
    pygame.init()
    a = AssetManager(assets_dir="assets")
    a.load_tiles()
    a.load_definitions()
    return a


def _key(scr, key=pygame.K_SPACE):
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=" "))


def test_the_demo_and_signature_data_came_out_of_the_rsrc(am):
    data = load_intro_data(am)
    assert len(data["DEMO"]) == 1280 and len(data["SGNT"]) == 385
    assert data["SGNT"][-1] == 0xFF or 0xFF in data["SGNT"]


def test_signature_ends_at_ff_and_stays_on_screen(am):
    passes = signature_points(load_intro_data(am)["SGNT"])
    assert len(passes) > 100
    xs = [x for p in passes for x, _ in p]
    ys = [y for p in passes for _, y in p]
    # PlotSig adds (244, 253): the strokes land right of "by" (UltimaGraphics.c:1209)
    assert -244 < min(xs) and max(xs) < 640 - 244 and -253 < min(ys) and max(ys) < 384 - 253


def test_fight_scene_frame_order():
    frames = fight_frames()
    assert frames[0] == (1, -25) and frames[1] == (2, -23) and frames[2] == (3, -21)
    assert len(frames) == 25 + 25 + 18 + 4 and frames[-1][1] == 10


def test_a_key_skips_the_intro_to_the_view_and_another_leaves(am):
    sm = StateMachine(asset_mgr=am, audio=None)
    start = sm.current_screen
    scr = IntroScreen(asset_mgr=am)
    sm.push_screen(scr)
    surf = pygame.Surface((960, 600))
    scr.render(surf)
    scr.update(0.5)
    _key(scr)
    assert scr.in_view and sm.current_screen is scr
    scr.render(surf)
    for _ in range(120):
        scr.update(1 / 60)
    assert scr.demo_ptr > 0  # the script is playing
    _key(scr)
    assert sm.current_screen is start


def test_the_view_plays_the_demo_script(am):
    scr = IntroScreen(asset_mgr=am, view_only=True)
    scr.render(pygame.Surface((960, 600)))
    before = list(scr.tiles)
    for _ in range(60 * 20):
        scr.update(1 / 60)
    assert scr.tiles != before and scr.anim > 0


def test_autoplay_never_waits_on_the_intro(am):
    sm = StateMachine(asset_mgr=am, audio=None)
    start = sm.current_screen
    sm.push_screen(IntroScreen(asset_mgr=am))
    sm.autoplay_enabled = True
    sm.current_screen.update(0.1)
    assert sm.current_screen is start


def test_main_menu_returns_to_the_view(am):
    sm = StateMachine(asset_mgr=am, audio=None)
    start = sm.current_screen
    assert isinstance(start, StartScreen)
    assert "Return to the View" in [label for label, _ in start.options]
    _key(start, pygame.K_r)
    assert isinstance(sm.current_screen, IntroScreen) and sm.current_screen.in_view


def test_headless_runs_skip_the_intro():
    from py_exodus.__main__ import GameApp

    app = GameApp(assets_dir="assets", headless=True, sound_enabled=False)
    assert not isinstance(app.state_machine.current_screen, IntroScreen)
    assert intro_mod.VIEW_SONGS


# --- Sound and pace of the opening (user 2026-11-23) --------------------------


class FakeAudio:
    """Records what plays; a track 'plays' until stop_music or until the
    test says it ended."""

    enabled = True

    def __init__(self):
        self.log: list[tuple[str, str]] = []
        self.current: str | None = None

    def play_music(self, name, loops=-1, volume=None):
        self.log.append(("music", name))
        self.current = name
        return True

    def stop_music(self):
        self.log.append(("stop", ""))
        self.current = None

    def music_busy(self) -> bool:
        return self.current is not None

    def play_sfx(self, name, volume=None):
        self.log.append(("sfx", name))
        return True

    def play_samples(self, name, samples, volume=None):
        self.log.append(("sfx", name))
        self.samples = getattr(self, "samples", {})
        self.samples[name] = samples
        return True


def _run(scr, seconds):
    for _ in range(round(seconds * 60)):
        scr.update(1 / 60)


def test_main_menu_plays_no_crackle(am):
    """The crackle looped forever on the main menu (play_music's default
    loops=-1) and, still playing, kept the View's songs from starting."""
    audio = FakeAudio()
    sm = StateMachine(asset_mgr=am, audio=audio)
    assert isinstance(sm.current_screen, StartScreen)
    assert not audio.music_busy()


def test_the_intro_plays_the_originals_title_sounds(am):
    """User ruling 2026-12-01: the original's title sounds. Each dissolve
    plays the C64's dissolve sound once, from its first pass (not a click
    per pass, which the one-sound-at-a-time rule thinned to a stutter),
    and the static burst ($8575) is the dragon zapping the party at the end
    of the duel (user 2026-12-02), not a sound between the two pictures;
    nothing else sounds and no music plays before the View."""
    from py_exodus import audio as sfx

    audio = FakeAudio()
    scr = IntroScreen(asset_mgr=am, audio=audio)
    scr.on_enter()
    scr.render(pygame.Surface((960, 600)))
    frames: dict[str, int] = {}
    for frame in range(40 * 60):  # both dissolves, the signature, the duel, the breath
        scr.update(1 / 60)
        for _, name in audio.log:
            frames.setdefault(name, frame)
    assert not scr.in_view
    names = [name for kind, name in audio.log]
    assert {kind for kind, _ in audio.log} == {"sfx"}
    assert names == [sfx.INTRO_DISSOLVE_1, sfx.INTRO_DISSOLVE_2, sfx.INTRO_STATIC]
    # The static comes with the breath, after the second picture is done.
    gap = (frames[sfx.INTRO_STATIC] - frames[sfx.INTRO_DISSOLVE_2]) / 60
    assert gap > sum(scr._plans[intro_mod.ULTIMA_ART].seconds)


@pytest.mark.parametrize("art, sound", [(intro_mod.TITLE_ART, "u3_intro_dissolve1"),
                                        (intro_mod.ULTIMA_ART, "u3_intro_dissolve2")])
def test_each_dissolve_draws_and_clicks_from_one_roll(am, art, sound):
    """The C64's dissolve (title_dissolve) on our own art: each pass lasts
    the cycles its strips cost, and the sound played is the render of that
    same roll's clicks, so picture and sound end together."""
    from py_exodus.speaker import CLOCK_HZ, SAMPLE_RATE, TAIL_S

    audio = FakeAudio()
    scr = IntroScreen(asset_mgr=am, audio=audio)
    scr.render(pygame.Surface((960, 600)))
    scr._roll_dissolves()
    scr._sound_thread.join()  # on a busy machine it takes longer than the dissolve waits, which is then silent
    d = scr._plans[art]
    waits = list(scr._dissolve(art, scr._rect(5, 1, 30, 9)))
    assert len(waits) == len(d.passes)
    assert sum(waits) * intro_mod.TICK == pytest.approx(d.length / CLOCK_HZ)
    assert audio.log == [("sfx", sound)]
    seconds = len(audio.samples[sound]) / SAMPLE_RATE
    assert seconds == pytest.approx(d.length / CLOCK_HZ + TAIL_S, abs=0.001)


def test_every_showing_rolls_fresh_dice(am):
    a = IntroScreen(asset_mgr=am, audio=None)
    b = IntroScreen(asset_mgr=am, audio=None)
    a._roll_dissolves()
    b._roll_dissolves()
    assert a._plans[intro_mod.TITLE_ART].flips != b._plans[intro_mod.TITLE_ART].flips


def test_the_intro_is_silent_with_sound_off(am):
    audio = FakeAudio()
    audio.enabled = False
    scr = IntroScreen(asset_mgr=am, audio=audio)
    scr.on_enter()
    scr.render(pygame.Surface((960, 600)))
    _run(scr, 40.0)
    assert audio.log == []


def test_the_view_is_a_jukebox(am):
    """The C64 title's jukebox (LairWare's DemoUpdate): one song after
    another, in the C64's order, each played once (loops=0) and the next
    started when it ends. An audio without songs plays the MIDI tracks by
    name."""
    from py_exodus.audio import LW_SONGS, TITLE_SONGS

    assert intro_mod.VIEW_SONGS == TITLE_SONGS
    audio = FakeAudio()
    scr = IntroScreen(asset_mgr=am, audio=audio, view_only=True)
    scr.render(pygame.Surface((960, 600)))
    _run(scr, 1.0)
    first, second = (LW_SONGS[n] for n in intro_mod.VIEW_SONGS[:2])
    assert audio.current == first
    _run(scr, 1.0)
    assert [e for e in audio.log if e[0] == "music"] == [("music", first)]
    audio.current = None  # the song ends
    _run(scr, 0.5)
    assert audio.current == second


def test_the_view_animates_tiles_at_the_game_pace(am):
    """Tiles changed frame every DrawDemo (4 ticks, 15 per second): the
    daemons flapped like they were about to fly off. The View now steps
    tile frames every 0.2 s, as the town and overworld do."""
    scr = IntroScreen(asset_mgr=am, view_only=True)
    scr.render(pygame.Surface((960, 600)))
    _run(scr, 0.25)
    start = scr.anim
    _run(scr, 2.0)
    assert 9 <= scr.anim - start <= 11  # 5 frames per second


def test_main_menu_credits_name_py_exodus():
    assert any("py-exodus © 2026" in line for line in StartScreen.CREDITS)


# --- The duel strip and stalactites: own art (user 2026-11-23) ----------------


def test_the_duel_is_built_from_the_tile_set():
    """Shapes 1-3: the four classes and the dragon, alternating frames;
    4: the breath covers the whole party; 5: the dragon over the embers."""
    s1, s2 = intro_mod.duel_sprites(1), intro_mod.duel_sprites(2)
    assert [n for n, *_ in s1] == ["cleric", "wizard", "fighter", "thief", "dragon"]
    assert {f for _, f, *_ in s1} == {0} and {f for _, f, *_ in s2} == {1}
    assert [n for n, *_ in intro_mod.duel_sprites(4)] == ["dragon"]
    (_, x, _, w, _, embers), = intro_mod.duel_flames(4)
    assert not embers and x <= intro_mod.DUEL_PARTY_X[0]
    assert x + 2 * w >= intro_mod.DUEL_PARTY_X[-1] + intro_mod.DUEL_TILE  # covers the thief
    assert len(intro_mod.duel_flames(5)) == 4 and all(e[-1] for e in intro_mod.duel_flames(5))
    # no flame while they fight: it flickered at the dragon's feet
    assert intro_mod.duel_flames(1) == intro_mod.duel_flames(2) == intro_mod.duel_flames(3) == []


def test_flames_are_blocky_ega_colours():
    surf = intro_mod.flame_pixels(4, 20, 16, embers=False)
    colours = {tuple(surf.get_at((x, y))) for x in range(20) for y in range(16)}
    opaque = {c[:3] for c in colours if c[3]}
    assert opaque and opaque <= set(intro_mod._FLAME)


@pytest.mark.parametrize("shape", [4, 5])
def test_the_fire_and_ashes_are_white_with_the_c64_tiles_only(am, shape):
    """The C64 figures are solid white, so the breath and the embers are too;
    the EGA set keeps its fire colours (user 2026-12-22)."""
    reds = {}
    for tiles in ("c64", "ega"):
        am.set_tileset(tiles)
        scr = IntroScreen(asset_mgr=am)
        scr.render(pygame.Surface((960, 600)))
        scr._fighters(shape, 0)
        r = scr._rect(12, 21.2, 23, 23)  # the party's ground, left of the dragon
        seen = {tuple(scr.canvas.get_at((x, y)))[:3] for x in range(r.left, r.right)
                for y in range(r.top, r.bottom)}
        reds[tiles] = seen & {*intro_mod._EMBER, *intro_mod._FLAME[:-1]}
        if tiles == "c64":
            assert (255, 255, 255) in seen
    assert not reds["c64"] and reds["ega"]


def test_the_intro_draws_the_duel_and_stalactites(am):
    """The whole intro runs to the waiting PRESS SPACE on our own art (no
    LairWare stalactite or duel pictures)."""
    scr = IntroScreen(asset_mgr=am)
    surf = pygame.Surface((960, 600))
    scr.render(surf)
    _run(scr, 30)
    assert not scr.in_view
    canvas = scr.canvas
    band = scr._rect(10, 21.2, 30, 23)
    colours = {tuple(canvas.get_at((x, y)))[:3] for x in range(band.left, band.right, 3)
               for y in range(band.top, band.bottom, 3)}
    assert len(colours) > 3  # the dragon (and embers) are on screen
    assert not (am.resolve_path("graphics", "lairware", "intro", "opening_anim_1.png")).exists()


def test_the_moving_party_leaves_no_trail(am):
    """The strip's top edge overlaps the stalactites' rect by a few pixels;
    clearing only below the stalactites left the heads' top rows behind as
    the party moved (user 2026-11-23: a multicoloured line over their
    heads). After the whole fight the strip matches a fresh draw of the
    last frame."""
    played = IntroScreen(asset_mgr=am)
    fresh = IntroScreen(asset_mgr=am)
    for scr in (played, fresh):
        scr.render(pygame.Surface((960, 600)))
        scr.canvas.fill((0, 0, 0))
        scr._draw(intro_mod.STALACTITES_ART, scr._rect(1, 19, 39, 21.125))
    for shape, x in fight_frames():
        played._fighters(shape, x)
    shape, x = fight_frames()[-1]
    fresh._fighters(shape, x)
    band = played._rect(0, 19, 40, 23.5)
    for y in range(band.top, band.bottom):
        for x in range(0, 960, 1):
            assert played.canvas.get_at((x, y)) == fresh.canvas.get_at((x, y)), (x, y)


@pytest.mark.parametrize("value, name", [(122, "fire"), (120, "magic")])
def test_the_views_attack_tiles_are_the_sets_burst_tiles(am, value, name):
    """The View's attacks draw the chosen tile set's own burst tile, as
    combat does (user 2026-12-02: it drew the fancier hit orb instead)."""
    scr = IntroScreen(asset_mgr=am, view_only=True)
    scr.render(pygame.Surface((960, 600)))
    scr.tiles[0] = value
    scr.background[0] = value
    scr._draw_demo()
    r = scr._rect(1, 11, 3, 13)
    want = pygame.transform.scale(am.overlay_sprite(name, scr.anim), r.size)
    for x in range(0, r.width, 3):
        for y in range(0, r.height, 3):
            assert scr.canvas.get_at((r.x + x, r.y + y)) == want.get_at((x, y)), (x, y)
