"""Per-class vendor dialogs: one small state machine per kind of shop (food,
tavern, oracle, stable, weapons, armour, guild, healer).

On each input the dialog calls ``set_response(input)`` then
``next_dialog()``; the conversation ends when ``next_dialog()`` returns False
or on empty input. The words and the flow are the C64 shops' (``SHP0``-
``SHP7``, user rulings 2026-12-02 and 2026-12-09: no line that is not the
C64's; docs/analysis/c64-text-ledger.md). LairWare (``UltimaMisc.c`` Shop)
sets the prices and caps and adds its two messages the C64 has no room for:
260 "Not enough room!" and 214 "More gold than thou can carry!".

Each question is asked with a ``shop:`` prompt tag (``TextLog.prompt_tag``)
naming what it asks, so autoplay answers by the tag, never by the words.
"""
from __future__ import annotations

import enum
from collections.abc import Callable
from typing import TYPE_CHECKING

from py_exodus import audio as sfx
from py_exodus.audio import cue
from py_exodus.constants import MOST_FOOD, MOST_ITEMS

if TYPE_CHECKING:
    from py_exodus.entities.defs import VendorDef, VendorItemDef
    from py_exodus.entities.party import PartyMember
    from py_exodus.ui.text_log import TextLog


class ConvState(enum.Enum):
    """The conversation states the shops use."""

    ASK_LIST = enum.auto()
    ASK_BUY_SELL = enum.auto()
    WAIT_BUY_INPUT = enum.auto()
    WAIT_BUY_HOW_MANY = enum.auto()
    WAIT_BUY_ONE = enum.auto()
    WAIT_YOU_PAY = enum.auto()
    WAIT_SELL_INPUT = enum.auto()
    WAIT_WHICH_SERVICE = enum.auto()
    WAIT_PERFORM_SERVICE = enum.auto()
    WAIT_WHO_SERVICE = enum.auto()
    ANYTHING_ELSE = enum.auto()
    #: The visit is over and its last line printed.
    DONE = enum.auto()


