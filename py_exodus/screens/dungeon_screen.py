"""Dungeon exploration screen: the first-person view (Stone, or the C64 wireframe), HUD, and combat triggers."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import pygame

from py_exodus import c64_text, debug
from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import (
    TORCH_TURNS,
    Direction,
)
from py_exodus.entities.party import PartyDeathException
from py_exodus import special_commands
from py_exodus.screens.base import BaseScreen
from py_exodus.screens.member_prompts import (
    prompt_hand,
    prompt_modify_order,
    prompt_ztats,
    prompt_whose_item,
    prompt_ready_weapon,
    prompt_wear_armor,
)
from py_exodus.ui.layout import log_rect
from py_exodus.ui.cast_flash import CastFlash
from py_exodus.ui.invert import invert
from py_exodus.ui.stats_panel import StatsPanel
from py_exodus.ui.text_log import (
    shared_history,
    EGA_BLACK,
    EGA_YELLOW,
    TextLog,
    get_hud_font,
)
from py_exodus.world.dungeon import (
    ENTRY_FACING,
    ENTRY_SQUARE,
    DungeonCamera,
    DungeonEvent,
    DungeonEventType,
    DungeonState,
    TIME_LORD_VISION,
)
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager
    from py_exodus.entities.party import Party
    from py_exodus.world.map import DungeonMap


# LairWare DungeonStart (UltimaDngn.c:134-157): letters that are NotDngCmd.
_NOT_DNG_CMD_KEYS = frozenset(
    getattr(pygame, f"K_{c}") for c in "abefqlstux"
)


from py_exodus.world.map import DungeonTile as _DungeonTile

#: The Time Lord's close-up stays up after his square clears (C64 $8E81).
_TIME_LORD_TILE = _DungeonTile.TIME_LORD


class DungeonScreen(BaseScreen):
    """First-person dungeon navigation screen (the Stone view, or the C64
    wireframe with --dungeon c64: py_exodus/ui/dungeon_c64.py)."""

    #: Where spells are cast from here (the Ztats window's spell chips).
    spell_map_type = "dungeon"

    allows_quick_reference = True

    def __init__(
        self,
        party: Party,
        dungeon_map: DungeonMap | None = None,
        map_id: int | str = 14,
        asset_mgr: AssetManager | None = None,
        audio: AudioManager | None = None,
        return_screen: BaseScreen | None = None,
        start_x: int = ENTRY_SQUARE[0],
        start_y: int = ENTRY_SQUARE[1],
        start_z: int = 0,
        # LairWare Enter (UltimaMain.c:1430-1433): level 1, (1, 1), heading
        # 1 (east).
        start_dir: Direction = ENTRY_FACING,
        **kwargs: Any,
    ) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.party = party
        self.asset_mgr = asset_mgr
        self.audio = audio
        self.map_id = map_id

        # Load map if not provided
        self.dungeon_map = dungeon_map
        if self.dungeon_map is None and self.asset_mgr is not None:
            self._load_map()

        # Fallback empty dungeon map if none could be loaded
        if self.dungeon_map is None:
            from py_exodus.world.map import DungeonMap

            try:
                fallback_id = int(self.map_id)
            except (TypeError, ValueError):
                fallback_id = MAP_NAME_TO_ID.get(str(self.map_id).upper(), 0)
            self.dungeon_map = DungeonMap(
                id=fallback_id, width=16, height=16, levels=8, name="Dungeon", fname="perinian.json"
            )

        self.state = DungeonState(
            dmap=self.dungeon_map,
            start_x=start_x,
            start_y=start_y,
            start_z=start_z,
            start_dir=start_dir,
            party=self.party,
            asset_manager=self.asset_mgr,
        )
        self.camera = DungeonCamera(viewport_size=176, asset_mgr=self.asset_mgr)
        self.stats_panel = StatsPanel(asset_mgr=self.asset_mgr)
        self.text_log = TextLog(
            max_lines=5, wrap_width=64, face=getattr(asset_mgr, "ui_font", None),
            history=shared_history(self.party),
        )
        self.text_log.on_settled = self._take_owed_turn
        # DungeonStart's idle wait (UltimaDngn.c:110-121), in game seconds.
        self._idle_time = 0.0
        # The level map (LairWare DrawMiniDng): up after a Peer (P) or a
        # Vieda, until any key.  No free overhead plan (user ruling
        # 2026-11-26): the old overlay is gone.
        self.gem_view_active = False
        self._gem_view_time = 0.0
        # dPeer's turn (dungeonmech) follows the map, not the gem.
        self._gem_turn_pending = False
        # The close-up that is up (LairWare ImageDisplay 5/6/8 until
        # ImageGoAway, UltimaDngn.c:212-318): "fountain" and "rod" for the
        # length of their question, "timelord" until a key or a click.
        self._picture: str | None = None
        # A command that asked first owes its turn (_ask_then_turn).
        self._turn_owed = False
        # A spell's flash: the view inverted under its sound (ui.cast_flash).
        self.cast_flash = CastFlash(self)

        # LairWare Enter (UltimaMain.c:1424-1434): "Enter " (Messages 32)
        # then "dungeon!" (33), nothing more (user ruling 2026-11-25).
        self.text_log.add_message("Enter dungeon!")

    def _load_map(self) -> None:
        try:
            from py_exodus.world.loader import MapLoader

            loader = MapLoader(self.asset_mgr)
            loaded = loader.load_map(self.map_id)
            if hasattr(loaded, "levels"):
                self.dungeon_map = loaded
        except Exception:
            from py_exodus.errors import report

            report(f"map {self.map_id} could not be loaded:")

    def on_enter(self) -> None:
        super().on_enter()
        # Back from another screen (the Book, a fight): the command wait
        # starts its idle count afresh (UltimaMain.c:1040).
        self._idle_time = 0.0
        if self.audio is not None and not self.overlay_return:
            self.play_place_song()  # (the Book leaves the music as it was)
        if not self.overlay_return:
            self._dark_line()  # on entry, and back from a fight

    def _dark_line(self) -> None:
        """``IT'S DARK!`` (C64 $8B3D; LairWare message 150 at dungstart,
        UltimaDngn.c:102-105): at each command wait while no torch burns.
        The view was black with no word why."""
        pushed = self.manager is not None and self.manager.current_screen is not self
        if (
            self.state.torchtime == 0
            and not self.is_finished
            and not pushed
            and not self.text_log.is_waiting_for_input
            and not self.gem_view_active
            and self.party.is_anyone_alive()
        ):
            self.text_log.add_message(c64_text.ITS_DARK)

    def place_song(self) -> int | None:
        """A dungeon's song (C64 $8B29, UltimaDngn.c:93)."""
        return sfx.SONG_DUNGEON

    @property
    def waiting(self) -> str:
        state = super().waiting
        if state != "closed" and (
            self.stats_panel.inspect_index is not None
            or self.gem_view_active
            or self._picture == "timelord"
        ):
            return "view"
        return state

    def handle_event(self, event: pygame.event.Event) -> None:
        # Mouse wheel scrolls the shared text log back through history
        # (the wheel is never a dungeon command).
        # The level map owns all input: no scrolling under it (as the
        # surface Peer), and a click ends it like any key: LairWare
        # DrawMiniDng waits on ``GetKeyMouse(0) | Button()``
        # (UltimaGraphics.c:1581).
        if event.type == pygame.MOUSEWHEEL:
            if not self.gem_view_active:
                self.text_log.handle_wheel(event)
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            # Buttons 4 and 5 are the wheel's legacy events, not clicks.
            if getattr(event, "button", 1) not in (1, 2, 3):
                return
            if self.gem_view_active:
                self._idle_time = 0.0
                self._close_gem_view()
            elif self._picture == "timelord":
                self._idle_time = 0.0
                self._picture = None  # WaitKeyMouse (UltimaDngn.c:218)
                self.song_then_place()  # gSongNext = 4 (UltimaDngn.c:222)
            return

        if event.type != pygame.KEYDOWN:
            return
        # Any key ends DungeonStart's wait; the next one sets nextPassTime
        # afresh (UltimaDngn.c:110, 126-127).
        self._idle_time = 0.0
        # Keys wait for a spell's flash (Flashriek is synchronous); autoplay
        # never waits: its key ends it and acts.
        if self.cast_flash.holding:
            from py_exodus.world import realtime as _rt

            if not _rt.autoplay_on(self):
                return
            self.cast_flash.flush()

        # LairWare DoStats (UltimaMacIF.c:1385-1395): Ztats waits in its own
        # loop (``while (gStatsActive) { GetKeyMouse(1); if (gKeyPress)
        # gStatsActive = FALSE; }``), so nothing in the world acts while it
        # is up and the key that ends it, any key, is swallowed.
        if self.stats_panel.inspect_index is not None:
            self.stats_panel.inspect_index = None
            # Stats returns, then dungeonmech (UltimaDngn.c:159-161).
            self._run_fixture()
            return

        # LairWare DrawMiniDng (UltimaGraphics.c:1571-1584) waits in its own
        # loop: the key that ends the map is swallowed, the 3D view returns.
        if self.gem_view_active:
            self._close_gem_view()
            return

        # The Time Lord's picture (UltimaDngn.c:213-222): ``WaitKeyMouse();
        # ImageGoAway(); ... DrawDungeon();`` -- the key is swallowed.
        if self._picture == "timelord":
            self._picture = None
            self.song_then_place()  # gSongNext = 4 (UltimaDngn.c:222)
            return

        if self.text_log.is_waiting_for_input:
            self.text_log.handle_event(event)
            if not self.text_log.is_waiting_for_input:
                self._picture = None  # the question is over: ImageGoAway
            self._run_fixture()
            self._dark_line()
            return

        # The cheat menu (GBC cheat.c:768-825 docheat): F10 opens it.
        # Every cheat starts off and is never saved (user 2026-12-09: no
        # --debug flag; the menu itself is the opt-in).
        if event.key == pygame.K_F10:
            debug.open_cheat_menu(self.text_log, self.party)
            return

        self._dispatch_command(event)
        self._run_fixture()
        self._dark_line()

    def _dispatch_command(self, event: pygame.event.Event) -> None:
        """One dungeon command (LairWare DungeonStart's switch,
        UltimaDngn.c:130-182); each one ends in dungeonmech."""

        # PageUp/PageDown always scroll the text log back (arrow keys scroll
        # only inside the log's own prompt handling, when they cannot act as
        # direction/command answers).
        if self.text_log.handle_scroll_key(event.key):
            return
        self.text_log.begin_command()

        # Movement and navigation keys: Arrow keys and Keypad ONLY (no WASD)
        # LEFT/RIGHT turn in place and take the turn (LairWare Left/Right,
        # UltimaDngn.c:172-177, 183); UP steps forward; DOWN steps one square
        # *backward* in the current facing (with wrap) — it is not a 180
        # degree turn.
        if event.key in (pygame.K_UP, pygame.K_KP8):
            evt = self.state.move_forward()
            self._process_event(evt)
        elif event.key in (pygame.K_DOWN, pygame.K_KP2):
            evt = self.state.move_backward()
            self._process_event(evt)
        elif event.key in (pygame.K_LEFT, pygame.K_KP4):
            evt = self.state.turn_left()
            self._process_event(evt)
        elif event.key in (pygame.K_RIGHT, pygame.K_KP6):
            evt = self.state.turn_right()
            self._process_event(evt)
        elif event.key == pygame.K_k:
            # Ladders consume a turn (GBC ult3.c:1388-1429; LairWare dKlimb
            # ends in dungeonmech too, UltimaDngn.c:144, 183).
            evt = self.state.klimb_up()
            # No ladder up: InvalCmd's ErrorTone (UltimaDngn.c:427, 489).
            self._process_event(evt)
        elif event.key == pygame.K_d:
            # Ladders consume a turn (GBC ult3.c:1388-1429; LairWare dDescend
            # ends in dungeonmech too, UltimaDngn.c:137, 183).
            evt = self.state.klimb_down()
            # No ladder down: InvalCmd's ErrorTone (UltimaDngn.c:413-417, 489).
            self._process_event(evt)
        elif event.key == pygame.K_i:
            self._use_torch()
        elif event.key == pygame.K_h:
            # LairWare HandEquip (UltimaDngn.c:141), then dungeonmech.
            self._ask_then_turn(lambda: prompt_hand(self.text_log, self.party))
        elif event.key == pygame.K_j:
            self._join_gold()
        elif event.key == pygame.K_n:
            self._negate_time()
        elif event.key == pygame.K_y:
            self._prompt_yell()
        elif event.key == pygame.K_p:
            self._peer_gem()
        elif event.key == pygame.K_v:
            # V toggles music and consumes a turn.
            self._toggle_music()
        elif event.key == pygame.K_m:
            # LairWare ModifyOrder ends in dungeonmech (UltimaDngn.c:146,
            # 161, 183): the turn passes when the exchange is done.
            prompt_modify_order(
                self.text_log, self.party, turn_callback=self._consume_turn,
            )
        elif event.key == pygame.K_r:
            # R/W/C/O/H take their one dungeonmech pass (UltimaDngn.c:183)
            # once their questions are over, answered or cancelled, as
            # LairWare and the C64 do: the command first, then the turn (a
            # fight the turn rolls no longer starts under the question).
            self._ask_then_turn(lambda: prompt_ready_weapon(self.text_log, self.party, self.asset_mgr))
        elif event.key == pygame.K_w:
            self._ask_then_turn(lambda: prompt_wear_armor(self.text_log, self.party, self.asset_mgr))
        elif event.key == pygame.K_c:
            self._ask_then_turn(self._cast_spell)
        elif event.key == pygame.K_o:
            # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): functional
            # Other command (GBC menucmd3.c:1019-1236; menucmd2.c:1440-1540)
            # — GBC's bribe/steal/dig are only offered OUTSIDE, so from a
            # dungeon they take the GBC noeffectdat refusal; pray/search/
            # score still run through the shared special_commands flows.
            # Like the other dungeon command prompts, the turn follows
            # the prompt.
            self._ask_then_turn(self._prompt_other)
        elif event.key == pygame.K_g:
            self._get_chest()
        elif event.key == pygame.K_z:
            # LairWare Stats (UltimaMain.c:2592-2602) asks whose Ztats, then
            # dungeonmech (UltimaDngn.c:159, 161, 183) takes the turn,
            # answered or not.
            prompt_ztats(self.text_log, self.stats_panel, self.party, on_done=self._consume_turn)
        elif event.key in _NOT_DNG_CMD_KEYS:
            # LairWare NotDngCmd (UltimaDngn.c:134-157, 492-495): A, B, E,
            # F, L, Q, S, T, U and X print message 172 and the error tone,
            # then dungeonmech takes the turn (161; ledger D-22).
            # USER RULING 2026-11-10: Q is no dungeon save (Q-save lives
            # only on the Sosaria overland).
            self.text_log.add_message("NOT A DNG CMD!")
            if self.audio is not None:
                self.audio.play_sfx(sfx.ERROR)  # ErrorTone, UltimaDngn.c:494
            self._consume_turn()
        else:
            # Any other key logs "Pass" and ends the turn.
            # USER RULING 2026-11-10: there is no dungeon Q-save. Q-save lives
            # ONLY on the Sosaria overland (OverworldScreen._save_game), so
            # dungeon Q has no handler and lands here: it logs "Pass" and
            # consumes a turn.
            self.text_log.add_message("Pass")
            self._consume_turn()

    def _run_fixture(self) -> None:
        """dungeonmech's fixture (UltimaDngn.c:211-341), once the command and
        its own prompts are done: every command while the party stands on
        a fixture (user ruling 2026-11-25, ledger D-12)."""
        if self.text_log.is_waiting_for_input or self.is_finished:
            return
        if self.stats_panel.inspect_index is not None:
            return  # Ztats is modal; the fixture follows when it closes
        if self.gem_view_active:
            return  # so is the level map
        if self.manager is not None and self.manager.current_screen is not self:
            return
        evt = self.state.take_fixture()
        if evt is None:
            return
        if evt.type == DungeonEventType.FOUNTAIN:
            self._ask_fountain()
        elif evt.type == DungeonEventType.MARK:
            self._ask_rod()
        else:
            self._process_event(evt)
            self._show_time_lord(evt)

    def _show_time_lord(self, evt: DungeonEvent) -> None:
        """UltimaDngn.c:213-222: ``ImageDisplay(8, TRUE); UPrintMessage(151);
        WaitKeyMouse(); ImageGoAway();`` -- his picture stays with his words
        until a key or a click. Autoplay answers every wait itself
        (realtime.autoplay_on), so it never holds for the picture."""
        from py_exodus.world import realtime
        from py_exodus.world.map import DungeonTile

        if evt.tile != DungeonTile.TIME_LORD or self.is_finished:
            return
        if self.manager is not None and self.manager.current_screen is not self:
            return
        # His song while he speaks; when his words are done it finishes
        # its pass, then the dungeon's (C64 $8E9E, $8F37; UltimaDngn.c:215,
        # 222).
        self.play_song(sfx.SONG_SHRINE)
        if realtime.autoplay_on(self):
            self.song_then_place()
            return
        self._picture = "timelord"

    #: The fountain drunk from or mark touched last, (x, y, z, tile), for
    #: the notebook (autoplay/notetaker.py takes it).
    fixture_used: tuple | None = None

    def _note_fixture(self) -> None:
        st = self.state
        self.fixture_used = (st.x, st.y, st.z, st.current_tile)

    def _ask_fountain(self) -> None:
        """UltimaDngn.c:228-279: ``fountain: UPrintMessage(152); chnum =
        GetChar(); if (chnum < 1 || chnum > 4) { ... goto dungstart; }`` --
        a member drinks (the dead and ashes "Can't") and the question comes
        again; any other key leaves. The answers take no turn.

        The fountain's picture is up from ``ImageDisplay(5, TRUE)`` (224)
        to the ``ImageGoAway()`` of the key that leaves (233): for as long
        as the question is asked, and no longer."""
        self._picture = "fountain"
        # The fountain's song while the question is asked (C64 $8F9A,
        # UltimaDngn.c:225); re-asking keeps it playing.
        self.play_song(sfx.SONG_SHRINE)

        def _on_who(who: str) -> None:
            self._picture = None
            try:
                n = int(who.strip())
            except ValueError:
                self.play_place_song()  # leaving: the dungeon's (C64 $8FDD, 232)
                return
            if not 1 <= n <= 4:
                self.play_place_song()
                return
            member = self.party.get_member(n - 1)
            if member is None or member.is_disabled():
                self.text_log.add_message("CAN'T!")
                self.error_tone()  # UltimaDngn.c:239
            else:
                try:
                    self._note_fixture()
                    evt = self.state.drink_fountain(n - 1)
                except PartyDeathException:
                    evt = None
                if evt is not None:
                    self._process_event(evt)
                if self.check_party_death():
                    return
            self._ask_fountain()  # goto fountain

        # Esc leaves like any key that names no member (the vision song
        # played on for the rest of the walk).
        self.text_log.prompt(
            "A FOUNTAIN, WHO WILL DRINK? -", callback=_on_who, single_char=True,
            on_cancel=lambda: _on_who(""), tag="fountain:member",
        )

    def _ask_rod(self) -> None:
        """UltimaDngn.c:300-318: ``UPrintMessage(161); chnum = GetChar();`` --
        one member touches the red-hot rod (the mark, then HPSubtract 50;
        LW has no CheckAlive, but a dead member is refused here: user
        ruling 2026-11-25, ledger D-26), or any other key leaves. Either way the prompt is
        done until the next command.

        The rod's picture is up from ``ImageDisplay(6, TRUE)`` (300) to the
        ``mark: ImageGoAway()`` every answer ends in (308-309)."""
        self._picture = "rod"
        # The rod's song while the question is asked (C64 $913E,
        # UltimaDngn.c:298); every answer ends it for the dungeon's (C64
        # $9190, UltimaDngn.c:307).
        self.play_song(sfx.SONG_SHRINE)

        def _on_who(who: str) -> None:
            self._picture = None
            self.play_place_song()
            try:
                n = int(who.strip())
            except ValueError:
                return
            if not 1 <= n <= 4 or self.party.get_member(n - 1) is None:
                return
            # USER-DIRECTED DEVIATION (ruling 2026-11-25; ledger D-26): LW's
            # brand case (UltimaDngn.c:300-318) has no CheckAlive, so a dead
            # member took the mark. Here a dead member (or one in ashes)
            # is like a key outside 1-4: no mark, no damage, the prompt
            # closes.
            if self.party.get_member(n - 1).is_disabled():
                return
            try:
                self._note_fixture()
                evt = self.state.touch_mark(n - 1)
            except PartyDeathException:
                evt = None
            if evt is not None:
                self._process_event(evt)
            self.check_party_death()

        self.text_log.prompt(
            "A RED HOT ROD IN THE WALL, WHO WILL TOUCH?-",
            callback=_on_who, single_char=True, on_cancel=lambda: _on_who(""),
            tag="rod:member",
        )

    def _prompt_other(self) -> None:
        """Other command from a dungeon (GBC menucmd3.c:1019-1236 subset).

        USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): GBC's bribe/steal/
        dig are OUTSIDE-only, so the dungeon refuses them with the GBC
        noeffectdat message; pray/search/score delegate to the shared
        py_exodus.special_commands flows.
        """
        self.text_log.prompt(
            "Other command! CMD:-", callback=self._run_other, tag="other:word"
        )

    def _run_other(self, cmd: str) -> None:
        """One Other word in the dungeon (O, or a yelled word)."""
        c = cmd.strip().upper()
        if not c:
            return
        if c in ("BRIBE", "STEAL", "DIG"):
            self.text_log.add_message(special_commands.NO_EFFECT)
            if c != "STEAL":
                # LairWare: no one to bribe, no digging below (NotHere,
                # UltimaMisc.c:2459, 2431); STEAL is no Other word.
                self.error_tone()
        elif c == "PRAY":
            self.text_log.add_message(
                special_commands.do_pray(
                    self.state.x,
                    self.state.y,
                    self.map_id,
                    str(getattr(self.dungeon_map, "name", "") or ""),
                )
            )
        elif c == "SEARCH":
            special_commands.search_flow(
                self.text_log,
                self.party,
                self.state.x,
                self.state.y,
                self.dungeon_map,
            )
        else:
            self.text_log.add_message("NO EFFECT!")

    def _join_gold(self) -> None:
        """LairWare JoinGold (UltimaDngn.c:143; UltimaMain.c:1976-2006):
        to whom, then every purse pours in up to 9999. The command ends in
        dungeonmech (the turn passes)."""

        def _on_member(who: str) -> None:
            try:
                idx = int(who.strip()) - 1
            except ValueError:
                idx = -1
            if 0 <= idx < len(self.party.members):
                self.party.pool_gold(idx)
            else:
                self.text_log.add_message("NO SUCH PLAYER!")  # UltimaMain.c:1984
                self.error_tone()  # No such player, UltimaMain.c:1985
            self._consume_turn()

        self.text_log.prompt(
            "Join gold to-", callback=_on_member,
            single_char=True, on_cancel=self._consume_turn, tag="join:member",
        )

    def _negate_time(self) -> None:
        """LairWare NegateTime (UltimaDngn.c:147; UltimaMain.c:2122-2139):
        whose powder; that member spends one and time stops for 10 turns.
        Nothing in a dungeon waits on stopped time."""

        def _spent(_member) -> None:
            self.party.time_stopped = 10

        prompt_whose_item(
            self.text_log, self.party, "Negate time!\nWHOSE POWD?-", "powder",
            _spent, turn_callback=self._consume_turn, command="negate",
        )

    def _peer_gem(self) -> None:
        """LairWare dPeer (UltimaDngn.c:440-454): whose gem (message 75); a
        key outside 1-4 ends the command; a member with none gets "None
        left!" (67) and keeps everything; otherwise that member spends one
        and DrawMiniDng(0) shows the level.  Like every dungeon command it
        ends in dungeonmech (UltimaDngn.c:149, 161, 183), so the turn passes
        in all three cases, after the map when there is one."""

        def _spent(_member) -> None:
            self._gem_turn_pending = True
            self._open_gem_view()

        def _turn() -> None:
            if not self._gem_turn_pending:
                self._consume_turn()

        prompt_whose_item(
            self.text_log, self.party, "Peer at a gem!\nWHO'S GEM-", "gems",
            _spent, turn_callback=_turn, command="peer",
        )

    def _open_gem_view(self) -> None:
        """Show the level map (dPeer, or Vieda: UltimaSpellCombat.c:322-327,
        ``if (Party[3] == 1) DrawMiniDng(0)``).  It owns the input."""
        self.gem_view_active = True
        self.peer_song()
        self._gem_view_time = 0.0

    def _close_gem_view(self) -> None:
        self.gem_view_active = False
        if self._gem_turn_pending:
            self._gem_turn_pending = False
            self._consume_turn()
        self._take_owed_turn()
        self._run_fixture()

    def _prompt_yell(self) -> None:
        """LairWare Yell(0) (UltimaDngn.c:158; UltimaMain.c:2544-2550): a
        yelled word is an Other command; EVOCARE finds no serpent here."""

        def _on_member(who: str) -> None:
            try:
                idx = int(who.strip()) - 1
            except ValueError:
                idx = -1
            if not 0 <= idx < len(self.party.members):
                self.text_log.add_message("NO SUCH PLAYER!")
                self._consume_turn()
                return
            if self.party.members[idx].is_disabled():
                # OtherCommand's CheckAlive comes before the word is asked
                # (UltimaMisc.c:2277-2281).
                self.text_log.add_message("INCAPACITATED!")
                self.error_tone()
                self._consume_turn()
                return

            def _on_word(word: str) -> None:
                if word.strip().upper() == "EVOCARE":
                    self.text_log.add_message("NO EFFECT!")
                    self._consume_turn()
                else:
                    # A word that asks (SEARCH's member) takes its turn when
                    # the answer is in, as through O.
                    self._ask_then_turn(lambda: self._run_other(word))

            self.text_log.prompt(
                "CMD:-", callback=_on_word, on_cancel=self._consume_turn, tag="yell:word"
            )

        self.text_log.prompt(
            "Yell, whom?-", callback=_on_member,
            single_char=True, on_cancel=self._consume_turn, tag="yell:member",
        )

    def _ask_then_turn(self, ask: Callable[[], None]) -> None:
        """A command that asks first: its one turn is taken when its
        questions are over (at once when it asks none)."""
        ask()
        self._turn_owed = True
        if not self.text_log.is_waiting_for_input:
            self._take_owed_turn()

    def _take_owed_turn(self) -> None:
        # A spell's map view waits in its own loop first (LairWare
        # DrawMiniDng): the turn comes when it closes.
        # (And a spell's flash: the turn comes when it ends.)
        if self._turn_owed and not self.gem_view_active and not self.cast_flash.holding:
            self._turn_owed = False
            if not self.is_finished:  # a spell that left the dungeon
                self._consume_turn()

    def _consume_turn(self) -> None:
        """End the turn for keys with no handler of their own. The encounter
        roll can raise a fight here too."""
        evt = self.state._tick_turn()
        self.log_party_messages()  # AgeChars precedes the encounter roll
        if evt is not None:
            self._process_event(evt)
        self.check_party_death()

    def _process_event(self, evt: DungeonEvent) -> None:
        # Pit traps, fountains, and marks apply damage before the
        # event surfaces — a wiped party routes to the start screen.
        if evt.word:
            self.text_log.add_message(evt.word)  # Advance or Retreat, first (C64 $8C01)
        if self.party is not None and self.party.is_party_dead():
            self.log_party_messages()  # the STARVING! or POISON! that did it
        if self.check_party_death():
            return

        if evt.message == TIME_LORD_VISION:
            self.text_log.add_message(self.text_log.laid_out(evt.message))
        elif evt.message:
            self.text_log.add_message(evt.message)
        # AgeChars' STARVING! and POISON! (dungeonmech, after the command).
        self.log_party_messages()

        # The dungeon is quiet underfoot, as in the original: steps, turns, ladders and
        # the strange wind make no sound; a wall (NoGo's Bump,
        # UltimaDngn.c:353-354, UltimaMain.c:3280) and a missing ladder
        # (InvalCmd's ErrorTone) are the original's error buzz ($FF). The trap, gremlins,
        # fountains, marks and chests sound from the dungeon state (cue).
        if self.audio is not None and (evt.type == DungeonEventType.BLOCKED or evt.refused):
            self.audio.play_sfx(sfx.ERROR)

        if evt.type == DungeonEventType.EXIT_DUNGEON:
            # evt.message was already logged at line 329 when non-empty.
            if not evt.message:
                self.text_log.add_message("EXIT TO SOSARIA!")
            self.exit_screen()
        elif evt.type == DungeonEventType.COMBAT:
            c_name = "skeleton"
            if evt.creature is not None:
                if hasattr(evt.creature, "tile"):
                    c_name = evt.creature.tile
                elif hasattr(evt.creature, "name"):
                    c_name = evt.creature.name.lower()
            self._trigger_combat(c_name)

    def _get_chest(self) -> None:
        """Open a treasure chest on the party's own tile."""

        def _on_who(who_str: str) -> None:
            try:
                idx = int(who_str.strip()) - 1
            except ValueError:
                idx = -1
            member = self.party.get_member(idx)
            if member is None:
                self.text_log.add_message("NO SUCH PLAYER!")  # C64 $6529
                self.error_tone()  # No such player, UltimaMain.c:1598
            elif member.is_disabled():
                # LairWare GetChest (UltimaMain.c:1601-1604): CheckAlive
                # comes before the tile is looked at.
                self.text_log.add_message("INCAPACITATED!")
                self.error_tone()  # Incap, UltimaSpellCombat.c:178
            else:
                self._finish_dungeon_chest(member)
            if self.check_party_death():
                return  # the trap ended the game: no turn follows
            # GetChest then dungeonmech (UltimaDngn.c:140, 161, 183-209): one
            # turn tick after the chest, answered or not.
            self._consume_turn()

        self.text_log.prompt(
            "PLR TO SEARCH-", callback=_on_who, single_char=True,
            on_cancel=self._consume_turn, tag="get:member",
        )

    def _finish_dungeon_chest(self, member) -> None:
        """Open the chest on the party's own tile through the Task 1 pipeline."""
        from py_exodus.world.chests import open_chest
        from py_exodus.world.map import DungeonTile

        x, y, z = self.state.x, self.state.y, self.state.z
        if self.dungeon_map.get_tile(x, y, z) != DungeonTile.CHEST:
            self.text_log.add_message("NOT HERE!")
            self.error_tone()  # NotHere, UltimaMain.c:1621
            return

        self.dungeon_map.set_tile(x, y, z, DungeonTile.NOTHING)
        # A chest trap (gas) can leave the whole party dead: route game
        # over. The chests pipeline does not raise today; the try/except
        # covers a later change, the post-check covers both.
        try:
            for line in open_chest(self.party, member, dungeon=True):
                self.text_log.add_message(line)
        except PartyDeathException:
            pass

    def _trigger_combat(self, creature_name: str) -> None:
        """Launch combat screen from dungeon encounter (LairWare dungeonmech,
        UltimaDngn.c:205-207: the chest is already on the tile)."""
        if self.asset_mgr is None:
            return

        try:
            from py_exodus.screens.combat_screen import CombatScreen
            from py_exodus.world.loader import MapLoader
            from py_exodus.world.monster_variants import variant_at

            loader = MapLoader(self.asset_mgr)
            # Brick floor combat map (map ID 35)
            c_map = loader.load_conflict_map("cnflct_c.json")
            combat_scr = CombatScreen(
                party=self.party,
                combat_map=c_map,
                creature_tile=creature_name,
                asset_mgr=self.asset_mgr,
                audio=self.audio,
                return_screen=self,
                manager=self.manager,
                # Dungeon battle context: the dungeon's own map id — never the
                # Castle of Death, but the arena must not fall back to the
                # party's stale last-overworld map id.
                context_map_id=self.map_id,
                # C64: a Thief..Balron's name comes from the party's
                # position, here the dungeon's x, y.
                creature_variant=variant_at(self.state.x, self.state.y),
                dungeon=self.state,
            )
            if self.manager is not None:
                self.manager.push_screen(combat_scr)
            else:
                self.next_screen = combat_scr
                self.is_finished = True
        except Exception:
            # A fight that can't start is a bug: the game goes on without
            # it, as before, but says so (user 2026-12-09).
            from py_exodus.errors import report

            report(f"the fight with {creature_name} could not start:")

    def end_combat(self, is_won: bool) -> None:
        """Nothing to settle: LairWare put the chest on the party's tile
        before the fight (UltimaDngn.c:206-207), whatever its end."""

    def _use_torch(self) -> None:
        """LairWare Ignite (UltimaMain.c:1955-1974): "Whose torch?"; that
        member burns one ("None left!" when empty; no CheckAlive) and the
        light is a fresh 255, lit or not (I never puts a torch out). The
        command ends in dungeonmech (UltimaDngn.c:142, 183-193), which burns
        one unit at once."""

        def _spent(_member) -> None:
            # User rule 2026-11-25 (P-18): light never shortens.
            self.state.torchtime = max(self.state.torchtime, TORCH_TURNS)
            # UltimaMain.c:1972's TorchIgnite dropped (user ruling 2026-12-01).

        prompt_whose_item(
            self.text_log, self.party, "Ignite a torch\nWHOSE TORCH-", "torches",
            _spent, turn_callback=self._consume_turn, command="ignite",
        )

    def _toggle_music(self) -> None:
        """V: toggle music; it consumes a turn."""
        if self.audio is not None:
            self.audio.enabled = not self.audio.enabled
            if self.audio.enabled:
                self.play_place_song()
            else:
                self.audio.stop_music()
            # The surface's and the towns' words (one routine on the C64).
            self.text_log.add_message("Volume ON!" if self.audio.enabled else "Volume OFF!")
        self._consume_turn()

    def exit_screen(self) -> None:
        # LairWare Routine6E6B (UltimaMisc.c:1336): ``Party[3] = 0; // back
        # to surface``; the ladder and Sequitu both end here.
        self.party.dungeon_level = 0
        super().exit_screen()
        # No save on leaving (user ruling 2026-12-04): LairWare's
        # Routine6E6B AutoSave is dropped so the save matches the 1983
        # manual's "resume where you last saved or entered a town".

    def _cast_spell(self) -> None:
        from py_exodus.combat.magic import prompt_cast_party
        prompt_cast_party(
            self.text_log,
            self.party,
            world_map=self.state,
            audio=self.audio,
            exit_callback=self.exit_screen,
            view_callback=self._open_gem_view,
            flash=self._cast_flash,
        )

    def _cast_flash(self, sounds: list[str], then: Callable[[], None]) -> None:
        """The view inverted under the spell's sound; its line, a view or
        the way out, and then the command's turn, when it ends."""
        self.cast_flash.start(sounds, then, self._take_owed_turn)

    def update(self, dt: float) -> None:
        """The C64's dungeon key wait ($8B54-$8B73; user ruling 2026-12-05):
        5 x 65,536 keyboard polls, about 17.1 s on real hardware, then PASS
        (LairWare's PASSTIME was 6 s, UltimaDngn.c:55). That much game time
        at the dungeon's command prompt with no key passes the turn as Space
        would; no wind or whirlpool runs here. DoAutoHeal (zp[0xD1] == -2000) is not
        ported (user ruling). Prompts, Ztats and the level map never pass;
        autoplay holds it (realtime.autoplay_on)."""
        from py_exodus.world import realtime

        self.cast_flash.advance(dt)
        if self.gem_view_active:
            self._gem_view_time += max(0.0, dt)  # the party box blinks
        waiting = (
            not self.text_log.is_waiting_for_input
            and not self.cast_flash.holding
            and self.stats_panel.inspect_index is None
            and not self.gem_view_active
            and self._picture is None
            and not self.is_finished
            and self.party.is_anyone_alive()
            and not realtime.autoplay_on(self)
        )
        if not waiting:
            self._idle_time = 0.0
            return
        self._idle_time += max(0.0, dt)
        if self._idle_time + 1e-9 >= realtime.DUNGEON_PASS_SECONDS:
            self.handle_event(realtime.space_event())

    def _render_peer(self, surface: pygame.Surface, pane: int) -> None:
        """The level map over the view pane (LairWare DrawMiniDng(0), see
        py_exodus/ui/gem_view.py); the party panel and log stay up."""
        from py_exodus.ui.gem_view import marker_visible, render_dungeon_gem_view

        render_dungeon_gem_view(
            surface,
            pygame.Rect(0, 0, pane, pane),
            self.state.dmap,
            self.state.z,
            (self.state.x, self.state.y),
            marker_on=marker_visible(int(self._gem_view_time / 0.2)),
        )

    def render(self, surface: pygame.Surface) -> None:
        surface.fill(EGA_BLACK)
        w, h = surface.get_width(), surface.get_height()
        scale = 3 if w >= 640 else 1
        v_size = 176 * scale

        # The light rule: a lit torch, else pitch black.
        torch_lit = self.state.is_torch_on

        # The view is drawn at the original's 176x176 and enlarged.
        view = pygame.Surface((176, 176))
        self.camera.render_view(
            view,
            dmap=self.state.dmap,
            x=self.state.x,
            y=self.state.y,
            z=self.state.z,
            dir=self.state.dir,
            torch_lit=torch_lit,
            closeup=self._picture is not None,
            closeup_tile=_TIME_LORD_TILE if self._picture == "timelord" else None,
        )
        if self.cast_flash.playing:
            invert(view)  # a spell's flash (Flashriek)
        if scale > 1:
            view = pygame.transform.scale(view, (v_size, v_size))
        surface.blit(view, (0, 0))

        font = get_hud_font(size=16 if scale > 1 else 10)
        status_line = f"LVL: {self.state.z + 1}  DIR: {self.state.dir.name}"
        stat_surf = font.render(status_line, True, EGA_YELLOW)
        surface.blit(stat_surf, (8, 6) if scale > 1 else (4, 4))

        # Right sidebar (party stats) and the text log under the view.
        self._render_stats_panel(
            surface,
            pygame.Rect(v_size, 0, w - v_size, h),
        )
        self.text_log.render(
            surface,
            rect=log_rect(w, h, v_size) if scale > 1 else pygame.Rect(0, 176, 176, max(24, h - 176)),
            draw_border=True,
            ready=self.awaits_command(),
        )
        if self.gem_view_active:
            self._render_peer(surface, v_size)
        self._render_ztats(surface, v_size)
