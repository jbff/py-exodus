"""Shared member-prompt flows used by every screen: ready weapon, wear
armor, and the modify-order exchange.

The overworld, the towns and the dungeon share one member-selection flow,
so it lives in one place. ``turn_callback`` ends the turn when a
selection key finally leaves the flow.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from py_exodus import debug
from py_exodus.audio import cue
from py_exodus.c64_text import NO_SUCH_PLAYER, NONE_LEFT, armour_name, weapon_name
from py_exodus.constants import ArmorType, WeaponType
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.entities.party import Party
    from py_exodus.ui.text_log import TextLog


def _noop() -> None:
    """Default turn callback: no turn is consumed."""
    return None


def _parse_index(raw: str) -> int:
    """Return a 0-based member index from a 1-4 answer, or -1."""
    try:
        idx = int(raw.strip()) - 1
    except ValueError:
        return -1
    return idx


def _prompt_lines(text_log: TextLog, query: str, tag: str, **kwargs) -> None:
    """A C64 prompt that spans lines (``Negate time!`` / ``WHOSE POWD?-``):
    the first lines print, the last one is the prompt."""
    *head, last = query.split("\n")
    for line in head:
        text_log.add_message(line)
    text_log.prompt(last, tag=tag, **kwargs)


def owned_weapon_rows(m) -> list[str]:
    """Port affordance (kept ours): the member's weapons by letter, one to
    a row, so WEAPON- can be answered without the Ztats page."""
    rows = []
    for idx, wt in enumerate(WeaponType):
        cnt = m.weapons.get(wt, 0)
        if wt == WeaponType.NONE or cnt > 0 or m.weapon == wt:
            mark = "*" if m.weapon == wt else (f"({cnt})" if wt != WeaponType.NONE else "")
            rows.append(f"{chr(ord('A') + idx)}-{weapon_name(wt)}{mark}")
    return rows


def owned_armour_rows(m) -> list[str]:
    """Port affordance (kept ours): the member's armour by letter."""
    rows = []
    for idx, at in enumerate(ArmorType):
        cnt = m.armors.get(at, 0)
        if at == ArmorType.NONE or cnt > 0 or m.armor == at:
            mark = "*" if m.armor == at else (f"({cnt})" if at != ArmorType.NONE else "")
            rows.append(f"{chr(ord('A') + idx)}-{armour_name(at)}{mark}")
    return rows


def _allowed(m, kind, getter: str, asset_mgr) -> bool:
    if asset_mgr is None or not hasattr(asset_mgr, getter):
        return True
    d = getattr(asset_mgr, getter)(kind.name.lower())
    return d is None or d.can_use(m.profession)


def ready_answer(m, letter: str, asset_mgr) -> tuple[bool, str]:
    """LairWare ReadyWeapon's answer (UltimaMain.c:2213-2244; C64 $657E,
    $65A6, $65C0): a key outside A-P or an unowned weapon ``NOT OWNED!``,
    one the profession cannot use ``NOT ALLOWED!``, else ``DAGGER READY``."""
    c = (letter or " ")[0].upper()
    kinds = list(WeaponType)
    if not ("A" <= c <= "P"):
        return False, "NOT OWNED!"
    kind = kinds[ord(c) - ord("A")]
    if kind != WeaponType.NONE and not _allowed(m, kind, "get_weapon", asset_mgr):
        return False, "NOT ALLOWED!"
    if not m.ready_weapon(kinds.index(kind), asset_mgr):
        return False, "NOT OWNED!"
    return True, f"{weapon_name(kind)} READY"


def wear_answer(m, letter: str, asset_mgr) -> tuple[bool, str]:
    """LairWare WearArmour's answer (UltimaMain.c:2457-2512; C64 $68FD):
    as :func:`ready_answer`, letters A-H, ``CHAIN READY``."""
    c = (letter or " ")[0].upper()
    kinds = list(ArmorType)
    if not ("A" <= c <= "H"):
        return False, "NOT OWNED!"
    kind = kinds[ord(c) - ord("A")]
    if kind != ArmorType.NONE and not _allowed(m, kind, "get_armor", asset_mgr):
        return False, "NOT ALLOWED!"
    if not m.wear_armor(kinds.index(kind), asset_mgr):
        return False, "NOT OWNED!"
    return True, f"{armour_name(kind)} READY"


