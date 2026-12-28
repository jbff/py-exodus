"""Tactical grid CombatScreen wrapping CombatArena for 11x11 battles."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

from py_exodus.ui.layout import log_rect
from py_exodus.ui.hit_orb import HIT_ORB_COLOURS, draw_hit_orb
from py_exodus.ui.invert import invert

from py_exodus import c64_text, debug
from py_exodus.combat import fx
from py_exodus.combat.arena import Action, ActionType, CombatArena
from py_exodus.combat.auto_combat import choose_auto_combat_action
from py_exodus.combat.magic import (
    DIRECTIONAL_SPELLS,
    TARGETED_MEMBER_SPELLS,
    get_castable_spell_types,
    resolve_spell,
)
from py_exodus.c64_text import weapon_name
from py_exodus.screens.member_prompts import (
    owned_armour_rows,
    owned_weapon_rows,
    ready_answer,
    wear_answer,
)
from py_exodus.spell_menu import (
    COMBAT_CAST,
    DIRECTION_PROMPT,
    FAILED,
    MP_TOO_LOW,
    NOT_A_MAGE,
    TARGET_PROMPTS,
    ask_discipline,
    ask_letter,
    castable_here,
)
from py_exodus.constants import (
    COMBAT_HEIGHT,
    COMBAT_WIDTH,
    TILE_SIZE,
    Direction,
    Spell,
)
from py_exodus.entities.party import PartyDeathException, PartyMember
from py_exodus.screens.base import BaseScreen
from py_exodus.ui.renderer import WorldRenderer
from py_exodus.ui.stats_panel import StatsPanel
from py_exodus.ui.text_log import (
    shared_history,
    EGA_BLACK,
    EGA_BRIGHT_CYAN,
    EGA_BRIGHT_GREEN,
    EGA_BRIGHT_RED,
    EGA_DARK_GRAY,
    EGA_WHITE,
    EGA_YELLOW,
    TextLog,
    get_hud_font,
)
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager
    from py_exodus.entities.party import Party
    from py_exodus.world.map import ConflictMap


#: Tab auto-combat's pace: seconds between its actions (autoplay sets its
#: own step instead while it runs).
AUTO_COMBAT_INTERVAL = 0.12

# UltimaSpellCombat.c:938-955: ``count = 0x2F`` counted down once per key
# poll; the 47th pass of keyloop presses Space after 46 polls.
COMBAT_PASS_POLLS = 0x2F - 1

# The original's victory (C64 $8352-$8386): ****VICTORY!****'s warbles play
# and the fight closes by itself, back to wherever the party was. No key
# (user ruling 2026-12-02; LairWare Victory, UltimaSpellCombat.c:849-862,
# redraws the map at once). The screen waits out the warbles on a game-time
# timer, sound on or off: the length of the sound u3_victory.
VICTORY_EXIT_DELAY = 3.74


class CombatScreen(BaseScreen):
    """Interactive screen for 11x11 tactical turn-based combat encounters."""

    #: Where spells are cast from here (the Ztats window's spell chips).
    spell_map_type = "combat"

    allows_quick_reference = True

    def __init__(
        self,
        party: Party,
        combat_map: ConflictMap,
        creature_tile: str = "orc",
        asset_mgr: AssetManager | None = None,
        audio: AudioManager | None = None,
        return_screen: BaseScreen | None = None,
        monster_count: int | None = None,
        context_map_id: int | None = None,
        encounter_x: int | None = None,
        encounter_y: int | None = None,
        encounter_tile_walkable: bool | None = None,
        creature_variant: int | None = None,
        dungeon: Any | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.party = party
        self.combat_map = combat_map
        self.creature_tile = creature_tile
        self.asset_mgr = asset_mgr
        self.audio = audio
        self._combat_start_played = False
        # Tab auto-combat waits for the opening warbles to finish when the
        # player is watching (user 2026-12-02); Full Autoplay does not.
        self._await_start_sfx = False

        self.arena = CombatArena(
            party=party,
            combat_map=combat_map,
            creature_tile=creature_tile,
            asset_mgr=asset_mgr,
            monster_count=monster_count,
            context_map_id=context_map_id,
            encounter_x=encounter_x,
            encounter_y=encounter_y,
            encounter_tile_walkable=encounter_tile_walkable,
            creature_variant=creature_variant,
            dungeon=dungeon,
        )

        self.world_renderer = (
            WorldRenderer(asset_mgr) if asset_mgr is not None else None
        )
        self.stats_panel = StatsPanel(asset_mgr=self.asset_mgr)
        # The C64 tiles' turn blink (_c64_turn_blink): whose and since when.
        self._blink_member: int | None = None
        self._blink_clock = 0.0
        # The party panel lights the member whose turn it is: only here.
        self.shows_active_member = True
        self.text_log = TextLog(
            max_lines=5, wrap_width=64, face=getattr(asset_mgr, "ui_font", None),
            history=shared_history(self.party),
        )

        # Nothing is logged when a combat opens; only arena-produced
        # messages are mirrored below.
        for msg in self.arena.log_messages:
            self.text_log.add_message(msg)
        self.arena.log_messages.clear()

        self._prompt_ran_action = False
        self._log_turn_marker()

        # Seconds left of the victory warbles; None until the fight is won.
        self._victory_exit_timer: float | None = None
        self._end_combat_notified = False
        # The monsters (and members) a blow kills, drawn until its burst
        # ends.
        self.dying_monsters: list[dict[str, Any]] = []
        # The blow being shown (combat.fx): "player" while an action's
        # timeline plays, "monsters" while the monsters' turns do.
        self._anim_stage: str | None = None
        self._timeline: fx.FxTimeline | None = None
        # The last action's and the last monster round's steps.
        self.last_fx: list[fx.FxStep] = []
        self.last_monster_fx: list[fx.FxStep] = []
        self.auto_combat: bool = False
        self.auto_combat_interval: float = AUTO_COMBAT_INTERVAL
        self._auto_combat_timer: float = 0.0
        # The member command wait's idle count (UltimaSpellCombat.c:938-970),
        # in game time: polls waited, and whose wait it is.
        from py_exodus.world.realtime import PollClock

        self._idle_clock = PollClock()
        self._idle_polls = 0
        self._idle_member: int | None = None
        # Combat Z shown; the member passes when Ztats is closed.
        self._ztats_pass_pending = False

    @property
    def active_party_member(self) -> PartyMember | None:
        """Return currently active party member taking turn in combat."""
        return self.party.get_member(self.arena.active_party_member_idx)

    def _log_turn_marker(self) -> None:
        """PLAYABILITY AFFORDANCE (task 6, 2026-11-14) — NOT message parity.

        GBC shows whose turn it is with the blink cursor + member stat
        window (GBC battle2.c:297, battle.c:262) and logs no text. py-exodus's
        combat channel is the text log, so
        the marker line names the active member once per event: at combat
        start, after a consuming action advances (or rolls) the turn, and
        whenever a non-consuming action or disarmed prompt returns the
        turn to the same member. Never called per-frame."""
        if self.arena.is_finished:
            return
        member = self.active_party_member
        if member is not None:
            self.text_log.add_message(f"{member.name}'s turn.")

    def on_enter(self) -> None:
        super().on_enter()
        # Tab/F2 auto-combat is remembered on the manager (the sidebar shows
        # it) and carries into each new fight. Full Autoplay fights its own
        # way and does not switch it on.
        if self.manager is not None and getattr(self.manager, "auto_combat_enabled", False):
            self.auto_combat = True
        # Back from the Book or a quick-reference card: the member's command
        # wait starts its count afresh (UltimaSpellCombat.c:938), as after
        # any key; the key that opened the card never reached this screen.
        self._reset_idle()
        if self.arena.is_finished and self.arena.is_defeat and not self.overlay_return:
            # The last member died as the fight opened (the first round's
            # poison): no round ends to print the dismissal prompt.
            self.text_log.add_message("Press Enter to continue.")
        if self.audio is not None and not self.overlay_return:
            # The fight's song (C64 $7F6B, UltimaSpellCombat.c:918), paused
            # under the opening warbles below. (Back from the Book: as it
            # was, silent after a victory.)
            self.play_song(sfx.SONG_COMBAT)
            if not self._combat_start_played:
                # The board drawn, the fight begins: the original's warbles
                # ($7F59-$7F68).
                self._combat_start_played = True
                self._await_start_sfx = bool(self.audio.play_sfx(sfx.COMBAT_START))

    def on_exit(self) -> None:
        super().on_exit()
        if self.audio is not None and not self.covered:  # the Book keeps it
            self.audio.stop_music()

    def awaits_command(self) -> bool:
        """A member's command is waited for: not while a blow plays out, and
        not in a fight the computer plays."""
        return super().awaits_command() and not (
            self._opening() or self.auto_combat or self._anim_stage is not None or self.arena.is_finished
        )

    def _opening(self) -> bool:
        """The opening sound is still playing and is waited for: no member
        is marked and no command is taken (update ends the wait)."""
        from py_exodus.world import realtime

        return bool(self._await_start_sfx) and not realtime.autoplay_on(self)

    def _toggle_auto_combat(self) -> None:
        self.auto_combat = not self.auto_combat
        self._auto_combat_timer = 0.05
        # The player's choice is kept for the fights to come; Full
        # Autoplay's own Tab is for this fight only.
        if self.manager is not None and not getattr(self.manager, "autoplay_enabled", False):
            self.manager.auto_combat_enabled = self.auto_combat
        self.text_log.add_message(
            "Auto-combat ON." if self.auto_combat else "Auto-combat OFF."
        )

    @property
    def waiting(self) -> str:
        state = super().waiting
        if state == "closed":
            return state
        if self.stats_panel.inspect_index is not None:
            return "view"
        if self._anim_stage is not None or self.victory_exit_pending:
            return "playing"
        if self.arena.is_finished:
            return "view"  # a lost fight: Return, Space or Esc closes it
        return state

    def handle_event(self, event: pygame.event.Event) -> None:
        # Mouse wheel scrolls the shared text log back through history
        # (the wheel is never a combat command).
        if event.type == pygame.MOUSEWHEEL:
            self.text_log.handle_wheel(event)
            return

        if event.type != pygame.KEYDOWN:
            return
        # Any key ends the member's command wait (GetKeyMouse, then the
        # next wait starts at count = 0x2F again; UltimaSpellCombat.c:938).
        self._reset_idle()

        # Tab/F2 switch auto-combat at any moment of a player's fight: during
        # a blow's playback or at a prompt too (user 2026-12-02: with
        # auto-combat on, a playback is nearly always running and swallowed
        # it). Full Autoplay's own Tab keeps the old path below.
        if event.key in (pygame.K_TAB, pygame.K_F2) and not getattr(
            self.manager, "autoplay_enabled", False
        ):
            self._toggle_auto_combat()
            return

        # Esc switches a player's auto-combat off at any moment too: below
        # the playback's swallow it almost never arrived.
        if (
            self.auto_combat
            and event.key == pygame.K_ESCAPE
            and not getattr(self.manager, "autoplay_enabled", False)
        ):
            self.auto_combat = False
            if self.manager is not None:
                self.manager.auto_combat_enabled = False
            self.text_log.add_message("Auto-combat OFF.")
            return

        # The fight's opening warbles are played to their end before the
        # first key is read (C64 $7F59-$7F68, then the key wait): no
        # command until then. Full Autoplay never waits on a sound.
        if self._opening():
            return

        # LairWare DoStats (UltimaMacIF.c:1385-1395): Ztats is modal; the
        # key that ends it, any key, is swallowed.
        if self.stats_panel.inspect_index is not None:
            self.stats_panel.inspect_index = None
            if self._ztats_pass_pending:
                # Combat Z reaches ``goto plrdone`` only now
                # (UltimaSpellCombat.c:1066-1069).
                self._ztats_pass_pending = False
                try:
                    self._execute_action(Action.end_turn())
                except PartyDeathException:
                    self.check_party_death()
            return

        if self._anim_stage is not None:
            # The key that skips a blow's playback is swallowed: it never
            # also acts (a Space would pass the next member's turn) or
            # dismisses (a wipe's Enter would end the game unseen).
            self.flush_animations()
            # A command letter typed ahead is the exception: with the A
            # swallowed, the arrow after it walked the member toward the
            # monsters instead of attacking. Full Autoplay keeps the swallow.
            from py_exodus.world import realtime

            typed_ahead = (
                (getattr(event, "unicode", "") or "").isalpha()
                and self._anim_stage is None
                and not self.arena.is_finished
                and not self.auto_combat
                and not self.text_log.is_waiting_for_input
                and not realtime.autoplay_on(self)
            )
            if not typed_ahead:
                return

        # If waiting for prompt input (e.g. Direction or Spell code)
        if self.text_log.is_waiting_for_input:
            self._prompt_ran_action = False
            self.text_log.handle_event(event)
            if (
                not self.text_log.is_waiting_for_input
                and not self._prompt_ran_action
            ):
                # The prompt was disarmed without executing an action ("Not
                # a spell!", invalid direction/member cancel, ESC, a
                # silent out-of-range menu letter): the turn returns to the
                # same member — mark it (playability affordance, task 6).
                self._log_turn_marker()
            return

        # The cheat menu (GBC cheat.c:768-825 docheat): F10 opens it.
        # Every cheat starts off and is never saved (user 2026-12-09: no
        # --debug flag; the menu itself is the opt-in).
        if event.key == pygame.K_F10:
            debug.open_cheat_menu(self.text_log, self.party)
            return

        # A won fight closes by itself after the warbles (update); a key
        # meanwhile is ignored, as the original's synchronous warble ignores
        # it. A wipe waits for Enter/Space/Esc (LairWare CheckAllDead's
        # WaitKeyMouse, UltimaMain.c:2786-2812).
        # Any other finish (never expected) takes a key too, so it can never
        # hold the screen.
        if self.arena.is_finished:
            if not self.arena.is_victory:
                self._notify_end_combat()
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE):
                    if self.arena.is_defeat or self.party.is_party_dead():
                        self._handle_defeat_exit()
                    else:
                        self.exit_screen()
            return

        # PageUp/PageDown always scroll the text log back (arrow keys scroll
        # only inside the log's own prompt handling, when they cannot act as
        # direction/command answers).
        if self.text_log.handle_scroll_key(event.key):
            return

        if event.key in (pygame.K_TAB, pygame.K_F2):
            self._toggle_auto_combat()
            return

        if self.auto_combat and event.key == pygame.K_ESCAPE:
            self.auto_combat = False
            if self.manager is not None:
                self.manager.auto_combat_enabled = False
            self.text_log.add_message("Auto-combat OFF.")
            return

        if event.key == pygame.K_z:
            # LairWare combat Z (UltimaSpellCombat.c:1066-1069): ``Stats(1,
            # chnum + 1)`` shows the active member (no question), then
            # ``goto plrdone``: that member's turn is over once the modal
            # stats are closed (the pass runs in the close branch above).
            idx = self.arena.active_party_member_idx
            if self.party.get_member(idx) is None:
                return
            from py_exodus.screens.member_prompts import show_ztats

            show_ztats(self.text_log, self.stats_panel, self.party, idx)
            self._ztats_pass_pending = True
            return

        self.text_log.begin_command()
        # Standard combat keys
        active_member = self.active_party_member
        if active_member is None:
            return

        # The whole key pipeline sits inside the PartyDeathException
        # catch: a tile-effect wipe mid-move ends up here.
        try:
            self._on_combat_key(event)
        except PartyDeathException:
            self.check_party_death()

    def _on_combat_key(self, event: pygame.event.Event) -> None:
        # Movement keys (Arrow keys and Keypad)
        if event.key in (pygame.K_UP, pygame.K_KP8):
            self._execute_action(Action.move(Direction.NORTH))
        elif event.key in (pygame.K_DOWN, pygame.K_KP2):
            self._execute_action(Action.move(Direction.SOUTH))
        elif event.key in (pygame.K_LEFT, pygame.K_KP4):
            self._execute_action(Action.move(Direction.WEST))
        elif event.key in (pygame.K_RIGHT, pygame.K_KP6):
            self._execute_action(Action.move(Direction.EAST))
        elif event.key == pygame.K_SPACE:
            # Space passes, as everywhere (the 1983 card; user ruling
            # 2026-12-04: P is no longer a second pass key).
            self._execute_action(Action.pass_turn())
        elif event.key == pygame.K_a:  # Attack command
            self._prompt_attack()
        elif event.key == pygame.K_c:  # Cast command
            self._prompt_cast()
        elif event.key == pygame.K_n:  # Negate time: the active member's powder, turn over
            self._negate_time()
        elif event.key == pygame.K_r:  # Ready weapon
            self._prompt_ready_weapon()
        elif event.key == pygame.K_w:  # Wear armor
            self._prompt_wear_armor()
        elif pygame.K_a <= event.key <= pygame.K_z and event.key != pygame.K_v:
            # Any other letter: "NOT USABLE CMD!" and the WHAT? beep ($FE),
            # and the member keeps the turn (C64 $8157-$8171, back to the
            # same member's key wait at $7FCB; UltimaSpellCombat.c:1070-1072).
            # (V is the Volume toggle there, which py-exodus's combat lacks.)
            self.text_log.add_message(c64_text.NOT_USABLE_CMD)
            self.what_tone()

    def _negate_time(self) -> None:
        """LairWare combat N (UltimaSpellCombat.c:1057-1060, ``NegateTime(1,
        chnum + 1)``): the member whose turn it is burns one of their own
        powders and time stops for 10 turns; with none of their own the
        log reads NONE LEFT!. Either way the turn is over (``goto
        plrdone``). User ruling 2026-12-08."""

        pm = self.active_party_member
        if pm is None:
            return
        if debug.CHEATS.supplies or getattr(pm, "powder", 0) > 0:
            if not debug.CHEATS.supplies:  # SUPPLIES: powder never runs out
                pm.powder -= 1
            self.text_log.add_message("NEGATE TIME!")  # C64 $8110
            self.party.time_stopped = 10
        else:
            self.text_log.add_message("NEGATE TIME!\nNONE LEFT!")  # $8110, $5F74
        self._execute_action(Action.end_turn())

    def _prompt_attack(self) -> None:
        """Prompt active member for attack direction."""
        active = self.active_party_member
        if not active:
            return

        def _on_dir(d_str: str) -> None:
            d = Direction.from_name_or_key(d_str)
            if d is None:
                return  # GetDirection(1): no direction, no attack (UltimaSpellCombat.c:1289-1291)
            self._execute_action(Action.attack(d))

        # C64 $8188: the readied weapon's name, `` ATTACK``, ``DIR-``
        # (LairWare CombatAttack, UltimaSpellCombat.c:1282-1287).
        self.text_log.prompt(
            f"{weapon_name(getattr(active, 'weapon', None))} ATTACK DIR-",
            callback=_on_dir, single_char=True,
            tag="attack:direction",
        )

    def _prompt_cast(self) -> None:
        """C in battle, the C64 way: ``CAST SPELL!`` and the active member
        casts (no member prompt), then ``SPELL TYPE W/C-`` for a Druid or
        Ranger and ``WIZARD SPELL-`` / ``CLERIC SPELL-`` for the letter from
        the spell book. No spell menu is shown (USER RULING 2026-12-02); a
        key outside A-P asks again. ``M.P. TOO LOW!`` refuses at the letter,
        and ``NOT A MAGE!`` at once: no MP is spent, but the turn is (C64
        $53F5, $5355; USER RULING 2026-12-28). A spell
        barred in battle is cast anyway and FAILED!s, its MP and the turn
        spent (C64, USER RULING 2026-12-04). Then ``DIRECT-`` or ``HEAL WHOM?-`` (and
        the other restoring prompts) as the spell needs. Fixed letters (USER
        RULING 2026-11-15: B is always APPAR UNEM)."""
        active = self.active_party_member
        if not active:
            return

        char = active.character
        # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): debug cheat
        # harness (GBC cheat.c:414-825) -- FULL MP tops the caster up at the
        # combat cast prompt open (same hook as the other three screens).
        debug.apply_full_mp(active)
        types = get_castable_spell_types(char.profession)
        if not types:
            self._botched_cast(NOT_A_MAGE)
            return
        self.text_log.add_message(COMBAT_CAST)

        def _refuse(message: str) -> None:
            # Pre-execution refusal: nothing spent, the turn stays.
            self.text_log.add_message(message)

        def _on_spell(found_spell: Spell) -> None:
            # The MP refusal comes at the letter, before any direction or
            # target (F2 AMENDMENT 2026-11-15); the FULL MP cheat skips it.
            if not debug.CHEATS.full_mp and char.mp < found_spell.cost:
                self._botched_cast(MP_TOO_LOW)
                return

            def _gather(prompt_spell: Spell, cleric: Spell | None = None) -> None:
                """The target or direction the (cleric) spell needs."""
                if not castable_here(prompt_spell, "combat"):
                    # Barred in battle: the MP goes and it FAILED!s, the turn
                    # spent, no direction or target asked (C64, USER RULING
                    # 2026-12-04).
                    self._execute_action(Action.cast(found_spell, cleric_spell=cleric))
                elif prompt_spell in DIRECTIONAL_SPELLS:
                    def _on_dir(d_str: str) -> None:
                        d = Direction.from_name_or_key(d_str)
                        if d is None:
                            self.text_log.add_message(FAILED)
                            return
                        self._execute_action(
                            Action.cast(found_spell, direction=d, cleric_spell=cleric))

                    self.text_log.prompt(DIRECTION_PROMPT, callback=_on_dir, single_char=True, tag="cast:direction")
                elif prompt_spell in TARGETED_MEMBER_SPELLS:
                    def _on_target(target_str: str) -> None:
                        try:
                            t_idx = int(target_str.strip()) - 1
                            target_m = self.party.get_member(t_idx)
                        except ValueError:
                            target_m = None
                        if target_m is None:
                            self.text_log.add_message(FAILED)
                            return
                        self._execute_action(
                            Action.cast(found_spell, target_member=target_m, cleric_spell=cleric))

                    self.text_log.prompt(
                        TARGET_PROMPTS[prompt_spell], callback=_on_target, single_char=True,
                        tag="cast:target")
                else:
                    self._execute_action(Action.cast(found_spell, cleric_spell=cleric))

            if found_spell == Spell.FAL_DIVI:
                # LairWare case 9 (UltimaSpellCombat.c:231-235): the same
                # caster picks a cleric letter; ProcessMagic charges its MP
                # and casts it, and the turn is spent (ledger P-20).
                ask_letter(self.text_log, "cleric", "combat", lambda c: _gather(c, c), _refuse)
            else:
                _gather(found_spell)

        ask_discipline(
            self.text_log, types,
            lambda discipline: ask_letter(self.text_log, discipline, "combat", _on_spell, _refuse),
        )

    def _botched_cast(self, message: str) -> None:
        """The message, the error buzz, and the turn is over (C64 $5207)."""
        self.text_log.add_message(message)
        self.error_tone()
        self._execute_action(Action.end_turn())

    def _prompt_ready_weapon(self) -> None:
        """Prompt active member to ready a weapon (A-P)."""
        active = self.active_party_member
        if not active:
            return

        # C64 $8128 READY A WEAPON!, then $6548 WEAPON- for the active
        # member (LairWare combat R: ReadyWeapon(chnum, 0)).
        self.text_log.add_message("READY A WEAPON!")

        def _on_weap(w_code: str) -> None:
            c = w_code.strip().upper()
            if not c:
                return
            ok, line = ready_answer(active, c, self.asset_mgr)
            self.text_log.add_message(line)
            if ok:
                self._execute_action(Action.end_turn())
            else:
                self.error_tone()  # Not owned / not allowed (UltimaMain.c:2216-2233)

        self.text_log.add_paged(
            owned_weapon_rows(active),
            lambda: self.text_log.prompt("WEAPON-", callback=_on_weap, single_char=True, tag="ready:weapon"),
            answers=True,
        )

    def _prompt_wear_armor(self) -> None:
        """Prompt active member to wear armor (A-H)."""
        active = self.active_party_member
        if not active:
            return

        # The C64 has no W in battle (NOT USABLE CMD!); the port keeps it,
        # in the overworld's words ($68A5 ARMOUR-).

        def _on_arm(a_code: str) -> None:
            c = a_code.strip().upper()
            if not c:
                return
            ok, line = wear_answer(active, c, self.asset_mgr)
            self.text_log.add_message(line)
            if ok:
                self._execute_action(Action.end_turn())
            else:
                self.error_tone()  # Not owned / not allowed (UltimaMain.c:2482-2499)

        self.text_log.add_paged(
            owned_armour_rows(active),
            lambda: self.text_log.prompt("ARMOUR-", callback=_on_arm, single_char=True, tag="wear:armour"),
            answers=True,
        )

    def _execute_action(self, action: Action) -> None:
        """Execute player action in CombatArena and sequence visual FX / monster turns."""
        if self._anim_stage is not None:
            self.flush_animations()

        self.last_fx = []
        p_idx = self.arena.active_party_member_idx

        # Snapshot living monsters to keep dying monsters visible during hit
        # animations.
        monsters_before = [
            {"tile": m.tile, "name": m.name, "x": m.x, "y": m.y, "obj": m}
            for m in self.arena.monsters if not m.is_dead
        ]

        res = self.arena.execute_player_action(p_idx, action)
        self._prompt_ran_action = True

        current_living_objs = {m for m in self.arena.monsters if not m.is_dead}
        pending_dying = [
            {
                "tile": mb["tile"],
                "name": mb["name"],
                "x": mb["x"],
                "y": mb["y"],
            }
            for mb in monsters_before
            if mb["obj"] not in current_living_objs
        ]

        # The monsters this action kills stay drawn until their burst ends
        # (LairWare DamageMonster takes the tile off after ShowHit).
        self.dying_monsters = pending_dying

        if action.type == ActionType.CAST:
            # Flashriek's sparkle and warble under the inverted board, then
            # the bolt and its burst, a burst per monster a field spell
            # strikes, or FAILED! (combat.fx). Logs and the monsters wait
            # for the timeline.
            resolved_spell = resolve_spell(getattr(action, "spell", None))
            if self._start_fx(fx.spell_steps(res.spell_res, resolved_spell), "player"):
                return

        elif action.type == ActionType.ATTACK:
            # CombatAttack (UltimaSpellCombat.c:1276-1352): the slot's warble
            # $FD($E0 + 8 * slot, 6), the missile of a missile weapon, then
            # the red ball (0x7A, every weapon) on the target and $F7 when
            # the blow lands. A non-Exotic swing in the Castle of Death
            # flies and MISSES ($8241).
            steps = fx.attack_steps(p_idx, res.attack_res, bool(res.attack_refused), fx.FIRE_TILE)
            if self._start_fx(steps, "player"):
                return

        elif self.audio is not None and action.type == ActionType.MOVE:
            # A step is two footstep ticks ($7C8B); a refused one is
            # INVALID MOVE!'s error buzz ($809E).
            self.audio.play_sfx(sfx.WALK if res.success else sfx.ERROR)

        self._complete_pending_action()

    # --- The blow's timeline (combat.fx) -----------------------------------
    def _fx_budget(self) -> float | None:
        """Autoplay never waits on a sound (user 2026-12-02): a timeline
        squeezes into one autoplay step; otherwise it takes its own time."""
        return fx.autoplay_budget(self, float(self.auto_combat_interval))

    def _fx_sound_on(self) -> bool:
        """Whether the steps wait for their sounds (fx.waits_for_sound)."""
        return fx.waits_for_sound(self)

    def _sound_length(self, name: str) -> float:
        return fx.sound_length_of(self.audio, name)

    def _start_fx(self, steps: list[fx.FxStep], stage: str) -> bool:
        """Play ``steps``; the stage ("player" or "monsters") goes on when
        they end. False (nothing started) for no steps."""
        if stage == "player":
            self.last_fx = list(steps)
        else:
            self.last_monster_fx = list(steps)
        if not steps:
            return False
        self._timeline = fx.FxTimeline(
            steps, self._sound_length, sound_on=self._fx_sound_on(), budget=self._fx_budget()
        )
        self._anim_stage = stage
        finished, started = self._timeline.start()
        self._on_fx_steps(finished, started)
        if self._timeline is not None and self._timeline.done:
            self._end_fx()
        return True

    def _on_fx_steps(self, finished: list[fx.FxStep], started: list[fx.FxStep]) -> None:
        for step in started:
            if step.kind == "log" and step.text:
                self.text_log.add_message(step.text)
            if step.sound and step.starts and self.audio is not None:
                self.audio.play_sfx(step.sound)
        for step in finished:
            if step.kind == "burst" and step.pos is not None:
                # The ball comes off and the damage lands: a monster or
                # member it killed leaves the board.
                self.dying_monsters = [
                    d for d in self.dying_monsters if (d["x"], d["y"]) != tuple(step.pos)
                ]

    def _end_fx(self) -> None:
        stage = self._anim_stage
        self._timeline = None
        self._anim_stage = None
        self.dying_monsters = []
        if stage == "player":
            self._complete_pending_action()
        elif stage == "monsters":
            self._finish_round()

    def _complete_pending_action(self) -> None:
        """Finish an action after its visual phase: flush logs, run the
        monsters' turns (shown in turn) or check the end state."""
        self._anim_stage = None
        self._timeline = None
        self.dying_monsters = []

        for msg in self.arena.log_messages:
            self.text_log.add_message(msg)
        self.arena.log_messages.clear()


        if self.arena.is_party_round_done and not self.arena.is_finished:
            board_before = {
                idx: pos for idx, pos in self.arena.player_positions.items()
                if self.party.get_member(idx) is not None and not self.party.get_member(idx).is_disabled()
            }
            results = self.arena.execute_monster_turns() or []
            if self._start_fx(self._monster_round_steps(results, board_before), "monsters"):
                return
            for msg in self.arena.log_messages:
                self.text_log.add_message(msg)
            self.arena.log_messages.clear()
        self._finish_round()

    def _monster_round_steps(
        self, results: list[Any], board_before: dict[int, tuple[int, int]]
    ) -> list[fx.FxStep]:
        """The monsters' turns as one timeline: each attacker's lines, then
        its sounds, missile and burst, in turn (combat.fx.monster_steps).
        Lines the turns left that no attack carries come last. A member a
        blow kills stays drawn until the burst on them ends."""
        msgs = list(self.arena.log_messages)
        steps: list[fx.FxStep] = []
        for r in results:
            mine = fx.monster_steps(r)
            if mine and mine[0].kind == "log":
                if r.message in msgs:
                    msgs.remove(r.message)
                else:
                    mine = mine[1:]  # its line was not logged
            steps.extend(mine)
        if not steps:
            return []  # nothing to show: the caller logs the lines at once
        self.arena.log_messages.clear()
        steps.extend(fx.FxStep("log", text=m) for m in msgs)
        for idx, pos in board_before.items():
            member = self.party.get_member(idx)
            if member is not None and member.is_dead():
                self.dying_monsters.append({
                    "tile": getattr(member.profession, "tile", "fighter"),
                    "name": str(idx + 1), "x": pos[0], "y": pos[1],
                })
        return steps

    def _finish_round(self) -> None:
        """The action and any monster turns shown: check the fight's end
        and mark whose turn it is."""
        self._anim_stage = None
        self._timeline = None

        # Check end states. There is no fled outcome: a fight ends in
        # victory or defeat. The chest/frigate placement already happened in
        # CombatArena._handle_victory.
        if self.arena.is_finished:
            if self.arena.is_victory:
                self.text_log.add_message("****VICTORY!****")  # C64 $835A
                self._victory_exit_timer = VICTORY_EXIT_DELAY
                if self.audio is not None:
                    # The original's victory: the music stops for
                    # ****VICTORY!****'s warbles ($8352-$8386; LairWare
                    # Victory, UltimaSpellCombat.c:850), then the place's
                    # song starts again (here when the fight closes, by
                    # itself once they end: update). It
                    # plays no fanfare (user ruling 2026-12-01: the
                    # original's music at the original's triggers).
                    self.audio.stop_music()
                    self.audio.play_sfx(sfx.VICTORY)
            elif self.arena.is_defeat:
                # A wipe prints nothing of its own; "Press Enter to continue."
                # is the dismissal prompt only.
                self.text_log.add_message("Press Enter to continue.")

        # Turn marker (playability affordance, task 6 — see
        # _log_turn_marker): after an executed action exactly one of a
        # member advance, a round rollover, or a non-consuming
        # return-to-actor has happened; each is one turn-begin event,
        # marked once. A finished battle has no active turn to mark.
        if not self.arena.is_finished:
            self._log_turn_marker()

    def flush_animations(self) -> None:
        """Synchronously complete any pending animation stage: the steps
        not yet shown are skipped, their sounds asked for at once (one
        event, played in order) and their lines logged."""
        guard = 0
        while self._timeline is not None and guard < 100:
            guard += 1
            rest = self._timeline.skip()
            self._on_fx_steps(rest, rest)
            self._end_fx()
        if self._anim_stage is not None:  # a stage with no timeline left
            stage, self._anim_stage = self._anim_stage, None
            if stage == "player":
                self._complete_pending_action()
            elif stage == "monsters":
                self._finish_round()
        self.dying_monsters = []

    def _notify_end_combat(self) -> None:
        """At battle end the returning screen's ``end_combat(won)`` runs — its
        post-battle bookkeeping happens exactly once.
        Only screens that implement the hook (DungeonScreen) react.
        """
        if self._end_combat_notified:
            return
        self._end_combat_notified = True
        hook = getattr(self.return_screen, "end_combat", None)
        if callable(hook):
            hook(self.arena.is_victory)

    def _handle_defeat_exit(self) -> None:
        """Handle wipeout defeat: combat ends as a loss → game over, with no
        revival and no extra log message."""
        self.check_party_death()

    def update(self, dt: float) -> None:
        self._blink_clock += dt
        # The wind does not blow in a fight: the C64 calls it only from the
        # main loop's key wait ($509D), never in combat (user ruling
        # 2026-12-05; LairWare's gUpdateWhere 3 kept it running).
        from py_exodus.world import realtime

        if self.arena.is_victory and self.arena.is_finished and self._anim_stage is None:
            self._victory_exit(dt)
            return
        if not realtime.autoplay_on(self):
            # Autoplay sets its own step here each step; once it is off,
            # Tab auto-combat goes back to its own pace.
            self.auto_combat_interval = AUTO_COMBAT_INTERVAL
        if self._timeline is not None:
            # Game time, as the sounds run: autoplay squeezes a timeline
            # through its budget (_fx_budget), never by running it faster.
            finished, started = self._timeline.advance(dt)
            self._on_fx_steps(finished, started)
            if self._timeline is not None and self._timeline.done:
                self._end_fx()

        self._combat_idle(dt)

        if self._await_start_sfx and (
            realtime.autoplay_on(self)
            or self.audio is None
            or not getattr(self.audio, "sfx_busy", lambda: False)()
        ):
            self._await_start_sfx = False
        if (
            self.auto_combat
            and not self._await_start_sfx
            and self._anim_stage is None
            and not self.arena.is_finished
            and not self.text_log.is_waiting_for_input
            and self.stats_panel.inspect_index is None
        ):
            self._auto_combat_timer -= dt
            if self._auto_combat_timer <= 0:
                self._auto_combat_timer = self.auto_combat_interval
                action = choose_auto_combat_action(
                    self.arena,
                    self.arena.active_party_member_idx,
                    self.asset_mgr,
                    # Full Autoplay leaves the free Repond/Pontori to the
                    # caster furthest behind in XP; the player's own
                    # auto-combat keeps LairWare's order.
                    prefer_low_xp_free_spell=realtime.autoplay_on(self),
                )
                if action.type == ActionType.MOVE:  # the one that prints itself first
                    self.text_log.begin_command()
                try:
                    self._execute_action(action)
                except PartyDeathException:
                    self.check_party_death()

    @property
    def victory_exit_pending(self) -> bool:
        """A won fight waiting out its warbles before it closes itself."""
        return self.arena.is_finished and self.arena.is_victory and not self.is_finished

    def _victory_exit(self, dt: float) -> None:
        """Count the victory warbles down, then leave as the old Enter did.
        The C64's warble is synchronous, so nothing else (wind included)
        runs while it plays; the dying monsters' fx still finish."""
        if self.is_finished:
            return
        if self._victory_exit_timer is None:  # won without the action path
            self._victory_exit_timer = VICTORY_EXIT_DELAY
        from py_exodus.world import realtime

        if realtime.autoplay_on(self):
            # Autoplay never waits on a sound (user 2026-12-02): the fight
            # closes after one autoplay step, the warble plays on or is cut.
            step = getattr(self.manager, "autoplay_step_interval", None) or 0.0
            self._victory_exit_timer = min(self._victory_exit_timer, step)
        self._victory_exit_timer -= dt
        if self._victory_exit_timer > 0:
            return
        self._victory_exit_timer = 0.0
        self.dying_monsters.clear()
        self._notify_end_combat()
        self.exit_screen()

    def _reset_idle(self) -> None:
        self._idle_clock = type(self._idle_clock)()
        self._idle_polls = 0

    def _combat_idle(self, dt: float) -> None:
        """LairWare's member command wait (UltimaSpellCombat.c:938-970)::

            count = 0x2F;
            keyloop: ... count--;
            if (count == 0) { gKeyPress = ' '; }
            else { if (GetKeyMouse(0) == FALSE) goto keyloop; }

        46 polls of 5/60 s (about 3.8 s of game time) with no key and the
        active member passes (user ruling 2026-11-25, ledger B-22). Never
        inside a prompt (direction, spell, target, ready/wear), under Ztats,
        during an animation or the fight's opening sound, with auto-combat
        or under autoplay."""
        from py_exodus.world import realtime

        idx = self.arena.active_party_member_idx
        waiting = (
            self._anim_stage is None
            # The fight's opening warbles come first (C64 $7F59-$7F68, played
            # before the first key wait): the count starts when they end, so
            # the first member's turn is not gone by then.
            and not self._await_start_sfx
            and not self.arena.is_finished
            and not self.text_log.is_waiting_for_input
            and self.stats_panel.inspect_index is None
            and not self.auto_combat
            and not realtime.autoplay_on(self)
            and self.active_party_member is not None
        )
        if not waiting or idx != self._idle_member:
            self._idle_member = idx if waiting else None
            self._reset_idle()
            if not waiting:
                return
        self._idle_polls += self._idle_clock.polls(dt)
        if self._idle_polls >= COMBAT_PASS_POLLS:
            self._reset_idle()
            self.handle_event(realtime.space_event())

    def render(self, surface: pygame.Surface) -> None:
        surface.fill(EGA_BLACK)
        w, h = surface.get_width(), surface.get_height()
        scale = 3 if w >= 640 else 1
        v_size = 176 * scale

        # Render 11x11 viewport into standard 176x176 buffer
        temp_v = pygame.Surface((176, 176))
        if self.world_renderer is not None:
            self.world_renderer.render_viewport(
                temp_v,
                self.arena.combat_map,
                center_x=5,
                center_y=5,
                dest_pos=(0, 0),
            )
        else:
            self._render_grid_fallback(temp_v)

        self._render_monsters(temp_v)
        self._render_players(temp_v)
        self._apply_flash_invert(temp_v)
        self._render_combat_fx(temp_v)

        self.party.active_member_index = self.arena.active_party_member_idx

        if scale > 1:
            scaled_v = pygame.transform.scale(temp_v, (v_size, v_size))
            surface.blit(scaled_v, (0, 0))

            # Right Sidebar (Party Stats) at native high resolution
            self._render_stats_panel(
                surface,
                pygame.Rect(v_size, 0, w - v_size, h),
            )

            # Bottom HUD Text Log at native resolution
            self.text_log.render(
                surface,
                rect=log_rect(w, h, v_size),
                draw_border=True,
                ready=self.awaits_command(),
            )
        else:
            surface.blit(temp_v, (0, 0))

            self._render_stats_panel(
                surface,
                pygame.Rect(176, 0, w - 176, h),
            )

            log_h = max(24, h - 176)
            self.text_log.render(
                surface,
                rect=pygame.Rect(0, 176, 176, log_h),
                draw_border=True,
            )
        self._render_ztats(surface, v_size)

    def _render_combat_fx(self, surface: pygame.Surface) -> None:
        """The step showing: the ball on its square of a missile's flight
        (Shoot, one square per DrawMapPause), or the burst on its target."""
        timeline = self._timeline
        step = timeline.current if timeline is not None else None
        if step is None:
            return
        if step.kind == "missile" and step.path:
            i = min(len(step.path) - 1, int(timeline.progress() * len(step.path)))
            self._blit_ball(surface, step.path[i], step.tile)
        elif step.kind == "burst" and step.pos is not None:
            self._blit_ball(surface, step.pos, step.tile)

    def _blit_ball(self, surface: pygame.Surface, pos: tuple[int, int], tile: str) -> None:
        if self.asset_mgr is not None:
            try:
                img = self.asset_mgr.get_tile_surface(tile)
                if img is not None:
                    surface.blit(img, (pos[0] * TILE_SIZE, pos[1] * TILE_SIZE))
                    return
            except Exception:
                pass
        draw_hit_orb(
            surface,
            (pos[0] * TILE_SIZE + TILE_SIZE // 2, pos[1] * TILE_SIZE + TILE_SIZE // 2),
            HIT_ORB_COLOURS.get(tile, HIT_ORB_COLOURS["fire"]),
        )

    @property
    def flash_active(self) -> bool:
        """The board is inverted: a cast's sound, or a monster's spell."""
        step = self._timeline.current if self._timeline is not None else None
        return step is not None and step.kind == "flash"

    def _apply_flash_invert(self, surface: pygame.Surface) -> None:
        """Invert viewport colors for classic spellcasting screen flash."""
        if self.flash_active:
            invert(surface)

    def _render_monsters(self, surface: pygame.Surface) -> None:
        font = get_hud_font(size=12)
        for m in self.arena.monsters:
            if m.is_dead:
                continue
            px = m.x * TILE_SIZE
            py = m.y * TILE_SIZE
            # Attempt tile blit if asset_mgr available
            blitted = False
            if self.asset_mgr is not None:
                try:
                    # Always the base tile: no variant art (user 2026-12-04).
                    t_img = self.asset_mgr.get_tile_surface(m.tile)
                    if t_img is not None:
                        surface.blit(t_img, (px, py))
                        blitted = True
                except Exception:
                    pass

            if not blitted:
                rect = pygame.Rect(px + 1, py + 1, TILE_SIZE - 2, TILE_SIZE - 2)
                pygame.draw.rect(surface, EGA_BRIGHT_RED, rect)
                txt = font.render(m.name[:1], True, EGA_WHITE)
                surface.blit(txt, (px + 3, py + 1))

        # Render dying monsters during their hit burst / attack animation
        for dm in self.dying_monsters:
            px = dm["x"] * TILE_SIZE
            py = dm["y"] * TILE_SIZE
            blitted = False
            if self.asset_mgr is not None:
                try:
                    t_img = self.asset_mgr.get_tile_surface(dm["tile"])
                    if t_img is not None:
                        surface.blit(t_img, (px, py))
                        blitted = True
                except Exception:
                    pass

            if not blitted:
                rect = pygame.Rect(px + 1, py + 1, TILE_SIZE - 2, TILE_SIZE - 2)
                pygame.draw.rect(surface, EGA_BRIGHT_RED, rect)
                txt = font.render(dm["name"][:1], True, EGA_WHITE)
                surface.blit(txt, (px + 3, py + 1))

    def _c64_tiles(self) -> bool:
        return str(getattr(self.asset_mgr, "tileset", None) or "").lower() == "c64"

    def _c64_turn_blink(self, p_idx: int) -> bool:
        """True while the active member's tile gives way to the tile under it.

        C64 $7FC7-$7FE9 (as LairWare's key loop, UltimaSpellCombat.c:948-957):
        each pass of the turn's key wait adds $40 to $4D (from $C0), and when
        it wraps to 0, one pass in four and the first, the arena gets the
        tile under the member ($99A8,X); the other three the member
        ($99AC,X). A pass is the wait's tick (realtime.SURFACE_TICK_SECONDS),
        counted from when the turn came to this member."""
        from py_exodus.world import realtime

        if self._blink_member != p_idx:
            self._blink_member, self._blink_clock = p_idx, 0.0
        return int(self._blink_clock / realtime.SURFACE_TICK_SECONDS) % 4 == 0

    def _render_players(self, surface: pygame.Surface) -> None:
        font = get_hud_font(size=12)
        for p_idx, (px, py) in self.arena.player_positions.items():
            member = self.party.get_member(p_idx)
            if member is None or member.is_disabled():
                continue
            screen_x = px * TILE_SIZE
            screen_y = py * TILE_SIZE
            # The turn's marker shows only while that member can act: not
            # while a blow, a spell or the monsters' moves play out, so its
            # coming back says "your move" (user, 2026-12-20).
            is_active = (
                p_idx == self.arena.active_party_member_idx
                and self._anim_stage is None
                and not self._opening()
                and not self.arena.is_finished
            )
            if is_active and self._c64_tiles() and self._c64_turn_blink(p_idx):
                continue  # the tile under the member shows for this pass

            blitted = False
            if self.asset_mgr is not None and member is not None:
                try:
                    t_name = getattr(member.profession, "tile", "fighter")
                    t_img = self.asset_mgr.get_tile_surface(t_name)
                    if t_img is not None:
                        surface.blit(t_img, (screen_x, screen_y))
                        blitted = True
                except Exception:
                    pass

            if not blitted:
                color = EGA_BRIGHT_GREEN if is_active else EGA_BRIGHT_CYAN
                rect = pygame.Rect(screen_x + 1, screen_y + 1, TILE_SIZE - 2, TILE_SIZE - 2)
                pygame.draw.rect(surface, color, rect)
                char_label = str(p_idx + 1)
                txt = font.render(char_label, True, EGA_BLACK)
                surface.blit(txt, (screen_x + 4, screen_y + 1))

            # Whose turn it is: with the C64 tiles the member blinks as on
            # the C64 (_c64_turn_blink); with the others, a yellow border.
            if is_active and not self._c64_tiles():
                pygame.draw.rect(
                    surface,
                    EGA_YELLOW,
                    pygame.Rect(screen_x, screen_y, TILE_SIZE, TILE_SIZE),
                    1,
                )

    def _render_grid_fallback(self, surface: pygame.Surface) -> None:
        for y in range(COMBAT_HEIGHT):
            for x in range(COMBAT_WIDTH):
                rect = pygame.Rect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                pygame.draw.rect(surface, EGA_DARK_GRAY, rect, 1)