class BaseVendorDialog:
    """The dialog engine the shop classes share.

    ``next_dialog`` prints the state's lines and asks its question (``ask``);
    ``set_response`` takes the answer, prints what the shop says to it and
    moves on. A state of ``DONE`` ends the visit."""

    def __init__(
        self,
        vendor: VendorDef,
        member: PartyMember,
        text_log: TextLog,
        screen=None,
        on_end: Callable[[], None] | None = None,
    ) -> None:
        self.vendor = vendor
        self.member = member
        self.text_log = text_log
        self.screen = screen
        self.on_end = on_end
        self.type = (vendor.vendor_type or "").upper()

        self.state: ConvState = ConvState.DONE
        self.current_selected_item: VendorItemDef | None = None
        self.current_count = 0
        self._question: str | None = None
        # The prompt tag of the question asked, set by ``ask``.
        self._tag = "confirm"
        # The question is asked again with no lines before it (a key that
        # is no answer, or a full stack).
        self._again = False
        self._greeted = False
        # A list the answer asked for, shown before the next question.
        self._list_rows: list[str] | None = None

    def display(self, s: str) -> None:
        self._flush_question()
        self.text_log.add_message(s)

    def ask(self, question: str, tag: str) -> None:
        """The state's question, asked once, as the input prompt."""
        self._flush_question()
        self._question = question
        self._tag = tag

    def _flush_question(self) -> None:
        """A question that will not become a prompt (more text follows, or
        the conversation ends) is printed as an ordinary log line."""
        if self._question is not None:
            q, self._question = self._question, None
            self.text_log.add_message(q)

    def init(self) -> None:
        """Subclasses set the first state."""

    def next_dialog(self) -> bool:
        """Print the state's lines and ask its question; False when the
        visit is over."""
        raise NotImplementedError

    def set_response(self, input: str) -> None:
        """Consume the player's input."""
        raise NotImplementedError

    def _greet(self, text: str) -> None:
        """The shop's sign, once a visit."""
        if not self._greeted:
            self._greeted = True
            self.display(text)

    def _end(self, line: str | None = None) -> None:
        if line:
            self.display(line)
        self.state = ConvState.DONE

    # --- internals ---------------------------------------------------------

    def _player(self):
        """The character who pays and receives."""
        return getattr(self.member, "character", self.member)

    def _note_line(self, kind: str, n: int) -> None:
        """A pub or oracle line bought, for the notebook
        (autoplay/notetaker.py)."""
        party = getattr(self.screen, "party", None)
        if party is not None:
            party.__dict__.setdefault("lines_bought", set()).add((kind, n))

    def run(self) -> None:
        """The first ``next_dialog()`` and the interactive input loop, driven
        through chained text-log prompts."""
        self.init()
        self._ask()

    def _ask(self) -> None:
        if self.state == ConvState.DONE or not self.next_dialog():
            self._finish()
            return
        question, self._question = self._question, None
        query = question or ""
        width = getattr(self.text_log, "wrap_width", None)
        if "\n" in query or (width is not None and len(query) + self._ANSWER_ROOM > width):
            # The prompt row does not wrap: the question's head goes in the
            # log and its last line is the prompt.
            lines = query.split("\n")
            if len(lines) > 1:
                self.text_log.add_message("\n".join(lines[:-1]))
            query = lines[-1]
        self.text_log.prompt(
            query,
            callback=self._on_input,
            single_char=self._single_char(),
            on_cancel=self._cancel,
            tag=f"shop:{self._tag}",
            # YOU PAY?- reads two characters (set_response): no third is shown.
            max_len=2 if self._tag == "pay" else None,
        )

    def _on_input(self, value: str) -> None:
        if not value:
            # Empty input ends the visit without consulting the vendor.
            self._finish()
            return
        self.set_response(value)
        rows, self._list_rows = self._list_rows, None
        if rows:
            # A list goes one entry to a row, a page at a time.
            self._flush_question()
            self.text_log.add_paged(rows, self._ask)
        else:
            self._ask()

    # Room left on the prompt row for the typed answer and the cursor.
    _ANSWER_ROOM = 7

    #: Tags whose answer is typed and ended with RETURN (a number).
    _TYPED_TAGS = frozenset({"rations", "pay"})

    def _single_char(self) -> bool:
        return self._tag not in self._TYPED_TAGS

    def _room_full(self) -> None:
        """LairWare message 260: the stack is full; the question again."""
        self.display("Not enough room!")
        cue(sfx.ERROR)
        self._again = True

    def _cancel(self) -> None:
        """Esc at a question: the visit ends."""
        self._finish()

    def _finish(self) -> None:
        self._flush_question()
        if self.on_end is not None:
            self.on_end()


# Food is held up to MOST_FOOD (LairWare's two base-100 bytes, UltimaMisc.c:1668),
# a stack up to MOST_ITEMS (constants.py).


def _number(inp: str, digits: int | None = None) -> int:
    """A typed amount; anything that is not a number is 0. LairWare
    UInputNum / UInputBigNum take its absolute value."""
    text = inp.strip()
    if digits is not None:
        text = text[:digits]
    try:
        return abs(int(text))
    except ValueError:
        return 0


def _yes(inp: str) -> bool:
    return (inp or "").strip().lower().startswith("y")


class FoodVendorDialog(BaseVendorDialog):
    """The grocer (C64 SHP1): rations at a price each, "How many?-", and
    "anything else?" until N."""

    def __init__(self, vendor, member, text_log, screen=None, on_end=None) -> None:
        super().__init__(vendor, member, text_log, screen, on_end)
        self.food_item: VendorItemDef | None = None

    def init(self) -> None:
        self.state = ConvState.WAIT_BUY_HOW_MANY
        # The last FOOD-typed item wins.
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "FOOD":
                self.food_item = item

    def _single_char(self) -> bool:
        # How many?- is a typed number each time it is asked, after
        # "Not enough room!" too (its tag is then "full", which autoplay
        # reads; one key used to be the whole order).
        return self.state != ConvState.WAIT_BUY_HOW_MANY and super()._single_char()

    def next_dialog(self) -> bool:
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            self._greet("YE LOCAL GROCER")  # C64 SHP1 $9400
            tag = "rations"
            if self._again:
                self._again, tag = False, "full"
            else:
                # C64 SHP1 $9415 "RATIONS: 1g EACH, How many?-"
                self.display(f"RATIONS:\n{self.food_item.price}g EACH,")
            self.ask("How many?-", tag)
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("anything else?", "more")  # C64 SHP1 $9460
        return True

    def set_response(self, input: str) -> None:
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            count = _number(input)
            player = self._player()
            if count * self.food_item.quantity > MOST_FOOD - player.food:
                # LairWare UltimaMisc.c:1668-1673: past 9999 food -> message
                # 260 and the question again.
                self._room_full()
            elif self.food_item.price * count > player.gold:
                cue(sfx.ERROR)  # can't pay, UltimaMisc.c:1680
                self._end("OUT! YOU SCUM!")  # C64 SHP1 $9440
            else:
                player.food = player.food + count * self.food_item.quantity
                player.adjust_gold(-self.food_item.price * count)
                self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            if _yes(input):
                self.state = ConvState.WAIT_BUY_HOW_MANY
            else:
                self._end("thanks, come again!")  # C64 SHP1 $947B