def prompt_ready_weapon(
    text_log: TextLog,
    party: Party,
    asset_mgr: object | None,
    turn_callback: Callable[[], None] | None = None,
) -> None:
    """Ready Weapon: member 1-4, then an A-P weapon letter. The turn passes
    once the letter is handled."""
    if turn_callback is None:
        turn_callback = _noop

    def _on_member(m_str: str) -> None:
        idx = _parse_index(m_str)
        m = party.get_member(idx)
        if m is None:
            text_log.add_message(NO_SUCH_PLAYER)
            cue(sfx.ERROR)  # No such player, UltimaMain.c:2201
            turn_callback()  # the turn passes
            return

        def _on_weap(w_code: str) -> None:
            c = w_code.strip().upper()
            if c:
                ok, line = ready_answer(m, c, asset_mgr)
                text_log.add_message(line)
                if not ok:
                    cue(sfx.ERROR)  # Not owned / not allowed, UltimaMain.c:2216-2233
            turn_callback()  # every key ends the turn

        text_log.add_paged(
            owned_weapon_rows(m),
            lambda: text_log.prompt("WEAPON-", callback=_on_weap, single_char=True, tag="ready:weapon"),  # C64 $6548
            answers=True,
        )

    text_log.prompt("Ready for # - ", callback=_on_member, single_char=True, tag="ready:member")  # C64 $6512


def prompt_wear_armor(
    text_log: TextLog,
    party: Party,
    asset_mgr: object | None,
    turn_callback: Callable[[], None] | None = None,
) -> None:
    """Wear Armor: member 1-4, then an A-H armor letter. The turn passes
    once the letter is handled."""
    if turn_callback is None:
        turn_callback = _noop

    def _on_member(m_str: str) -> None:
        idx = _parse_index(m_str)
        m = party.get_member(idx)
        if m is None:
            text_log.add_message(NO_SUCH_PLAYER)
            cue(sfx.ERROR)  # No such player, UltimaMain.c:2467
            turn_callback()  # the turn passes
            return

        def _on_arm(a_code: str) -> None:
            c = a_code.strip().upper()
            if c:
                ok, line = wear_answer(m, c, asset_mgr)
                text_log.add_message(line)
                if not ok:
                    cue(sfx.ERROR)  # Not owned / not allowed, UltimaMain.c:2482-2499
            turn_callback()  # every key ends the turn

        text_log.add_paged(
            owned_armour_rows(m),
            lambda: text_log.prompt("ARMOUR-", callback=_on_arm, single_char=True, tag="wear:armour"),  # C64 $68A5
            answers=True,
        )

    text_log.prompt("Wear for # - ", callback=_on_member, single_char=True, tag="wear:member")  # C64 $6884


def prompt_modify_order(
    text_log: TextLog,
    party: Party,
    turn_callback: Callable[[], None] | None = None,
) -> None:
    """Modify Order, the C64 way (``Modify order!``, ``PLR:-`` twice, then
    ``EXCHANGED!`` or ``ABORTED!``; LairWare ModifyOrder, UltimaMain.c
    :2096-2120). Callers on the overworld/town pass a turn callback.
    """
    text_log.add_message("Modify order!")  # C64 $603D

    def _done() -> None:
        if turn_callback is not None:
            turn_callback()

    def _on_first(p1_str: str) -> None:
        p1 = _parse_index(p1_str)
        if not (0 <= p1 < len(party.members)):
            text_log.add_message("ABORTED!")  # C64 $60D8
            _done()
            return

        def _on_second(p2_str: str) -> None:
            p2 = _parse_index(p2_str)
            if not (0 <= p2 < len(party.members)) or p2 == p1:
                text_log.add_message("ABORTED!")
                _done()
                return
            party.swap_members(p1, p2)
            text_log.add_message("EXCHANGED!")  # C64 $60C6
            _done()

        # Esc takes the turn like any answer (ledger D-03: every dungeon
        # command takes one, cancelled or not).
        text_log.prompt("PLR:-", callback=_on_second, single_char=True, on_cancel=_done, tag="order:second")  # C64 $6065

    text_log.prompt("PLR:-", callback=_on_first, single_char=True, on_cancel=_done, tag="order:first")


