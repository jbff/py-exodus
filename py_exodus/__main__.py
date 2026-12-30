"""CLI entrypoint and main application loop for py-exodus (Ultima III)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import pygame

from py_exodus.assets import AssetManager
from py_exodus.audio import DEFAULT_SOUNDTRACK, AudioManager, set_cue_sink
from py_exodus.ap2_controller import Ap2Controller
from py_exodus.autoplay import AutoPlayController
from py_exodus.autoplay.notetaker import NoteTaker
from py_exodus.constants import (
    BASE_HEIGHT,
    BASE_WIDTH,
    SCALE,
)
from py_exodus.state_machine import MODIFIER_KEYS, StateMachine


# The longest frame the game clocks may see. Wind, the whirlpool and the idle
# pass count game time (world/realtime.py), so a stalled frame would
# otherwise move the whirlpool many times or pass a turn at once. Headless
# batches step 1/60 s (autoplay/batch.py FRAME_DT) and never reach it.
MAX_FRAME_DT = 0.25


#: The autoplays to choose from (settings: ``autoplay_version``).
CONTROLLERS: dict[str, Any] = {"1.0": AutoPlayController, "2.0": Ap2Controller}

#: Screens where Tab/F2 set the next fight's auto-combat.
MAP_SCREENS = ("OverworldScreen", "TownScreen", "DungeonScreen")


class GameApp:
    """Main game application running the 60 FPS loop with integer 3x scaling."""

    def __init__(
        self,
        assets_dir: str | Path | None = None,
        scale: int = SCALE,
        headless: bool = False,
        sound_enabled: bool = True,
        autoplay: bool = False,
        seed: int | None = None,
        trace: bool = False,
        trace_dir: str | Path | None = None,
        tiles: str | None = None,
        music: str | None = None,
        dungeon: str | None = None,
        vignettes: str | None = None,
        font: str | None = None,
        stop_before_exodus: bool = False,
        discovery: bool = False,
        music_on: bool = True,
        sfx_on: bool = True,
        autoplay_version: str | None = None,
        **kwargs: Any,
    ) -> None:
        self.scale = scale
        self.width = BASE_WIDTH * scale
        self.height = BASE_HEIGHT * scale
        self.headless = headless
        self.running = False

        # Initialize pygame subsystems
        pygame.init()
        if not pygame.font.get_init():
            pygame.font.init()

        # Set up display surfaces
        self.internal_surface = pygame.Surface((BASE_WIDTH, BASE_HEIGHT))
        if not self.headless:
            try:
                # The castle of the desktop builds, not pygame's snake. A
                # picture that will not load leaves pygame's own icon.
                icon = AssetManager._resolve_assets_dir(assets_dir) / "graphics" / "icon.png"
                if icon.is_file():
                    pygame.display.set_icon(pygame.image.load(str(icon)))
            except Exception:
                pass
            try:
                self.display_surface = pygame.display.set_mode((self.width, self.height))
                pygame.display.set_caption("Ultima III: Exodus")
            except (pygame.error, Exception) as exc:
                print(f"No window could be opened ({exc}); running without one.", file=sys.stderr)
                self.headless = True
                self.display_surface = pygame.Surface((self.width, self.height))
        else:
            self.display_surface = pygame.Surface((self.width, self.height))

        # Assets and Audio
        # --dungeon: the dungeon screen's view (Stone or the C64 wireframe);
        # --vignettes: the event pictures (ours or the C64's tile scenes).
        # --font: the message panel's font (ours or the C64's).
        self.asset_mgr = AssetManager(
            assets_dir=assets_dir, tileset=tiles, dungeon_view=dungeon,
            vignettes=vignettes, font=font,
        )
        try:
            self.asset_mgr.load_tiles()
            self.asset_mgr.load_definitions()
        except Exception:
            from py_exodus.errors import report

            report("the game data could not be loaded:")

        sound_path = self.asset_mgr.assets_dir / "sound"
        # --music: the soundtrack the original's songs play from.
        self.audio = AudioManager(
            sound_dir=sound_path,
            enabled=sound_enabled,
            soundtrack=music or DEFAULT_SOUNDTRACK,
            sid_dir=self.asset_mgr.assets_dir / "music" / "sid",
        )
        # The Settings screen's Music and Sound effects (on/off).
        self.audio.music_on = music_on
        self.audio.sfx_on = sfx_on
        if not self.headless:
            self.audio.make_sounds()
        set_cue_sink(self.audio)  # the sound effects game logic cues

        # State machine
        self.state_machine = StateMachine(
            asset_mgr=self.asset_mgr,
            audio=self.audio,
        )

        # --trace (user 2026-12-15): record the game,
        # the player's keys and autoplay's alike, from the first action of
        # a game (a new one, Journey Onward, or turned on mid-game; a game
        # picked up mid-way opens with a "resumed" row). ``trace_dir``: the folder (None: the traces folder beside the
        # saves; --trace keeps its traces/ in the folder the game runs in).
        self._seed = seed
        self._trace_dir = trace_dir
        self.tracer: Any = None
        # Either autoplay sits behind the same controls (_settle_autoplay).
        if autoplay_version is not None:
            self.state_machine.autoplay_version = autoplay_version
        self._seated = self.state_machine.autoplay_version
        self.autoplay = CONTROLLERS[self._seated](enabled=autoplay)
        self.set_trace(trace)
        self.autoplay.stop_before_exodus = stop_before_exodus
        self.autoplay.discovery = discovery
        # The notebook (F5) is kept in every game, whoever plays.
        self.notes = NoteTaker()
        self.autoplay.notes = self.notes
        # The Settings screen turns recording on or off, and the Autoplay
        # screen starts a watched game, from here.
        self.state_machine.set_trace = self.set_trace
        self.state_machine.start_full_autoplay = self.start_full_autoplay
        self.state_machine.autoplay_controller = self.autoplay
        self.state_machine.autoplay_enabled = self.autoplay.enabled
        self.state_machine.autoplay_step_interval = self.autoplay.step_interval
        # Classic AutoSave writes the player's save: never when headless.
        self.state_machine.autosave_enabled = not self.headless
        self.clock = pygame.time.Clock()
        self._hangwatch: Any = None

        # LairWare MainLoop: Intro(), then the View, then the main menu.
        # Never in headless or autoplay runs.
        if not self.headless and not autoplay:
            try:
                from py_exodus.screens.intro import IntroScreen

                self.state_machine.push_screen(
                    IntroScreen(asset_mgr=self.asset_mgr, audio=self.audio)
                )
            except Exception:
                pass

    def run(self, max_frames: int | None = None) -> None:
        """Execute the main game loop at 60 FPS (closing the trace on exit or crash)."""
        try:
            self._run_loop(max_frames)
        except BaseException as exc:
            self._end_trace("CRASHED" if not isinstance(exc, KeyboardInterrupt) else "QUIT", exc)
            raise
        self._end_trace("QUIT")

    def start_full_autoplay(self) -> None:
        """Full Autoplay on, as F9 turns it on (the roster's quick
        starts)."""
        self._settle_autoplay()
        if not self.autoplay.enabled:
            self.autoplay.full_autoplay_key()
        elif self.autoplay.one_goal_mode:
            self.autoplay.full_autoplay_key()
        self._autoplay_changed()

    def _settle_autoplay(self) -> None:
        """Put the autoplay of the game in play behind the controls. A game
        goes by one for good from the first time it is on (user 2026-12-26)."""
        party = self.state_machine.game_party()
        version = self.state_machine.autoplay_for(party)
        if version != self._seated:
            self._seat(version)
        if party is not None and self.autoplay.enabled:
            party.autoplay_version = version

    def _seat(self, version: str) -> None:
        """What the player set (on or off, F8, the speed, the mode, the stop
        at the castle) goes over to the new one."""
        old = self.autoplay
        new = CONTROLLERS[version](enabled=old.enabled, step_interval=old.step_interval, tracer=old.tracer)
        for name in ("one_goal_mode", "stop_before_exodus", "discovery", "notes"):
            setattr(new, name, getattr(old, name))
        old.enabled = False
        old.update(0.0, self.state_machine)  # it lets go of the game's switches
        self.state_machine.autoplay_goal = None  # and has no more say in the panel's next goal
        self._seated, self.autoplay = version, new
        self.state_machine.autoplay_controller = new

    def _autoplay_changed(self) -> None:
        """After F9, F8 or a quick start: the state machine shows what
        the controller holds, and a game it now plays is its own. The trace
        notes each hand-over between the player and autoplay."""
        self._settle_autoplay()
        if self.tracer is not None:
            self.tracer.note("autoplay", {"on": bool(self.autoplay.enabled), "version": self._seated,
                                          "one_goal": bool(self.autoplay.one_goal_mode)})
        self.state_machine.autoplay_enabled = self.autoplay.enabled
        self.state_machine.autoplay_one_goal = self.autoplay.one_goal_mode

    def set_trace(self, on: bool) -> None:
        """Record the game from now on, or stop (the trace so far is
        closed and kept). On, the trace file opens at the game's next
        action, the player's or autoplay's."""
        if not on:
            if self.tracer is not None:
                self._end_trace("STOPPED")
                self.tracer = None
                self.autoplay.tracer = None
            return
        if self.tracer is not None:
            return
        from py_exodus.autoplay.tracer import RunTracer
        from py_exodus.paths import save_dir

        out = Path(self._trace_dir) if self._trace_dir is not None else save_dir() / "traces"
        self.tracer = RunTracer(seed=self._seed, out_dir=out)
        self.tracer.arm()
        self.autoplay.tracer = self.tracer

    def _trace_manual_key(self, event: Any) -> None:
        """A key the player pressed goes in the trace (src "M") with the
        state they saw, before the game acts on it."""
        if event.key in MODIFIER_KEYS:
            return
        self.tracer.record_manual(self.state_machine, event.key, getattr(event, "unicode", "") or "")

    def _end_trace(self, default: str, exc: BaseException | None = None) -> None:
        if self._hangwatch is not None:
            self._hangwatch.close()
            self._hangwatch = None
        if self.tracer is None or self.tracer.path is None:
            return
        # With Settings or the Book up it is the game's beneath.
        party = getattr(self.state_machine.current_screen, "party", None) or self.state_machine.game_party()
        outcome = default
        if party is not None and getattr(party, "exodus_defeated", 0) > 0:
            outcome = "WON"
        elif party is not None and getattr(party, "members", None) and party.is_party_dead():
            outcome = "WIPED"
        self.tracer.end(outcome, party=party, exc=exc if outcome == "CRASHED" else None)
        print(f"[py-exodus] trace written: {self.tracer.path}")

    def _run_loop(self, max_frames: int | None = None) -> None:
        self.running = True
        frame = 0

        while self.running:
            dt = min(self.clock.tick(60) / 1000.0, MAX_FRAME_DT)

            # 1. Input Event Handling
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    break
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_F9, pygame.K_F8):
                        # F9 Full Autoplay (on/off; in one-goal mode it goes
                        # on as Full Autoplay); F8 autoplay until the next
                        # main goal (F8 again: off).
                        self._settle_autoplay()
                        if event.key == pygame.K_F9:
                            self.autoplay.full_autoplay_key()
                        else:
                            self.autoplay.one_goal_key(self.state_machine)
                        self._autoplay_changed()
                        continue
                    if (
                        event.key in (pygame.K_TAB, pygame.K_F2)
                        and not self.autoplay.enabled
                        and type(self.state_machine.current_screen).__name__ in MAP_SCREENS
                    ):
                        # Outside a fight Tab/F2 set the auto-combat the next
                        # fight starts with (the panel shows it).
                        sm = self.state_machine
                        sm.auto_combat_enabled = not sm.auto_combat_enabled
                        log = getattr(sm.current_screen, "text_log", None)
                        if log is not None:
                            log.add_message(
                                "Auto-combat ON." if sm.auto_combat_enabled else "Auto-combat OFF."
                            )
                        continue
                    # By the character too: on AltGr layouts (German, Nordic,
                    # French...) the brackets have another key's code.
                    typed = getattr(event, "unicode", "")
                    if self.autoplay.enabled and (event.key == pygame.K_LEFTBRACKET or typed == "["):
                        self.autoplay.adjust_speed(faster=False)
                        continue
                    if self.autoplay.enabled and (event.key == pygame.K_RIGHTBRACKET or typed == "]"):
                        self.autoplay.adjust_speed(faster=True)
                        continue
                if event.type == pygame.KEYDOWN and self.tracer is not None:
                    self._trace_manual_key(event)
                self.state_machine.handle_event(event)

            if not self.running:
                break

            # 2. Logic Update
            self._settle_autoplay()
            self.autoplay.update(dt, self.state_machine)
            self.state_machine.update(dt)
            self.notes.watch_map(self.state_machine.current_screen)
            finding_out = self.autoplay.enabled and self.autoplay.discovery
            if self._seated != "1.0" or not finding_out:  # the old autoplay's discovery keeps the notebook itself
                self.notes.watch(self.state_machine.current_screen, quiet=self.autoplay.enabled and not finding_out)
            self.audio.update()  # the next queued sound effect

            # 3. Render directly onto display surface (or internal_surface if headless)
            render_surface = self.display_surface if not self.headless else self.internal_surface
            self.state_machine.render(render_surface)
            from py_exodus.ui.notebook import draw_toast

            draw_toast(render_surface, self.state_machine.current_screen)

            if not self.headless:
                pygame.display.flip()

            if self.tracer is not None and self.tracer.enabled and self.tracer.path is not None:
                if self._hangwatch is None:
                    from py_exodus.hangwatch import HangWatch

                    self._hangwatch = HangWatch(self.tracer.path.parent)
                self._hangwatch.beat()

            frame += 1
            if max_frames is not None and frame >= max_frames:
                break

    def stop(self) -> None:
        """Signal the game loop to terminate cleanly."""
        self.running = False

    def cleanup(self) -> None:
        """Cleanly tear down audio and pygame resources."""
        self.running = False
        if self.audio is not None:
            self.audio.stop_music()
        pygame.quit()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags.

    The cheats need no flag: they are in Settings, F10 in the game (user
    2026-12-09: ``--debug`` removed; see ``py_exodus.debug``).
    """
    parser = argparse.ArgumentParser(
        prog="py-exodus",
        description="Ultima III: Exodus (python port)",
    )
    parser.add_argument(
        "--autoplay",
        action="store_true",
        help="Start in Full Autoplay (Watch Mode); F9 toggles at runtime "
        "(F8: autoplay until the next main goal).",
    )
    parser.add_argument(
        "--trace",
        action="store_const",
        const="on",
        default=None,
        help="Record the game, your keys and autoplay's, to "
        "traces/trace_<time>.jsonl.gz.",
    )
    parser.add_argument(
        "--trace-dir",
        metavar="DIR",
        default="traces",
        help="The folder --trace writes to (default: traces, where you run the game).",
    )
    parser.add_argument(
        "--tiles",
        metavar="NAME",
        default=None,
        help="Draw with a LairWare tile set ('--tiles list' shows the names).",
    )
    parser.add_argument(
        "--music",
        metavar="NAME",
        default=None,
        help="Play the MIDI soundtrack (midi, the default) or the C64's SID "
        "music (sid) ('--music list' shows the names).",
    )
    parser.add_argument(
        "--dungeon",
        metavar="NAME",
        default=None,
        help="The dungeon view: stone (the default) or the C64 original's "
        "wireframe (c64) ('--dungeon list' shows the names).",
    )
    parser.add_argument(
        "--vignettes",
        metavar="NAME",
        default=None,
        help="The fountain, rod, Time Lord and shrine pictures: ours (the "
        "default) or the C64 original's tile scenes (c64) ('--vignettes list' "
        "shows the names).",
    )
    parser.add_argument(
        "--font",
        metavar="NAME",
        default=None,
        help="The message panel's font: ours (barlow, the default) or the C64 "
        "original's 8x8 font (c64) ('--font list' shows the names).",
    )
    parser.add_argument(
        "--look",
        choices=("c64", "pyexodus", "custom"),
        default=None,
        help="The look and sound in one flag: the C64 original's (c64: --tiles "
        "c64 --music sid --dungeon c64 --vignettes c64 --font c64), py-exodus's "
        "own (pyexodus: ega, midi, stone, ours, barlow) or each as set on its "
        "own (custom). Any of the five given as well wins.",
    )
    parser.add_argument(
        "--c64",
        action="store_true",
        help="Short for --look c64.",
    )
    parser.add_argument(
        "--stop-before-exodus",
        action="store_const",
        const="on",
        default=None,
        help="Autoplay stops at the Castle of Death's gate, so you play the final "
        "fight and see the ending yourself (F9 resumes it).",
    )
    parser.add_argument(
        "--autoplay-mode",
        dest="autoplay_mode",
        choices=("walkthrough", "discovery"),
        default=None,
        help="Walkthrough: autoplay knows the whole game and goes the shortest "
        "way. Discovery: it knows only the map and the Book of Lore, talks to "
        "everyone, buys the clues and acts only on what it has been told. "
        "Settings: Autoplay.",
    )
    parser.add_argument(
        "--autoplay-version",
        dest="autoplay_version",
        choices=tuple(CONTROLLERS),
        default=None,
        help="Which autoplay plays: 2.0 (the default) or 1.0, the autoplay of "
        "py-exodus 1.0. A saved game keeps the one that first played it.",
    )
    parser.add_argument(
        "--switch-autoplay",
        action="store_true",
        help="For testing: a game one autoplay has played goes on with the one "
        "set (--autoplay-version), and is that one's from then on. What the "
        "first had found out by itself is not handed over.",
    )
    args = parser.parse_args(argv)
    from py_exodus.settings import LOOK_KEYS, LOOK_VALUES

    # The five given by name (settings.resolve_args: they beat the look
    # preset, from the command line or saved).
    args.named_settings = {n for n in LOOK_KEYS if getattr(args, n) is not None}
    if args.look is None and args.c64:
        args.look = "c64"
    # User 2026-12-02: --c64 is short for the five C64 options; one given by
    # name as well keeps its own value. The same for --look's presets.
    for name, value in LOOK_VALUES.get(args.look, {}).items():
        if getattr(args, name) is None:
            setattr(args, name, value)
    return args