class TavernVendorDialog(BaseVendorDialog):
    """The pub (C64 SHP0): a drink for 7 gold or more; what is paid picks
    the barkeep's line."""

    def __init__(self, vendor, member, text_log, screen=None, on_end=None) -> None:
        super().__init__(vendor, member, text_log, screen, on_end)
        self.ale: VendorItemDef | None = None

    def init(self) -> None:
        self.state = ConvState.WAIT_YOU_PAY
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "FOOD":
                self.ale = item

    def _price(self) -> int:
        return self.ale.price if self.ale is not None else 7

    def next_dialog(self) -> bool:
        if self.state == ConvState.WAIT_YOU_PAY:
            self._greet("WELCOME TO\nTHE PUB!")  # C64 SHP0 $9400
            # C64 SHP0 $941E
            self.display(f"Here friend,\nhave a drink!\nIT COST {self._price()}g")
            self.ask("YOU PAY?-", "pay")
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("another?", "more")  # C64 SHP0 $9714
        return True

    def set_response(self, input: str) -> None:
        if self.state == ConvState.WAIT_YOU_PAY:
            # LairWare UInputNum (UltimaText.c:469-479): two characters.
            paid = _number(input, 2)
            player = self._player()
            if paid < self._price():
                cue(sfx.ERROR)  # UltimaMisc.c:1618
                self._end("LEAVE MY SHOP!\nYOU SCUM!!")  # C64 SHP0 $9466
            elif paid > player.gold:
                # C64 SHP0 $9492, then on to $9466
                cue(sfx.ERROR)  # UltimaMisc.c:1626
                self._end("WHAT? CAN'T PAY!\nLEAVE MY SHOP!\nYOU SCUM!!")
            else:
                player.adjust_gold(-paid)
                # The line for what was paid (C64 SHP0 $94AC-$96D1, LairWare
                # Pub[paid / 10]).
                item = self._get_tavern_info(paid)
                if item is not None:
                    self._note_line("pub", paid // 10)
                self.display(item.description if item is not None else "Thank you,")
                self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            if _yes(input):
                self.state = ConvState.WAIT_YOU_PAY
            else:
                self._end("'been a\npleasure!!")  # C64 SHP0 $9731

    def _on_input(self, value: str) -> None:
        if not value and self.state == ConvState.WAIT_YOU_PAY:
            value = "0"  # an empty YOU PAY is 0 gold, not a quiet goodbye
        super()._on_input(value)

    def _get_tavern_info(self, paid: int) -> VendorItemDef | None:
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "TAVERNINFO" and paid // 10 == item.price // 10:
                return item
        return None


class OracleVendorDialog(BaseVendorDialog):
    """The oracle (C64 SHP6): a line of the rhyme for each 100 gold offered,
    0-9, and "More?" until N."""

    def init(self) -> None:
        self.state = ConvState.WAIT_BUY_INPUT

    def next_dialog(self) -> bool:
        if self.state == ConvState.WAIT_BUY_INPUT:
            self._greet("RADRION\nPROPHET OF LIFE")  # C64 SHP6 $9400 (both oracles)
            self.ask("How many 100g\ndo you offer?", "offer")  # C64 SHP6 $941D
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("More?", "more")  # C64 SHP6 $9731
        return True

    def set_response(self, input: str) -> None:
        if self.state == ConvState.WAIT_BUY_INPUT:
            # C64 SHP6 $943D: a digit; any other key is no answer.
            key = (input or "").strip()[:1]
            if not (key.isascii() and key.isdigit()):
                return
            amt = int(key) * 100
            if amt > self._player().gold:
                cue(sfx.ERROR)  # the oracle, UltimaMisc.c:2077
                self._end("BE OFF!")  # C64 SHP6 $945F
                return
            self._player().adjust_gold(-amt)
            item = self._get_oracle_info(amt)
            if item is not None:
                self._note_line("oracle", amt // 100)
                self.display(item.description or "")
            elif amt == 0:
                # C64 SHP6 $9477 (LairWare Radrion[0], the line for nothing)
                self.display("And so the sage said unto thee 'If thou can solve my rhyme,")
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            if _yes(input):
                self.state = ConvState.WAIT_BUY_INPUT
            else:
                self._end("goodbye")  # C64 SHP6 $974B

    def _get_oracle_info(self, amt: int) -> VendorItemDef | None:
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "ORACLEINFO" and amt == item.price:
                return item
        return None


class HorseVendorDialog(BaseVendorDialog):
    """The stable (C64 SHP7): a horse for each member, one Y/N."""

    def init(self) -> None:
        self.state = ConvState.WAIT_BUY_ONE

    def next_dialog(self) -> bool:
        # C64 SHP7 $9404-$9438 (LairWare 225-227): "EQUINE EMPORIUM:
        # 4-Horses cost, 800gp. will you buy?"
        item = self._horse()
        price = self._price(item) if item is not None else 0
        self.display(f"EQUINE EMPORIUM:\n{self._party_size()}-Horses cost,\n{price}gp.")
        self.ask("will you buy?", "confirm")
        return True

    def _horse(self) -> VendorItemDef | None:
        return self.vendor.items[0] if self.vendor.items else None

    def set_response(self, input: str) -> None:
        item = self._horse()
        if not _yes(input) or item is None:
            self._end("Ah, too bad.")  # C64 SHP7 $9457
            return
        if self._price(item) > self._player().gold:
            cue(sfx.ERROR)  # the horses, UltimaMisc.c:2145
            self._end("I'm sorry but\nyou haven't\nthe gold!")  # C64 SHP7 $9471
            return
        self._player().adjust_gold(-self._price(item))
        self._end("May you ride\nfast and true!")  # C64 SHP7 $94A2
        if self.screen is not None:
            from py_exodus.constants import Transport

            party = getattr(self.screen, "party", None)
            if party is not None and party.transport != Transport.FOOT:
                # Already riding: LairWare just sets the transport
                # (UltimaMisc.c:2150). Boarding was refused with
                # "Board <-WHAT?" and left a spare horse on the tile.
                party.transport = Transport.HORSE
                return
            x, y = self.screen.get_current_map_coords()
            self.screen.add_creature({"tile": "horse", "tile_name": "horse", "x": x, "y": y})
            self.screen.board(x, y)

    def _party_size(self) -> int:
        party = getattr(self.member, "party", None)
        return len(party.members) if party is not None else 1

    def _price(self, item: VendorItemDef) -> int:
        """LairWare UltimaMisc.c:2112: ``opnum = Party[2] * 200;`` -- a horse
        for each member (data/shops.json prices one horse)."""
        return item.price * self._party_size()


def _typed_key(enum_cls, raw: object):
    """Key a member's weapons/armors dict: enum member when `raw` names one
    (data/shops.json weaponType/armorType strings are the enum names), the raw
    string otherwise — so lookups land on the Character's own buckets."""
    if isinstance(raw, enum_cls):
        return raw
    if raw is not None:
        try:
            return enum_cls[str(raw).upper()]
        except KeyError:
            return raw
    return raw


class BuySellVendorDialog(BaseVendorDialog):
    """The weapon and armour shops (C64 SHP3 / SHP4, LairWare shop cases 3
    and 4): "list (Y/N)?-", "Buy or Sell?-", then one piece per letter.

    - Buying: "Your interest?-"; a letter the shop does not sell ends the
      visit with the shop's goodbye, too little gold ends it with "you
      haven't the gold!", a stack at 99 gets LairWare's "Not enough room!";
      each piece bought asks "Your interest?-" again (LairWare ``goto
      shop3``; the C64's armour shop ends the visit instead).
    - Selling (any answer but B): "for sale?-"; the shop pays its full price
      for one piece and asks again; a letter it does not sell ends the visit,
      one not owned ends it with "You don't own one of those!", a sale past
      9999 gold with LairWare's 214. The readied weapon / worn armour counts
      and can go; with the last one gone the member is back to hands / skin.
    """

    _shop_name = ""
    _no_gold_line = ""
    _served_line = ""
    _done_line = ""
    _price_unit = "g"
    #: The C64 list's names (``AVAILABLE:`` rows), by data/shops.json type.
    _list_names: dict[str, str] = {}

    def init(self) -> None:
        self.state = ConvState.ASK_LIST

    def _list_row(self, item: VendorItemDef) -> str:
        """One C64 list row, ``B:DAGGERS-5g`` (data/shops.json's price)."""
        raw = item.weapon_type or item.armor_type
        raw = getattr(raw, "name", raw)
        name = self._list_names.get(str(raw or "").upper(), str(raw or "").upper())
        return f"{item.choice.upper()}:{name}-{item.price}{self._price_unit}"

    # --- subclass hooks (weapon list vs armor list) -------------------------
    def _unit_key(self, item: VendorItemDef):
        raise NotImplementedError

    def _count_bucket(self) -> dict:
        raise NotImplementedError

    def _readied(self):
        """The member's readied weapon / worn armour."""
        raise NotImplementedError

    def _unready(self) -> None:
        """Back to hands / skin."""
        raise NotImplementedError

    def _owned(self, item: VendorItemDef) -> int:
        """LW counts include the readied piece (``Player[49 + n]``)."""
        key = self._unit_key(item)
        return self._count_bucket().get(key, 0) + (1 if self._readied() == key else 0)

    def next_dialog(self) -> bool:
        if self.state == ConvState.ASK_LIST:
            # C64 SHP3/SHP4 $9410
            self.display(f"Welcome to the\n{self._shop_name}!")
            self.ask("list (Y/N)?-", "list")
        elif self.state == ConvState.ASK_BUY_SELL:
            self.ask("Buy or Sell?-", "buy_sell")  # C64 $9450
        elif self.state == ConvState.WAIT_BUY_INPUT:
            # The first ask, then one after each piece bought.
            tag = "again" if self.current_count else "item"
            if self._again:
                self._again, tag = False, "full"
            self.ask("Your interest?-", tag)  # C64 $9474
        elif self.state == ConvState.WAIT_SELL_INPUT:
            self.ask("for sale?-", "sell_again" if self.current_count else "sell_item")  # C64 $953A
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").strip().lower()
        if self.state == ConvState.ASK_LIST:
            if _yes(inp):
                # C64 $95C2 "AVAILABLE:" and its rows
                self._list_rows = ["AVAILABLE:"] + [self._list_row(item) for item in self.vendor.items]
            self.state = ConvState.ASK_BUY_SELL
        elif self.state == ConvState.ASK_BUY_SELL:
            self.current_count = 0
            self.state = ConvState.WAIT_BUY_INPUT if inp.startswith("b") else ConvState.WAIT_SELL_INPUT
        elif self.state == ConvState.WAIT_BUY_INPUT:
            self._buy(self.vendor.get_item(inp[:1]) if inp else None)
        elif self.state == ConvState.WAIT_SELL_INPUT:
            self._sell(self.vendor.get_item(inp[:1]) if inp else None)

    def _cancel(self) -> None:
        """Esc at the item question is the answer that names no item: the
        shop says its goodbye (the C64's "very well, then."), so the end of
        the exchange shows. It ended without a word."""
        if self.state in (ConvState.WAIT_BUY_INPUT, ConvState.WAIT_SELL_INPUT) and self._done_line:
            self._question = None
            self.display(self._done_line)
        self._finish()

    def _buy(self, item: VendorItemDef | None) -> None:
        if item is None:
            self._end(self._done_line)
            return
        self.current_selected_item = item
        player = self._player()
        if item.price > player.gold:
            self._end(self._no_gold_line)
            return
        if self._owned(item) >= MOST_ITEMS:
            # LairWare UltimaMisc.c:1835-1840 / 1938-1943: message 260 and
            # the question again, nothing charged.
            self._room_full()
            return
        bucket = self._count_bucket()
        key = self._unit_key(item)
        bucket[key] = bucket.get(key, 0) + 1
        player.adjust_gold(-item.price)
        self.current_count += 1
        self.display(self._served_line)

    def _sell(self, item: VendorItemDef | None) -> None:
        if item is None:
            self._end(self._done_line)
            return
        self.current_selected_item = item
        if self._owned(item) < 1:
            self._end("You don't own\none of those!")  # C64 $957B
            return
        player = self._player()
        if player.gold + item.price > 9999:
            # LairWare AddGold(rosNum, amount, FALSE) -> message 214, `return`
            cue(sfx.ERROR)  # UltimaMisc.c:1884, 1980
            self._end("More gold than\nthou can carry!\nSale cancelled.")
            return
        bucket = self._count_bucket()
        key = self._unit_key(item)
        if bucket.get(key, 0) > 0:
            bucket[key] -= 1
        else:
            self._unready()  # the readied one went: hands / skin
        player.gold = player.gold + item.price
        self.current_count += 1
        self.display("Thank you!")  # C64 $95AE


class WeaponVendorDialog(BuySellVendorDialog):
    """The weapon shop."""

    _shop_name = "WEAPONS SHOP"
    _no_gold_line = "I'm sorry\nbut you haven't\nthe gold!"  # C64 SHP3 $94B2
    _served_line = "Here you are\nmay it serve\nwell!"  # C64 SHP3 $950E
    _done_line = "very well, then."  # C64 SHP3 $94DD
    # C64 SHP3 $95C2-$96E9 (`HAND` is not sold)
    _list_names = {
        "DAGGER": "DAGGERS", "MACE": "MACES", "SLING": "SLINGS", "AXE": "AXES",
        "BOW": "BOWS", "SWORD": "SWORDS", "SWORD_2H": "2H SWD", "AXE_P2": "+2 AXE",
        "BOW_P2": "+2 BOWS", "SWORD_P2": "+2 SWDS", "GLOVES": "GLOVES",
        "AXE_P4": "+4 AXES", "BOW_P4": "+4 BOWS", "SWORD_P4": "+4 SWDS",
    }

    def _unit_key(self, item: VendorItemDef):
        from py_exodus.constants import WeaponType

        return _typed_key(WeaponType, item.weapon_type)

    def _count_bucket(self) -> dict:
        return self._player().weapons

    def _readied(self):
        return self._player().weapon

    def _unready(self) -> None:
        from py_exodus.constants import WeaponType

        self._player().weapon = WeaponType.NONE


class ArmorVendorDialog(BuySellVendorDialog):
    """The armour shop."""

    _shop_name = "ARMOUR SHOP"
    _no_gold_line = "I'm very sorry\nbut you haven't\nthe gold!"  # C64 SHP4 $94B1
    _served_line = "Here you are\nmay it serve\nyou well!"  # C64 SHP4 $951A
    _done_line = "oh well, maybe\nnext time."  # C64 SHP4 $94E1
    _price_unit = "gp"
    # C64 SHP4 $95D0-$9653
    _list_names = {
        "CLOTH": "CLOTH", "LEATHER": "LEATHER", "CHAIN": "CHAIN", "PLATE": "PLATE",
        "CHAIN_P2": "+2CHAIN", "PLATE_P2": "+2PLATE",
    }

    def _unit_key(self, item: VendorItemDef):
        from py_exodus.constants import ArmorType

        return _typed_key(ArmorType, item.armor_type)

    def _count_bucket(self) -> dict:
        return self._player().armors

    def _readied(self):
        return self._player().armor

    def _unready(self) -> None:
        from py_exodus.constants import ArmorType

        self._player().armor = ArmorType.NONE


class GuildVendorDialog(BaseVendorDialog):
    """The guild (C64 SHP5): one screen, a key buys one lot (K, T, P or G),
    then "Anything else?". The goods go to the member, never a party pool."""

    #: C64 SHP5 $9400's names (``Keys-50g``, ``Torches-5/30g``), by kind;
    #: each name's first letter is its key.
    LIST_NAMES = {"key": "Keys", "torch": "Torches", "powder": "Powders", "gem": "Gems"}
    _FIELDS = {"gem": "gems", "key": "keys", "powder": "powder", "torch": "torches"}

    def init(self) -> None:
        self.state = ConvState.WAIT_BUY_INPUT

    def _kind(self, item: VendorItemDef) -> str:
        return (item.guild_item_type or "").lower()

    def _list_row(self, item: VendorItemDef) -> str:
        name = self.LIST_NAMES.get(self._kind(item), self._kind(item).capitalize())
        qty = f"{item.quantity}/" if (item.quantity or 1) > 1 else ""
        return f" {name}-{qty}{item.price}g"

    def _item_for_key(self, key: str) -> VendorItemDef | None:
        for item in self.vendor.items:
            name = self.LIST_NAMES.get(self._kind(item))
            if name and name[0].lower() == key:
                return item
        return None

    def next_dialog(self) -> bool:
        if self.state == ConvState.WAIT_BUY_INPUT:
            if self._again:
                self._again = False
                tag = "full"
            else:
                # C64 SHP5 $9400
                rows = ["THE GUILD", "WE HAVE:"] + [self._list_row(item) for item in self.vendor.items]
                self.display("\n".join(rows))
                tag = "item"
            self.ask("YOUR NEED:", tag)
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("Anything else?", "more")  # C64 SHP5 $9512
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").strip().lower()
        if self.state == ConvState.WAIT_BUY_INPUT:
            item = self._item_for_key(inp[:1]) if inp else None
            if item is None:
                self._end("Thank you,\ncome again!")  # C64 SHP5 $9465
                return
            player = self._player()
            field = self._FIELDS.get(self._kind(item))
            if field is not None and getattr(player, field, 0) + item.quantity > MOST_ITEMS:
                # LairWare UltimaMisc.c:2036-2040: message 260 and the list
                # question again, before any gold is asked for.
                self._room_full()
                return
            if item.price > player.gold:
                self._end("I'm sorry,\nbut you have\nnot the funds!")  # C64 SHP5 $94E0
                return
            if field is not None:
                # LairWare GuildGive (UltimaMisc.c:2177-2180): capped at 99.
                setattr(player, field, min(MOST_ITEMS, getattr(player, field, 0) + item.quantity))
            player.adjust_gold(-item.price)
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            if _yes(inp):
                self.state = ConvState.WAIT_BUY_INPUT
            else:
                self._end("Thank you,\ncome again!")


class HealerVendorDialog(BaseVendorDialog):
    """The healer (C64 SHP2, LairWare shop case 2): a sacrament by its
    number, then whom, then its price ("Wilt thou pay?"); one service a
    visit, then "Fare thee well, my children."

    The order and the charge are py-exodus's (ruling 14, S-18, user
    2026-12-01): whom is asked before the gold, and the gold is taken only
    when the service takes effect, so none is lost on a needless or invalid
    treatment. Both originals take the gold first. The words are the C64's;
    a service that does nothing says nothing more."""

    #: The sacraments' numbers, by data/shops.json heal type.
    NUMBERS = {"CURE": "1", "FULLHEAL": "2", "RESURRECT": "3", "RECALL": "4"}
    _WHOM = {
        "CURE": "Cure whom?-", "FULLHEAL": "Heal whom?-",
        "RESURRECT": "Resurrect whom?-", "RECALL": "Recall whom?-",
    }
    #: C64 SHP2 $94B7-$95D8, with data/shops.json's price.
    _COSTS = {
        "CURE": "A curing will\ncost {} g.p.", "FULLHEAL": "Healings cost\n{} g.p.",
        "RESURRECT": "Resurrection\ncost {} g.p.", "RECALL": "Recallings\ncost {} g.p.",
    }
    _FAREWELL = "Fare thee well,\nmy children."  # C64 SHP2 $947C

    def init(self) -> None:
        self.state = ConvState.WAIT_WHICH_SERVICE

    @staticmethod
    def _heal_key(item: VendorItemDef | None) -> str:
        raw = getattr(item, "heal_type", None)
        return str(getattr(raw, "name", raw) or "").upper()

    def _item_for_number(self, key: str) -> VendorItemDef | None:
        for item in self.vendor.items:
            if self.NUMBERS.get(self._heal_key(item)) == key:
                return item
        return None

    def next_dialog(self) -> bool:
        if self.state == ConvState.WAIT_WHICH_SERVICE:
            # C64 SHP2 $9400
            self._greet(
                "CLERICAL HEALING\nSACRAMENTS:\n 1-Curing,\n 2-Healing,\n"
                " 3-Resurrection,\n 4-Recallings."
            )
            self.ask("Your needs:", "item")
        elif self.state == ConvState.WAIT_WHO_SERVICE:
            self.ask(self._WHOM[self._heal_key(self.current_selected_item)], "who")
        elif self.state == ConvState.WAIT_PERFORM_SERVICE:
            item = self.current_selected_item
            self.display(self._COSTS[self._heal_key(item)].format(item.price))
            self.ask("Wilt thou pay?", "confirm")
        return True

    def set_response(self, input: str) -> None:
        key = (input or "").strip()[:1]
        if self.state == ConvState.WAIT_WHICH_SERVICE:
            # C64 SHP2 $9464: 0-4, any other key is no answer.
            if key == "0":
                self._end(self._FAREWELL)
                return
            item = self._item_for_number(key)
            if item is not None:
                self.current_selected_item = item
                self.state = ConvState.WAIT_WHO_SERVICE
        elif self.state == ConvState.WAIT_WHO_SERVICE:
            # C64 SHP2 $9769: 1-4, any other key is no answer.
            if key in ("1", "2", "3", "4"):
                self.current_count = int(key)
                self.state = ConvState.WAIT_PERFORM_SERVICE
        elif self.state == ConvState.WAIT_PERFORM_SERVICE:
            if not _yes(key):
                self._end("Without proper\nofferings I\ncan not help!")  # C64 SHP2 $9641
                return
            item = self.current_selected_item
            if item.price > self._player().gold:
                cue(sfx.ERROR)  # Clerical, UltimaMisc.c:2203
                self._end("I'm sorry but\nthou hast not\ngold enough.")  # C64 SHP2 $967F
                return
            party = getattr(self.member, "party", None)
            members = party.members if party is not None else [self.member]
            n = self.current_count
            if n <= len(members) and members[n - 1].heal(item.heal_type):
                self._player().adjust_gold(-item.price)
                # SpellNoize: the original's warble $FD($C0,$80) (LairWare
                # UltimaMisc.c:2217, "was Whine(0xC0,0x80)").
                cue(sfx.HEAL)
            self._end(self._FAREWELL)


#: One dialog class per shop type; unknown types map to None so the town
#: screen keeps its generic-menu fallback.
VENDOR_DIALOG_CLASSES: dict[str, type[BaseVendorDialog]] = {
    "FOOD": FoodVendorDialog,
    "TAVERNINFO": TavernVendorDialog,
    "ORACLEINFO": OracleVendorDialog,
    "HORSE": HorseVendorDialog,
    "WEAPON": WeaponVendorDialog,
    "ARMOR": ArmorVendorDialog,
    "GUILDITEM": GuildVendorDialog,
    "HEALER": HealerVendorDialog,
}


def create_vendor_dialog(
    vendor: VendorDef,
    member: PartyMember,
    text_log: TextLog,
    screen=None,
    on_end: Callable[[], None] | None = None,
) -> BaseVendorDialog | None:
    """Build the per-class dialog impl, or None when not yet ported."""
    vendor_type = (vendor.vendor_type or "").upper()
    cls = VENDOR_DIALOG_CLASSES.get(vendor_type)
    if cls is None:
        return None
    return cls(vendor, member, text_log, screen=screen, on_end=on_end)


def start_vendor_dialog(
    vendor: VendorDef,
    member: PartyMember,
    text_log: TextLog,
    screen=None,
    on_end: Callable[[], None] | None = None,
) -> bool:
    """Open the per-class vendor conversation; False when the vendor class is
    not ported and the caller should fall back to the generic menu."""
    dialog = create_vendor_dialog(vendor, member, text_log, screen=screen, on_end=on_end)
    if dialog is None:
        return False
    dialog.run()
    return True


__all__ = [
    "VENDOR_DIALOG_CLASSES",
    "ArmorVendorDialog",
    "BaseVendorDialog",
    "BuySellVendorDialog",
    "ConvState",
    "FoodVendorDialog",
    "GuildVendorDialog",
    "HealerVendorDialog",
    "HorseVendorDialog",
    "OracleVendorDialog",
    "TavernVendorDialog",
    "WeaponVendorDialog",
    "create_vendor_dialog",
    "start_vendor_dialog",
]