def prompt_whose_item(
    text_log: TextLog,
    party: Party,
    query: str,
    attr: str,
    on_spent: Callable[[object], None],
    turn_callback: Callable[[], None] | None = None,
    *,
    command: str,
) -> None:
    """LairWare NegateTime / PeerGem (UltimaMain.c:2122-2159): ask whose
    item, then that member spends one (``Player[rosNum][n] < 1`` -> "None
    left!"). No CheckAlive: a dead member's powder or gem works too. A key
    outside 1-4 just ends the command. The turn passes either way. The
    question is named ``<command>:member`` after the caller's command."""
    if turn_callback is None:
        turn_callback = _noop

    def _on_member(m_str: str) -> None:
        member = party.get_member(_parse_index(m_str))
        if member is not None:
            if debug.CHEATS.supplies:  # the SUPPLIES cheat: never runs out
                on_spent(member)
            elif getattr(member, attr, 0) < 1:
                text_log.add_message(NONE_LEFT)
            else:
                setattr(member, attr, getattr(member, attr) - 1)
                on_spent(member)
        turn_callback()

    _prompt_lines(
        text_log, query, f"{command}:member",
        callback=_on_member, single_char=True, on_cancel=turn_callback,
    )


_HAND_SUPPLIES = {"G": "gems", "K": "keys", "P": "powder", "T": "torches"}