def main(argv: list[str] | None = None) -> None:
    """CLI execution entrypoint."""
    args = parse_args(argv)
    # No --seed (user 2026-11-22): live play steps on wall-clock time and
    # the ] / [ speed keys change how many frames run between steps, so a
    # seed never replayed a live run. Use --trace to record one; headless
    # batches (fixed frame time) remain seed-reproducible.
    if args.tiles is not None:
        from py_exodus.assets import LAIRWARE_TILESETS, tileset_listing

        if args.tiles.lower() == "list" or args.tiles.lower() not in LAIRWARE_TILESETS:
            if args.tiles.lower() != "list":
                print(f"Unknown tile set: {args.tiles}")
            print("Tile sets: " + tileset_listing())
            sys.exit(0 if args.tiles.lower() == "list" else 2)
    if args.music is not None:
        from py_exodus.audio import SOUNDTRACKS, soundtrack_listing

        if args.music.lower() == "list" or args.music.lower() not in SOUNDTRACKS:
            if args.music.lower() != "list":
                print(f"Unknown soundtrack: {args.music}")
            print("Soundtracks: " + soundtrack_listing())
            sys.exit(0 if args.music.lower() == "list" else 2)
    if args.dungeon is not None:
        from py_exodus.assets import DUNGEON_VIEWS, dungeon_view_listing

        if args.dungeon.lower() == "list" or args.dungeon.lower() not in DUNGEON_VIEWS:
            if args.dungeon.lower() != "list":
                print(f"Unknown dungeon view: {args.dungeon}")
            print("Dungeon views: " + dungeon_view_listing())
            sys.exit(0 if args.dungeon.lower() == "list" else 2)
    if args.vignettes is not None:
        from py_exodus.assets import VIGNETTE_SETS, vignettes_listing

        if args.vignettes.lower() == "list" or args.vignettes.lower() not in VIGNETTE_SETS:
            if args.vignettes.lower() != "list":
                print(f"Unknown vignettes: {args.vignettes}")
            print("Vignettes: " + vignettes_listing())
            sys.exit(0 if args.vignettes.lower() == "list" else 2)
    if args.font is not None:
        from py_exodus.assets import UI_FONTS, font_listing

        if args.font.lower() == "list" or args.font.lower() not in UI_FONTS:
            if args.font.lower() != "list":
                print(f"Unknown font: {args.font}")
            print("Fonts: " + font_listing())
            sys.exit(0 if args.font.lower() == "list" else 2)
    # The main menu's Settings (settings.json beside the saves): a flag
    # given here wins for this run, else the saved setting, else the default.
    from py_exodus.settings import resolve_args

    cli_settings = resolve_args(args)
    app = GameApp(
        autoplay=args.autoplay,
        trace=args.trace == "on",
        trace_dir=args.trace_dir,
        tiles=args.tiles,
        music=args.music.lower() if args.music else None,
        dungeon=args.dungeon.lower() if args.dungeon else None,
        vignettes=args.vignettes.lower() if args.vignettes else None,
        font=args.font.lower() if args.font else None,
        stop_before_exodus=args.stop_before_exodus == "on",
        discovery=args.autoplay_mode == "discovery",
        music_on=args.music_on == "on", sfx_on=args.sfx_on == "on",
        autoplay_version=args.autoplay_version,
    )
    app.state_machine.cli_settings = cli_settings
    app.state_machine.cli_look = args.look
    app.state_machine.switch_autoplay = args.switch_autoplay
    app.state_machine.death_save = args.death_save == "on"
    app.state_machine.quest_tracker = args.quest_tracker == "on"
    try:
        app.run()
    except KeyboardInterrupt:
        pass
    finally:
        app.cleanup()
    # Only a clean end: a crash leaves here with its traceback (the exit
    # used to sit in the ``finally`` and replace it, so a crashed game
    # closed without a word and with exit code 0).
    sys.exit(0)


if __name__ == "__main__":
    main()