def prompt_hand(text_log: TextLog, party: Party) -> None:
    """LairWare HandEquip (UltimaMain.c:1744-1944): from, to, then
    F(ood)/G(old) with an amount (the taker capped at 9999), E(quipment)
    G/K/P/T with a count (capped at 99), or one W(eapon) B-P / A(rmour) B-H.
    No CheckAlive. More than the giver has is "NOT ENOUGH!", past the cap
    "TOO MUCH!"; the readied weapon or worn armour stays ("IN USE!") unless
    the giver holds another. The turn is taken at the H press."""
    from py_exodus.special_commands import add_item

    def _members(p1: int, p2: int) -> None:
        if p1 == p2:
            cue(sfx.ERROR)  # ErrorTone only (UltimaMain.c:1775-1778)
            return
        giver, taker = party.members[p1], party.members[p2]

        def _move(attr: str, cap: int, raw: str) -> None:
            try:
                value = abs(int(raw.strip() or "0"))  # LW UInputNum: Absolute
            except ValueError:
                value = 0
            # LairWare beeps at both (UltimaMain.c:1799-1807, 1826-1834, 1869-1877).
            if value > getattr(giver, attr):
                text_log.add_message("NOT ENOUGH!")
                cue(sfx.ERROR)
                return
            if getattr(taker, attr) + value > cap:
                text_log.add_message("TOO MUCH!")
                cue(sfx.ERROR)
                return
            setattr(giver, attr, getattr(giver, attr) - value)
            setattr(taker, attr, getattr(taker, attr) + value)
            text_log.add_message("DONE!")

        def _gear(letter: str, order: list, stacks_attr: str, readied_attr: str, top: str) -> None:
            c = letter.strip().upper()
            # LairWare beeps at each refusal (UltimaMain.c:1891-1908, 1922-1938).
            if not c or not ("B" <= c <= top):
                text_log.add_message("NONE!")
                cue(sfx.ERROR)
                return
            kind = order[ord(c) - ord("A")]
            stacks = getattr(giver, stacks_attr)
            if int(stacks.get(kind, 0)) < 1:
                text_log.add_message("IN USE!" if getattr(giver, readied_attr) == kind else "NONE!")
                cue(sfx.ERROR)
                return
            # A taker whose stack is full keeps the giver's item with the
            # giver: add_item's cap would otherwise swallow it.
            held = getattr(taker, stacks_attr)
            before = int(held.get(kind, 0))
            add_item(held, kind, getattr(taker, readied_attr))
            if int(held.get(kind, 0)) == before:
                text_log.add_message("TOO MUCH!")
                cue(sfx.ERROR)
                return
            stacks[kind] -= 1
            text_log.add_message("DONE!")

        def _on_what(what: str) -> None:
            c = what.strip().upper()
            if c in ("F", "G"):
                attr = "food" if c == "F" else "gold"
                text_log.prompt("AMOUNT-", callback=lambda r: _move(attr, 9999, r), tag="hand:amount")
            elif c == "E":
                def _on_supply(s: str) -> None:
                    attr = _HAND_SUPPLIES.get(s.strip().upper())
                    if attr is None:
                        text_log.add_message("NONE!")
                        cue(sfx.ERROR)  # UltimaMain.c:1859-1862
                        return
                    text_log.prompt("HOW MANY-", callback=lambda r: _move(attr, 99, r), tag="hand:count")

                text_log.prompt("G,K,P,T:", callback=_on_supply, single_char=True, tag="hand:supply")
            elif c == "W":
                text_log.prompt(
                    "WHICH WEAPON:", single_char=True, tag="hand:weapon",
                    callback=lambda r: _gear(r, list(WeaponType), "weapons", "weapon", "P"),
                )
            elif c == "A":
                text_log.prompt(
                    "WHICH ARMOUR:", single_char=True, tag="hand:armour",
                    callback=lambda r: _gear(r, list(ArmorType), "armors", "armor", "H"),
                )
            else:
                text_log.add_message("NONE!")
                cue(sfx.ERROR)  # UltimaMain.c:1947-1950

        text_log.prompt("F,G,E,W,A:", callback=_on_what, single_char=True, tag="hand:what")

    def _on_from(f_str: str) -> None:
        p1 = _parse_index(f_str)
        if not (0 <= p1 < len(party.members)):
            text_log.add_message(NO_SUCH_PLAYER)
            cue(sfx.ERROR)  # UltimaMain.c:1752-1760
            return

        def _on_to(t_str: str) -> None:
            p2 = _parse_index(t_str)
            if not (0 <= p2 < len(party.members)):
                text_log.add_message(NO_SUCH_PLAYER)
                cue(sfx.ERROR)  # UltimaMain.c:1764-1772
                return
            _members(p1, p2)

        text_log.prompt("TO PLR-", callback=_on_to, single_char=True, tag="hand:to")  # C64 $5D0A

    text_log.add_message("Hand equipment!")  # C64 $5CD5
    text_log.prompt("FROM PLR-", callback=_on_from, single_char=True, tag="hand:from")


def show_ztats(text_log: TextLog, stats_panel, party: Party, index: int) -> None:
    """DoStats (UltimaMacIF.c:1385-1395): the member's stats, modal; the
    next key closes them (each screen swallows it). ``inspect_index`` names
    the member whose Ztats window the screen draws over its map pane
    (py_exodus/ui/ztats_view.py); the log gets one line."""
    member = party.get_member(index)
    if member is None:
        return
    stats_panel.inspect_index = index


def prompt_ztats(
    text_log: TextLog, stats_panel, party: Party, on_done: Callable[[], None] = _noop
) -> None:
    """LairWare Stats(0, 0) (UltimaMain.c:2592-2602): ``UPrintMessage(105);
    chnum = GetChar(); if (chnum < 1 || chnum > 4) { UPrintWin("\\p\\n");
    return; }`` then DoStats for that member only. ``on_done`` runs once the
    question is answered or refused (the dungeon's dungeonmech turn)."""

    def _on_member(raw: str) -> None:
        try:
            n = int(raw.strip())
        except ValueError:
            n = 0
        if 1 <= n <= 4:
            if party.get_member(n - 1) is None:
                cue(sfx.ERROR)  # DoStats on an empty slot, UltimaMacIF.c:1372-1374
            show_ztats(text_log, stats_panel, party, n - 1)
        on_done()

    text_log.prompt(
        "Ztats for # - ", callback=_on_member, single_char=True, on_cancel=on_done,
        tag="ztats:member",
    )
