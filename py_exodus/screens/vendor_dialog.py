"""Per-class vendor dialogs (port of the Java ``vendor/`` package).

Java truth:
- ``vendor/BaseVendor.java`` — abstract dialog engine, ConvState machine,
  ``checkCanPay`` helpers, gold charged on ``member.getPlayer().gold``.
- ``vendor/FoodVendor.java``, ``vendor/TavernService.java``,
  ``vendor/OracleService.java``, ``vendor/HorseService.java``,
  ``vendor/WeaponVendor.java``, ``vendor/ArmorVendor.java``,
  ``vendor/GuildVendor.java``, ``vendor/HealerService.java`` — one state
  machine per vendor class (all eight Java ``InventoryType`` impls from
  ``VendorClassSet.getVendorImpl``, VendorClassSet.java:58-94).

Driving order mirrors ``exodus/ConversationDialog.java:82-86``: on each user
input the dialog calls ``set_response(input)`` **then** ``next_dialog()``;
the conversation ends when ``next_dialog()`` returns False (Java's terminal
states) or on empty input (Java ``ConversationDialog.java:74-80`` hides the
dialog). The flow keeps Java's quirks (dead-code branches, the oracle's
end-after-purchase return); the words are the C64 shops' (``SHP0``-``SHP7``,
user ruling 2026-12-02; docs/analysis/c64-text-ledger.md), with the Java
line kept where the C64 has none. Prices, amounts and caps follow LairWare
(``UltimaMisc.c`` Shop), the rules authority.

Each question is asked with a ``shop:`` prompt tag (``TextLog.prompt_tag``)
naming what it asks, so autoplay answers by the tag, never by the words.
"""
from __future__ import annotations

import enum
from collections.abc import Callable
from typing import TYPE_CHECKING

from py_exodus.audio import cue
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.entities.defs import VendorDef, VendorItemDef
    from py_exodus.entities.party import PartyMember
    from py_exodus.ui.text_log import TextLog


class ConvState(enum.Enum):
    """Java ``vendor/BaseVendor.java:11-47`` (all states; those Java classes
    never reach — lodging, foggy memory — still have no Python caller)."""

    ASK_BUY = enum.auto()
    ASK_BUY_SELL = enum.auto()
    WAIT_BUY_INPUT = enum.auto()
    WAIT_BUY_ONE = enum.auto()
    WAIT_BUY_HOW_MANY = enum.auto()
    WAIT_YOU_PAY = enum.auto()
    BUY_ITEM = enum.auto()
    ASK_FOOD_ALE = enum.auto()
    BUY_FOOD = enum.auto()
    BUY_ALE = enum.auto()
    BUY_ALE_WITH_TIP = enum.auto()
    DECLINE_BUY = enum.auto()
    ANYTHING_ELSE = enum.auto()
    FAREWELL = enum.auto()
    # Sell flow (WeaponVendor.java / ArmorVendor.java)
    WAIT_SELL_INPUT = enum.auto()
    WAIT_SELL_ONE = enum.auto()
    WAIT_SELL_HOW_MANY = enum.auto()
    WAIT_SELL_DONT_HAVE_THAT_MANY = enum.auto()
    SELL_ITEM = enum.auto()
    # Healer (HealerService.java)
    WAIT_NEED_HELP = enum.auto()
    WAIT_GIVE_BLOOD = enum.auto()
    GIVE_BLOOD = enum.auto()
    WAIT_WHICH_SERVICE = enum.auto()
    WAIT_WHO_SERVICE = enum.auto()
    WAIT_PERFORM_SERVICE = enum.auto()
    PERFORM_SERVICE = enum.auto()


class BaseVendorDialog:
    """Java ``vendor/BaseVendor.java``."""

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

        self.state: ConvState = ConvState.ASK_BUY
        self.welcome_message = "Welcome to %s"
        self.current_selected_item: VendorItemDef | None = None
        self.current_count = 0
        self._question: str | None = None
        # Set when a stack is full ("Not enough room!") and the same question
        # is asked again: the next prompt is tagged ``shop:full``.
        self._full = False

    # --- Java BaseVendor.java:130-136 ---
    def display(self, s: str) -> None:
        self._flush_question()
        self.text_log.add_message(s)

    def ask(self, question: str) -> None:
        """The state's question. It is asked once, as the input prompt
        (Java printed it in the log and again beside its input field, so the
        port asked every shop question twice; user fix 2026-11-23)."""
        self._flush_question()
        self._question = question

    def _flush_question(self) -> None:
        """A question that will not become a prompt (more text follows, or
        the conversation ends) is printed as an ordinary log line."""
        if self._question is not None:
            q, self._question = self._question, None
            self.text_log.add_message(q)

    def init(self) -> None:
        """Java ``BaseVendor.init()``; subclasses set state + welcome text."""

    def next_dialog(self) -> bool:
        """Display the current state's messages. Returns False to end."""
        raise NotImplementedError

    def set_response(self, input: str) -> None:
        """Consume the player's input (Java ``BaseVendor.setResponse``)."""
        raise NotImplementedError

    # --- Java BaseVendor.java:81-107 ---
    #: The shop's "not enough gold" line (C64 SHP3 $94B2; SHP4 overrides).
    _no_gold_line = "I'm sorry but you haven't the gold!"

    def check_can_pay(self, item: VendorItemDef | None) -> bool:
        player = self._player()
        if item is None:
            self.display(_WHAT)
            self.state = ConvState.ASK_BUY_SELL
            return False
        if item.price > player.gold:
            self.display(self._no_gold_line)
            self.state = ConvState.ASK_BUY_SELL
            return False
        if player.gold > item.price * 2:
            self.state = ConvState.WAIT_BUY_HOW_MANY
        else:
            self.state = ConvState.WAIT_BUY_ONE
        return True

    # --- Java BaseVendor.java:109-128 ---
    def check_can_pay_count(self, item: VendorItemDef | None, count: int) -> bool:
        player = self._player()
        if item is None:
            self.display(_WHAT)
            self.state = ConvState.ASK_BUY_SELL
            return False
        if item.price * count > player.gold:
            self.display(self._no_gold_line)
            self.state = ConvState.ASK_BUY_SELL
            return False
        self.state = ConvState.BUY_ITEM
        return True

    # --- internals ---------------------------------------------------------

    def _player(self):
        """Java ``PartyMember.getPlayer()``."""
        return getattr(self.member, "player", self.member)

    @staticmethod
    def _item_description(item: VendorItemDef, price: int) -> str:
        """Java ``String.format(item.getDescription(), item.getPrice())``;
        vendor.xml descriptions for priced goods embed the price as %s (or
        %d for the weapon/armor catalogs) — descriptions without a
        placeholder (guild/healer) format to themselves, exactly like Java."""
        desc = getattr(item, "description", None)
        if desc and ("%s" in desc or "%d" in desc):
            return desc % price
        return desc or str(item.name)

    def run(self) -> None:
        """Initial ``vendor.nextDialog()`` (Java ConversationDialog.java:166)
        and the interactive input loop, driven through chained text-log prompts."""
        self.init()
        self._ask()

    def _ask(self) -> None:
        while True:
            if not self.next_dialog():
                self._finish()
                return
            # Java self-transitioning terminal states (e.g. Tavern DECLINE_BUY
            # sets FAREWELL) print through to the farewell in one pass instead
            # of waiting for another input.
            if self.state != ConvState.FAREWELL:
                break
        default, hint, single_char = self._prompt_for_state()
        question, self._question = self._question, None
        query = f"{question or default} {hint}".strip()
        width = getattr(self.text_log, "wrap_width", None)
        if question and width is not None and len(query) + self._ANSWER_ROOM > width:
            # Too long for the prompt row (it does not wrap): the question
            # goes in the log and the prompt falls back to the state's short
            # form ("Give blood? (y or n)"), which autoplay also keys on.
            self.text_log.add_message(question)
            query = f"{default} {hint}".strip()
        tag = "full" if self._full else self._tag_for_state()
        self._full = False
        self.text_log.prompt(
            query,
            callback=self._on_input,
            single_char=single_char,
            on_cancel=self._finish,
            tag=f"shop:{tag}",
        )

    def _on_input(self, value: str) -> None:
        if not value:
            # Java ConversationDialog.java:74-80: empty input hides the dialog
            # without consulting the vendor.
            self._finish()
            return
        # Java ConversationDialog.java:85-86: setResponse then nextDialog.
        self.set_response(value)
        self._ask()

    # Room left on the prompt row for the typed answer and the cursor.
    _ANSWER_ROOM = 7

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        """(question used when ``next_dialog`` asked none, key hint,
        single-key input)."""
        return ("Reply?", "", True)

    def _tag_for_state(self) -> str:
        """What the state's question asks, for the prompt tag: ``item`` (a
        ware's letter), ``count``, ``rations``, ``who`` (a member's number),
        ``buy_sell``, ``sell_item``, ``sell_count``, ``confirm`` (y buys or
        goes on), ``more`` (another round?), ``pub``, ``pay``, ``offer``."""
        return "confirm"

    def _room_full(self) -> None:
        """LairWare message 260: the stack is full; the question again."""
        self.display("Not enough room!")
        self._full = True

    def _finish(self) -> None:
        self._flush_question()
        if self.on_end is not None:
            self.on_end()


def _packed(rows: list[str], per: int = 3) -> list[str]:
    """List rows three to a line. The C64 paged its long lists (LairWare
    WeaponList waits after rows 5, 7 and 11); the panel's eight rows take
    Dawn's fourteen weapons only packed."""
    return ["  ".join(rows[i:i + per]) for i in range(0, len(rows), per)]


#: The C64's answer to a key it does not know ($50F5), for Java's "I cannot
#: help thee with that." (the C64 shops have no line of their own).
_WHAT = "WHAT?"

#: LairWare keeps food in two base-100 bytes (UltimaMisc.c:1668): 9999 at most.
_FOOD_MAX = 9999
#: LairWare's stacks (weapons, armour, gems, keys, powders, torches) hold 99
#: (UltimaMisc.c:1835, 1938, 2036; AddItem/GuildGive cap at 99).
_ITEM_MAX = 99


class FoodVendorDialog(BaseVendorDialog):
    """Java ``vendor/FoodVendor.java``. The FOOD item is found by
    InventoryType, not by choice key (FoodVendor.java:13-17)."""

    def __init__(self, vendor, member, text_log, screen=None, on_end=None) -> None:
        super().__init__(vendor, member, text_log, screen, on_end)
        self.food_item: VendorItemDef | None = None

    def init(self) -> None:
        # Java FoodVendor.java:21-24
        self.welcome_message = "Welcome to %s"
        self.state = ConvState.ASK_BUY
        # Java FoodVendor.java:13-17 — last FOOD-typed item wins.
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "FOOD":
                self.food_item = item

    def next_dialog(self) -> bool:
        # Java FoodVendor.java:27-69
        if self.state == ConvState.ASK_BUY:
            self.display("YE LOCAL GROCER")  # C64 SHP1 $9400
            self.ask("May I interest you in some rations?")  # ours (no C64 line)
        elif self.state == ConvState.WAIT_BUY_HOW_MANY:
            # C64 SHP1 $9415 "RATIONS: 1g EACH, How many?-" (vendor.xml
            # prices a ration at 1, quant 1).
            self.display(f"RATIONS: {self.food_item.price}g EACH,")
            self.ask("How many?-")
        elif self.state == ConvState.BUY_FOOD:
            # Java FoodVendor.java:42-48
            self._player().food = self._player().food + (
                self.current_count * self.food_item.quantity
            )
            self._player().adjust_gold(-self.food_item.price * self.current_count)
            self.ask("anything else?")  # C64 SHP1 $9460
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("anything else?")
        elif self.state == ConvState.DECLINE_BUY:
            self.state = ConvState.FAREWELL
        elif self.state == ConvState.FAREWELL:
            self.display("thanks, come again!")  # C64 SHP1 $947B
            return False
        else:
            self.display(_WHAT)
            self.state = ConvState.ANYTHING_ELSE
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        # Java FoodVendor.java:72-99
        if self.state in (ConvState.ASK_BUY, ConvState.ANYTHING_ELSE):
            if inp.startswith("y"):
                self.state = ConvState.WAIT_BUY_HOW_MANY
            else:
                self.state = ConvState.FAREWELL
        elif self.state == ConvState.WAIT_BUY_HOW_MANY:
            try:
                count = abs(int(inp))  # LW UInputBigNum: Absolute(number)
            except ValueError:
                count = 1
            self.current_count = count
            room = _FOOD_MAX - self._player().food
            if self.current_count == 0:
                self.state = ConvState.FAREWELL
            elif self.current_count * self.food_item.quantity > room:
                # LairWare UltimaMisc.c:1668-1673: past 9999 food -> message
                # 260 "Not enough room!" and the question again (goto shop1).
                self._room_full()
                cue(sfx.ERROR)  # UltimaMisc.c:1672
            elif not self._check_can_pay_food():
                self.state = ConvState.FAREWELL
            else:
                self.state = ConvState.BUY_FOOD

    def _check_can_pay_food(self) -> bool:
        # Java FoodVendor.java:101-112 (integer-division parity)
        player = self._player()
        if self.food_item.price * self.current_count > player.gold:
            self.display("OUT! YOU SCUM!")  # C64 SHP1 $9440
            cue(sfx.ERROR)  # can't pay, UltimaMisc.c:1680
            return False
        return True

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            return ("How many?-", "", False)
        return ("Reply?", "(y or n)", True)

    def _tag_for_state(self) -> str:
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            return "rations"
        if self.state == ConvState.ANYTHING_ELSE:
            return "more"
        return "confirm"


class TavernVendorDialog(BaseVendorDialog):
    """Java ``vendor/TavernService.java``. The specialty food item is matched
    by name against ``genericField1`` (TavernService.java:15-27)."""

    def __init__(self, vendor, member, text_log, screen=None, on_end=None) -> None:
        super().__init__(vendor, member, text_log, screen, on_end)
        self.you_pay = 0
        self.tip = 0
        self.spec_food: VendorItemDef | None = None
        self.ale: VendorItemDef | None = None
        # Thrown out (too little paid, or not the gold): no farewell after.
        self._scum = False

    def init(self) -> None:
        # C64 SHP0 $9400 (Java TavernService.java:30-33 named the owner and
        # the tavern)
        self.welcome_message = "WELCOME TO THE PUB!"
        self.state = ConvState.ASK_FOOD_ALE
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "FOOD":
                if item.name == (self.vendor.generic_field1 or ""):
                    self.spec_food = item
                else:
                    self.ale = item

    def next_dialog(self) -> bool:
        # Java TavernService.java:36-103
        if self.state == ConvState.ASK_FOOD_ALE:
            self.display(self.welcome_message)
            self.ask("What'll it be, Food er Ale?")  # ours (the C64 pub only pours)
        elif self.state == ConvState.WAIT_BUY_HOW_MANY:
            self.display(
                f"Our specialty is {self.vendor.generic_field1}"
                f" which costs {self.spec_food.price}gp."
            )
            self.ask("How many plates would you like?")
        elif self.state == ConvState.BUY_FOOD:
            # Java TavernService.java:51-58: a plate is one food; there is no
            # affordability check on the food path (Java 132-138 is dead code).
            self._player().food = self._player().food + self.current_count
            self._player().adjust_gold(-self.spec_food.price * self.current_count)
            self.display("Here ye arr.")  # ours (no C64 line)
            self.ask("another?")  # C64 SHP0 $9714
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.WAIT_YOU_PAY:
            # C64 SHP0 $941E "Here friend, have a drink! IT COST 7g YOU PAY?-"
            self.display(f"Here friend, have a drink! IT COST {self.ale.price}g")
            self.ask("YOU PAY?-")
        elif self.state in (ConvState.BUY_ALE, ConvState.BUY_ALE_WITH_TIP):
            # LairWare UltimaMisc.c:1628-1632: every paid drink gets the line
            # Pub[paid / 10] ("Thank you, kindly!" for 7-9 gold).
            # The C64 pours and gives the line at once (SHP0 $94B0-$96D1).
            self._player().adjust_gold(-self.you_pay)
            item = self._get_tavern_info(self.you_pay)
            if item is not None:
                self.display(self._clue_text(item, self.vendor.owner))
            else:
                self.display("Thank you, kindly!")
            self.ask("another?")
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("another?")
        elif self.state == ConvState.DECLINE_BUY:
            self.display("LEAVE MY SHOP! YOU SCUM!!")  # C64 SHP0 $9466
            cue(sfx.ERROR)  # under 7 gold, UltimaMisc.c:1618
            self._scum = True
            self.state = ConvState.FAREWELL
        elif self.state == ConvState.FAREWELL:
            if not self._scum:
                self.display("'been a pleasure!!")  # C64 SHP0 $9731
            return False
        else:
            self.display(_WHAT)
            self.state = ConvState.ANYTHING_ELSE
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        # Java TavernService.java:106-173
        if self.state in (ConvState.ASK_FOOD_ALE, ConvState.ANYTHING_ELSE):
            if inp.startswith("f"):
                self.state = ConvState.WAIT_BUY_HOW_MANY
            elif inp.startswith("a"):
                self.state = ConvState.WAIT_YOU_PAY
            elif inp.startswith("y"):
                self.state = ConvState.ASK_FOOD_ALE
            else:
                self.state = ConvState.FAREWELL
        elif self.state == ConvState.WAIT_BUY_HOW_MANY:
            try:
                count = int(inp)
            except ValueError:
                count = 1
            self.current_count = count
            if self.current_count == 0:
                self.state = ConvState.FAREWELL
            else:
                self.state = ConvState.BUY_FOOD
        elif self.state == ConvState.WAIT_YOU_PAY:
            amnt = self.ale.price
            try:
                # LairWare UInputNum (UltimaText.c:469-479): two characters,
                # Absolute() -- 99 gold at most.
                amnt = abs(int(inp.strip()[:2]))
            except ValueError:
                pass
            self.you_pay = amnt
            self.tip = amnt - self.ale.price
            if not self._check_can_pay_ale():
                self.state = ConvState.FAREWELL
            elif self.you_pay < self.ale.price:
                self.state = ConvState.DECLINE_BUY
            elif self.you_pay == 1:
                # Java TavernService.java:157-158: silent farewell edge.
                self.state = ConvState.FAREWELL
            elif self.you_pay == self.ale.price:
                self.state = ConvState.BUY_ALE
            elif self.you_pay > self.ale.price:
                self.state = ConvState.BUY_ALE_WITH_TIP

    # --- Java TavernService.java:175-184 ------------------------------------
    def _get_tavern_info(self, paid: int) -> VendorItemDef | None:
        """LairWare keys the line on the whole payment (``Pub[input / 10]``);
        Java keyed it on the tip above the ale's price."""
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "TAVERNINFO" and paid // 10 == item.price // 10:
                return item
        return None

    # --- Java TavernService.java:186-210 ------------------------------------
    def _check_can_pay_ale(self) -> bool:
        player = self._player()
        if self.ale.price + self.tip > player.gold:
            self.display("WHAT? CAN'T PAY!")  # C64 SHP0 $9492
            cue(sfx.ERROR)  # can't pay, UltimaMisc.c:1626
            self._scum = True
            return False
        return True

    @staticmethod
    def _clue_text(item: VendorItemDef, owner: str) -> str:
        """Java ``String.format(item.getDescription(), vendor.getOwner())``
        (TavernService.java:77); vendor.xml now holds the C64's lines, with
        no owner in them."""
        desc = item.description or ""
        if "%s" in desc:
            return desc % owner
        return desc

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            return ("How many plates?", "", False)
        if self.state == ConvState.WAIT_YOU_PAY:
            return ("YOU PAY?-", "", False)
        if self.state == ConvState.ASK_FOOD_ALE:
            return ("Food er Ale?", "(f, a or n)", True)
        if self.state == ConvState.ANYTHING_ELSE:
            return ("another?", "(f, a or n)", True)
        return ("Reply?", "", True)

    def _tag_for_state(self) -> str:
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            return "count"
        if self.state == ConvState.WAIT_YOU_PAY:
            return "pay"
        return "pub"


class OracleVendorDialog(BaseVendorDialog):
    """Java ``vendor/OracleService.java``."""

    def __init__(self, vendor, member, text_log, screen=None, on_end=None) -> None:
        super().__init__(vendor, member, text_log, screen, on_end)
        self.you_pay = 0

    def init(self) -> None:
        # C64 SHP6 $9400 (both oracles; Java named the vendor's owner)
        self.welcome_message = "RADRION\nPROPHET OF LIFE"
        self.state = ConvState.WAIT_BUY_INPUT

    def next_dialog(self) -> bool:
        # Java OracleService.java:31-55
        if self.state == ConvState.WAIT_BUY_INPUT:
            self.display(self.welcome_message)
            self.ask("How many 100g do you offer?")  # C64 SHP6 $941D
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("More?")  # C64 SHP6 $9731
        elif self.state == ConvState.BUY_ITEM:
            # Java OracleService.java:40-48: adjustGold(-currentCount) with
            # currentCount being the absolute gp amount; nextDialog returns
            # False after a purchase (oracle speaks once per visit).
            self._player().adjust_gold(-self.current_count)
            item = self._get_oracle_info(self.current_count)
            if item is not None:
                self.display(self._clue_text(item, self.vendor.owner))
            self.ask("More?")
            self.state = ConvState.ANYTHING_ELSE
            return False
        else:
            # Java default case (covers FAREWELL OracleService.java:50)
            self.display("goodbye")  # C64 SHP6 $974B
            return False
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        # Java OracleService.java:58-86
        if self.state == ConvState.WAIT_BUY_INPUT:
            # LairWare UltimaMisc.c:2065-2071: one key, 0-9 hundred gold
            # (Java parsed any number; a non-digit is still Java's 1).
            key = inp.strip()[:1]
            offering = int(key) if key.isdigit() else 1
            self.current_count = offering * 100
            if not self._check_can_pay(self.current_count):
                self.state = ConvState.ANYTHING_ELSE
                return
            self.state = ConvState.BUY_ITEM
        elif self.state == ConvState.ANYTHING_ELSE:
            if inp.startswith("y"):
                self.state = ConvState.WAIT_BUY_INPUT
            else:
                self.state = ConvState.FAREWELL

    # --- Java OracleService.java:88-115 -------------------------------------
    def _get_oracle_info(self, amt: int) -> VendorItemDef | None:
        for item in self.vendor.items:
            if (item.item_type or "").upper() == "ORACLEINFO" and amt == item.price:
                return item
        return None

    def _check_can_pay(self, amt: int) -> bool:
        if amt == 0:
            # C64 SHP6 $9477 (LairWare Radrion[0], the line for nothing)
            self.display("And so the sage said unto thee 'If thou can solve my rhyme,")
            return False
        if amt > self._player().gold:
            self.display("BE OFF!")  # C64 SHP6 $945F
            cue(sfx.ERROR)  # the oracle, UltimaMisc.c:2077
            return False
        return True

    @staticmethod
    def _clue_text(item: VendorItemDef, owner: str) -> str:
        desc = item.description or ""
        if "%s" in desc:
            return desc % owner
        return desc

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        if self.state == ConvState.WAIT_BUY_INPUT:
            return ("How many 100g do you offer?", "(0-9)", True)
        return ("More?", "(y or n)", True)

    def _tag_for_state(self) -> str:
        return "offer" if self.state == ConvState.WAIT_BUY_INPUT else "more"


class HorseVendorDialog(BaseVendorDialog):
    """Java ``vendor/HorseService.java``. The horse item is keyed by the
    ``choice`` "y" (HorseService.java:69)."""

    #: Turned away for want of gold: no "Ah, too bad." after.
    _broke = False

    def init(self) -> None:
        # C64 SHP7 $9404 (Java HorseService.java:17-20: "Welcome friend!")
        self.welcome_message = "EQUINE EMPORIUM:"
        self.state = ConvState.WAIT_BUY_INPUT
        self._broke = False

    def next_dialog(self) -> bool:
        # Java HorseService.java:23-58
        if self.state == ConvState.WAIT_BUY_INPUT:
            self.display(self.welcome_message)
            self.ask("Can I interest thee in horses?")  # ours (no C64 line)
        elif self.state == ConvState.WAIT_BUY_ONE:
            # C64 SHP7 $941E-$9438 (LairWare 225-227): "4-Horses cost,
            # 800gp. will you buy?"
            item = self.vendor.get_item("y")
            n = self._party_size()
            price = self._price(item) if item is not None else 0
            self.display(f"{n}-Horses cost, {price}gp.")
            self.ask("will you buy?")
        elif self.state == ConvState.BUY_ITEM:
            # Java HorseService.java:33-44
            self._player().adjust_gold(-self._price(self.current_selected_item))
            self.display("May you ride fast and true!")  # C64 SHP7 $94A2
            if self.screen is not None:
                x, y = self.screen.get_current_map_coords()
                self.screen.add_creature({"tile": "horse", "x": x, "y": y})
                self.screen.board(x, y)
            return False
        elif self.state in (ConvState.DECLINE_BUY, ConvState.FAREWELL):
            if not self._broke:
                self.display("Ah, too bad.")  # C64 SHP7 $9457
            return False
        else:
            self.display(_WHAT)
            self.state = ConvState.WAIT_BUY_INPUT
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        # Java HorseService.java:61-85
        if self.state == ConvState.WAIT_BUY_INPUT:
            if inp.startswith("y"):
                self.state = ConvState.WAIT_BUY_ONE
            else:
                self.state = ConvState.DECLINE_BUY
        elif self.state == ConvState.WAIT_BUY_ONE:
            item = self.vendor.get_item("y")
            self.current_selected_item = item
            if inp.startswith("y") and self._check_can_pay(item):
                self.state = ConvState.BUY_ITEM
            else:
                self.state = ConvState.FAREWELL

    def _party_size(self) -> int:
        party = getattr(self.member, "party", None)
        return len(party.members) if party is not None else 1

    def _price(self, item: VendorItemDef) -> int:
        """LairWare UltimaMisc.c:2112: ``opnum = Party[2] * 200;`` -- a horse
        for each member (vendor.xml prices one horse)."""
        return item.price * self._party_size()

    # --- Java HorseService.java:87-103 --------------------------------------
    def _check_can_pay(self, item: VendorItemDef | None) -> bool:
        if item is None:
            self.display(_WHAT)
            return False
        if self._price(item) > self._player().gold:
            self.display("I'm sorry but you haven't the gold!")  # C64 SHP7 $9471
            cue(sfx.ERROR)  # the horses, UltimaMisc.c:2145
            self._broke = True
            return False
        return True

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        return ("Reply", "(y or n)", True)


def _typed_key(enum_cls, raw: object):
    """Key a member's weapons/armors dict: enum member when `raw` names one
    (vendor.xml weaponType/armorType strings match the Java enum names), the
    raw string otherwise — so lookups land on the Character's own buckets."""
    if isinstance(raw, enum_cls):
        return raw
    if raw is not None:
        try:
            return enum_cls[str(raw).upper()]
        except KeyError:
            return raw
    return raw


class BuySellVendorDialog(BaseVendorDialog):
    """The ASK_BUY_SELL machine shared by ``vendor/WeaponVendor.java`` and
    ``vendor/ArmorVendor.java`` — the two classes are line-for-line identical
    except for the inventory array they touch and one display quirk (Armor's
    WAIT_BUY_ONE prints only "Take it?", Weapon prints the description too).
    Buying credits the member's own weapon/armor list and debits the member's
    purse (`adjust_gold`).

    Selling keeps the Java conversation but follows LairWare's rules
    (``UltimaMisc.c`` shop cases 3 and 4, user 2026-11-23):

    - the shop pays its full price (the sell branch reads the same
      ``WeaponsArmour`` price as the buy branch; Java paid half);
    - it buys only what it stocks (the letter must be below the shop's
      ``opnum``; Java took the whole class catalog anywhere);
    - a sale that would take the seller past 9999 gold is cancelled and the
      item kept (``AddGold(..., FALSE)``, "More gold than thou can carry!
      Sale cancelled.");
    - the readied weapon / worn armour counts as owned and can be sold; when
      the last one goes, the member is back to hands / skin."""

    #: Java WeaponVendor.java:36-39 prints the description before "Take it?";
    #: ArmorVendor.java:35-37 does not (only "Take it?").
    _buy_one_shows_description = False

    #: The C64 shop's own lines (SHP3 weapons / SHP4 armour).
    _shop_name = ""
    _served_line = ""
    _done_line = ""
    _price_unit = "g"
    #: The C64 list's names (``AVAILABLE:`` rows), by vendor.xml type.
    _list_names: dict[str, str] = {}

    def init(self) -> None:
        # C64 SHP3/SHP4 $9410 "Welcome to the WEAPONS SHOP!" (Java
        # WeaponVendor.java:189-191 named the shop and its owner)
        self.welcome_message = f"Welcome to the {self._shop_name}!"
        self.state = ConvState.ASK_BUY_SELL

    def _list_row(self, item: VendorItemDef, count: int | None = None) -> str:
        """One C64 list row, ``B:DAGGERS-5g`` (vendor.xml's price); a sell
        row adds what the member owns, ``(2)``."""
        raw = item.weapon_type or item.armor_type
        raw = getattr(raw, "name", raw)
        name = self._list_names.get(str(raw or "").upper(), str(item.name).upper())
        row = f"{item.choice.upper()}:{name}-{item.price}{self._price_unit}"
        return row if count is None else f"{row} ({count})"

    # --- subclass hooks (weapon list vs armor list) -------------------------
    def _unit_key(self, item: VendorItemDef):
        raise NotImplementedError

    def _count_bucket(self) -> dict:
        raise NotImplementedError

    # --- common machine -----------------------------------------------------
    def _readied(self):
        """The member's readied weapon / worn armour (subclass hook)."""
        raise NotImplementedError

    def _unready(self) -> None:
        """Back to hands / skin (subclass hook)."""
        raise NotImplementedError

    def _owned(self, item: VendorItemDef) -> int:
        """LW counts include the readied piece (``Player[49 + n]``)."""
        key = self._unit_key(item)
        return self._count_bucket().get(key, 0) + (1 if self._readied() == key else 0)

    def _no_room(self) -> None:
        """LairWare UltimaMisc.c:1835-1840 / 1938-1943: a stack (the readied
        one counted) at 99 takes no more: message 260 "Not enough room!" and
        the item question again, nothing charged."""
        self._room_full()
        cue(sfx.ERROR)  # UltimaMisc.c:1838, 1941
        self.state = ConvState.WAIT_BUY_INPUT

    def _sell_catalog(self) -> list[VendorItemDef]:
        """LW: only what this shop stocks (letters below its ``opnum``)."""
        return list(self.vendor.items)

    def _catalog_item_for_choice(self, choice: str) -> VendorItemDef | None:
        return self.vendor.get_item(choice)

    def next_dialog(self) -> bool:
        if self.state == ConvState.ASK_BUY_SELL:
            self.display(self.welcome_message)
            self.ask("Buy or Sell?-")  # C64 $9450
        elif self.state == ConvState.WAIT_BUY_INPUT:
            # C64 $95C2 "AVAILABLE:" and its rows (Java WeaponVendor.java:24-31)
            rows = ["AVAILABLE:"] + _packed([self._list_row(item) for item in self.vendor.items])
            self.display("\n".join(rows))
            self.ask("Your interest?-")  # C64 $9474
        elif self.state == ConvState.WAIT_BUY_HOW_MANY:
            self.display(
                self._item_description(
                    self.current_selected_item, self.current_selected_item.price
                )
            )
            self.ask("AMOUNT-")  # C64 SHP3 $9795
        elif self.state == ConvState.WAIT_BUY_ONE:
            if self._buy_one_shows_description:
                self.display(
                    self._item_description(
                        self.current_selected_item, self.current_selected_item.price
                    )
                )
            self.ask("Take it?")  # ours (the C64 sells at the letter)
        elif self.state == ConvState.BUY_ITEM:
            # Java WeaponVendor.java:41-46
            bucket = self._count_bucket()
            key = self._unit_key(self.current_selected_item)
            bucket[key] = bucket.get(key, 0) + self.current_count
            self._player().adjust_gold(
                -self.current_selected_item.price * self.current_count
            )
            self.display(self._served_line)
            self.ask("Anything else?")  # C64 SHP5 $9512
        elif self.state == ConvState.WAIT_SELL_INPUT:
            # Java WeaponVendor.java:48-60 — what the member owns, as C64
            # list rows with the count
            owned = []
            for item in self._sell_catalog():
                count = self._owned(item)
                if count > 0:
                    owned.append(self._list_row(item, count))
            self.display("\n".join(["Excellent!"] + _packed(owned)))
            self.ask("for sale?-")  # C64 $953A
        elif self.state == ConvState.WAIT_SELL_HOW_MANY:
            self.display(
                f"I will give you {self.current_selected_item.price}gp each."
            )
            self.ask("AMOUNT-")
        elif self.state == ConvState.WAIT_SELL_ONE:
            self.display(
                f"I will give you {self.current_selected_item.price}gp for that"
                f" {self.current_selected_item.name}."
            )
            self.ask("Deal?")
        elif self.state == ConvState.WAIT_SELL_DONT_HAVE_THAT_MANY:
            # LW UltimaMisc.c shop case 3/4: a failed sale ends the visit
            # (message 212, then `return`). Java said "Anything else?" but
            # went back to Buy or Sell, so the question and the prompt
            # disagreed and any other answer replayed the welcome.
            if self.current_selected_item is None or self._owned(self.current_selected_item) < 1:
                self.display("You don't own one of those!")  # C64 $957B
            else:
                self.display("You don't have that many swine!")  # ours (no C64 line)
            return False
        elif self.state == ConvState.SELL_ITEM:
            player = self._player()
            amount = self.current_selected_item.price * self.current_count
            if player.gold + amount > 9999:
                # LW AddGold(rosNum, amount, FALSE) -> message 214, `return`
                self.display("More gold than thou can carry! Sale cancelled.")
                cue(sfx.ERROR)  # UltimaMisc.c:1884, 1980
                return False
            bucket = self._count_bucket()
            key = self._unit_key(self.current_selected_item)
            spare = bucket.get(key, 0)
            bucket[key] = max(0, spare - self.current_count)
            if self.current_count > spare:
                self._unready()  # the readied one went too: hands / skin
            player.gold = player.gold + amount
            self.display("Thank you!")  # C64 $95AE
            self.ask("Anything else?")
        elif self.state == ConvState.FAREWELL:
            self.display(self._done_line)
            return False
        else:
            self.display(_WHAT)
            self.state = ConvState.ASK_BUY_SELL
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        if self.state == ConvState.ASK_BUY_SELL:
            if inp.startswith("b"):
                self.state = ConvState.WAIT_BUY_INPUT
            elif inp.startswith("s"):
                self.state = ConvState.WAIT_SELL_INPUT
            # else: stays ASK_BUY_SELL (Java's empty else)
        elif self.state == ConvState.WAIT_BUY_INPUT:
            item = self.vendor.get_item(inp)
            if item is not None and self.check_can_pay(item):
                self.current_selected_item = item
                if self._owned(item) >= _ITEM_MAX:
                    self._no_room()
        elif self.state == ConvState.WAIT_BUY_HOW_MANY:
            try:
                count = int(inp)
            except ValueError:
                count = 1
            if not self.check_can_pay_count(self.current_selected_item, count):
                self.current_count = 0
            elif self._owned(self.current_selected_item) + count > _ITEM_MAX:
                self.current_count = 0
                self._no_room()
            else:
                self.current_count = count
        elif self.state == ConvState.WAIT_BUY_ONE:
            if inp.startswith("y"):
                self.current_count = 1
                self.state = ConvState.BUY_ITEM
            else:
                self.current_count = 0
                self.state = ConvState.ASK_BUY_SELL
        elif self.state == ConvState.BUY_ITEM:
            if inp.startswith("y"):
                self.state = ConvState.ASK_BUY_SELL
            else:
                self.state = ConvState.FAREWELL
        elif self.state == ConvState.WAIT_SELL_INPUT:
            # Java assigns currentSelectedItem even when null
            item = self._catalog_item_for_choice(inp)
            self.current_selected_item = item
            if item is None or self._owned(item) < 1:
                # LW 212 "You don't own one of those!" and the visit ends
                # (Java let an unowned item through to "Deal?" and sold it
                # from nothing)
                self.state = ConvState.WAIT_SELL_DONT_HAVE_THAT_MANY
            elif self._owned(item) > 1:
                self.state = ConvState.WAIT_SELL_HOW_MANY
            else:
                self.state = ConvState.WAIT_SELL_ONE
        elif self.state == ConvState.WAIT_SELL_HOW_MANY:
            try:
                count = int(inp)
            except ValueError:
                count = 1
            if self.current_selected_item is not None and count <= self._owned(
                self.current_selected_item
            ):
                self.current_count = count
                self.state = ConvState.SELL_ITEM
            else:
                self.state = ConvState.WAIT_SELL_DONT_HAVE_THAT_MANY
        elif self.state == ConvState.WAIT_SELL_ONE:
            if inp.startswith("y"):
                self.current_count = 1
                self.state = ConvState.SELL_ITEM
            else:
                self.current_count = 0
                self.state = ConvState.ASK_BUY_SELL
        elif self.state == ConvState.SELL_ITEM:
            if inp.startswith("y"):
                self.state = ConvState.WAIT_SELL_INPUT
            else:
                self.state = ConvState.FAREWELL

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        if self.state == ConvState.ASK_BUY_SELL:
            return ("Buy or Sell?-", "(b or s)", True)
        if self.state == ConvState.WAIT_BUY_INPUT:
            return ("Your interest?-", "(letter)", True)
        if self.state == ConvState.WAIT_BUY_HOW_MANY:
            return ("AMOUNT-", "", False)
        if self.state == ConvState.WAIT_SELL_INPUT:
            return ("for sale?-", "", True)
        if self.state == ConvState.WAIT_SELL_HOW_MANY:
            return ("AMOUNT-", "", False)
        # Playability ruling (playtest-1 fix batch, item 2): Java is a
        # free-text ConversationDialog with NO prompt strings — the question
        # itself is the prompt. Its three y/n questions are distinct
        # ("Take it?" WeaponVendor.java:38, "anything else?" :45, "Deal?"
        # :67), so the port's prompt affordance mirrors each question
        # instead of one shared "Reply (y or n)" string.
        if self.state == ConvState.WAIT_BUY_ONE:
            return ("Take it?", "(y or n)", True)
        if self.state in (ConvState.BUY_ITEM, ConvState.SELL_ITEM):
            # WeaponVendor.java:45 ("A fine choice! anything else?") and :78
            # ("Fine! Anything else?") are the same y/n question shape.
            return ("Anything else?", "(y or n)", True)
        if self.state == ConvState.WAIT_SELL_ONE:
            return ("Deal?", "(y or n)", True)
        return ("Reply", "(y or n)", True)

    _TAGS = {
        ConvState.ASK_BUY_SELL: "buy_sell",
        ConvState.WAIT_BUY_INPUT: "item",
        ConvState.WAIT_BUY_HOW_MANY: "count",
        ConvState.WAIT_SELL_INPUT: "sell_item",
        ConvState.WAIT_SELL_HOW_MANY: "sell_count",
        ConvState.BUY_ITEM: "more",
        ConvState.SELL_ITEM: "more",
    }

    def _tag_for_state(self) -> str:
        return self._TAGS.get(self.state, "confirm")


class WeaponVendorDialog(BuySellVendorDialog):
    """Java ``vendor/WeaponVendor.java``."""

    _buy_one_shows_description = True  # WeaponVendor.java:36-39
    _shop_name = "WEAPONS SHOP"
    _served_line = "Here you are may it serve well!"  # C64 SHP3 $950E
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
    """Java ``vendor/ArmorVendor.java``."""

    _buy_one_shows_description = False  # ArmorVendor.java:35-37 — "Take it?" only
    _shop_name = "ARMOUR SHOP"
    _no_gold_line = "I'm very sorry but you haven't the gold!"  # C64 SHP4 $94B1
    _served_line = "Here you are may it serve you well!"  # C64 SHP4 $951A
    _done_line = "oh well, maybe next time."  # C64 SHP4 $94E1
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
    """Java ``vendor/GuildVendor.java``. The check_can_pay override has NO
    state write on the insufficient-funds branch and prints the C64's "I'm
    sorry, but you have not the funds!" before the visit ends; purchases credit the MEMBER's own
    gems/keys/torches/powder fields (Java BUY_ITEM), never a party pool."""

    def init(self) -> None:
        # C64 SHP5 $9400 (Java GuildVendor.java:14-17: "Avast ye mate!")
        self.welcome_message = "THE GUILD"
        self.state = ConvState.ASK_BUY

    #: C64 SHP5 $9400's names (``Keys-50g``, ``Torches-5/30g``), by kind.
    _LIST_NAMES = {"key": "Keys", "torch": "Torches", "powder": "Powders", "gem": "Gems"}

    def _list_row(self, item: VendorItemDef) -> str:
        """``A:Torches-5/30g``: the port's letter, the C64's name and form,
        vendor.xml's price and bundle."""
        kind = (item.guild_item_type or "").lower()
        name = self._LIST_NAMES.get(kind, str(item.name))
        qty = f"{item.quantity}/" if (item.quantity or 1) > 1 else ""
        return f"{item.choice.upper()}:{name}-{qty}{item.price}g"

    def next_dialog(self) -> bool:
        # Java GuildVendor.java:20-84
        if self.state == ConvState.ASK_BUY:
            self.display(self.welcome_message)
            self.ask("Like to see my goods?")  # ours (no C64 line)
        elif self.state == ConvState.WAIT_BUY_INPUT:
            # C64 SHP5 $9400 "WE HAVE:" and its rows
            rows = ["WE HAVE:"] + [self._list_row(item) for item in self.vendor.items]
            self.display("\n".join(rows))
            self.ask("YOUR NEED:")
        elif self.state == ConvState.WAIT_BUY_ONE:
            self.display(
                self._item_description(
                    self.current_selected_item, self.current_selected_item.price
                )
            )
            self.ask("Will ya buy?")  # ours (the C64 sells at the letter)
        elif self.state == ConvState.BUY_ITEM:
            # Java GuildVendor.java:44-64 — member-level fields
            player = self._player()
            field = self._field(self.current_selected_item)
            if field is not None:
                # LairWare GuildGive (UltimaMisc.c:2177-2180): capped at 99.
                setattr(
                    player, field,
                    min(_ITEM_MAX, getattr(player, field, 0) + self.current_selected_item.quantity),
                )
            player.adjust_gold(-self.current_selected_item.price)
            self.ask("Anything else?")  # C64 SHP5 $9512
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.ANYTHING_ELSE:
            self.ask("Anything else?")
        elif self.state == ConvState.DECLINE_BUY:
            # Java GuildVendor.java:69-72 (unreachable dead branch — no
            # setResponse path sets DECLINE_BUY — but the strings are kept).
            self.state = ConvState.FAREWELL
        elif self.state == ConvState.FAREWELL:
            if not self._broke:
                self.display("Thank you, come again!")  # C64 SHP5 $9465
            return False
        else:
            self.display(_WHAT)
            self.state = ConvState.ANYTHING_ELSE
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        # Java GuildVendor.java:87-116
        if self.state in (ConvState.ASK_BUY, ConvState.ANYTHING_ELSE):
            if inp.startswith("y"):
                self.state = ConvState.WAIT_BUY_INPUT
            else:
                self.state = ConvState.FAREWELL
        elif self.state == ConvState.WAIT_BUY_INPUT:
            item = self.vendor.get_item(inp)
            field = self._field(item) if item is not None else None
            if field is not None and getattr(self._player(), field, 0) + item.quantity > _ITEM_MAX:
                # LairWare UltimaMisc.c:2036-2040: a stack that would pass 99
                # -> message 260 "Not enough room!" and the list again (goto
                # shop5a), before any gold is asked for.
                self._room_full()
                cue(sfx.ERROR)  # UltimaMisc.c:2038
            elif item is not None and self.check_can_pay(item):
                self.current_selected_item = item
                self.state = ConvState.WAIT_BUY_ONE
            else:
                self.state = ConvState.FAREWELL

        elif self.state == ConvState.WAIT_BUY_ONE:
            if inp.startswith("y"):
                self.current_count = 1
                self.state = ConvState.BUY_ITEM
            else:
                self.current_count = 0
                self.state = ConvState.FAREWELL

    _FIELDS = {"gem": "gems", "key": "keys", "powder": "powder", "torch": "torches"}

    def _field(self, item: VendorItemDef) -> str | None:
        """The member field a guild item fills (Java GuildVendor BUY_ITEM)."""
        return self._FIELDS.get((item.guild_item_type or "").lower())

    # --- Java GuildVendor.java:119-134 ---------------------------------------
    #: Turned away for want of gold (LairWare GuildPay returns at once).
    _broke = False

    def check_can_pay(self, item: VendorItemDef | None) -> bool:
        if item is None:
            self.display(_WHAT)
            self.state = ConvState.ASK_BUY_SELL
            return False
        if item.price > self._player().gold:
            self.display("I'm sorry, but you have not the funds!")  # C64 SHP5 $94E0
            self._broke = True
            return False
        return True

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        if self.state == ConvState.ASK_BUY:
            return ("Buy?", "(y or n)", True)
        if self.state == ConvState.ANYTHING_ELSE:
            return ("Anything else?", "(y or n)", True)
        if self.state == ConvState.WAIT_BUY_INPUT:
            return ("YOUR NEED:", "", True)
        if self.state == ConvState.WAIT_BUY_ONE:
            return ("Will ya buy?", "(y or n)", True)
        return ("Reply", "(y or n)", True)

    def _tag_for_state(self) -> str:
        if self.state == ConvState.WAIT_BUY_INPUT:
            return "item"
        if self.state == ConvState.ANYTHING_ELSE:
            return "more"
        return "confirm"


class HealerVendorDialog(BaseVendorDialog):
    """Java ``vendor/HealerService.java``. The heal itself lives on
    PartyMember.heal (Party.java:381-433); the healer charges NOTHING when
    the heal returns False (HealerService.java:58-64) — the price is debited
    only on success."""

    def init(self) -> None:
        # C64 SHP2 $9400 (Java HealerService.java:13-16 named the temple and
        # its owner)
        self.welcome_message = "CLERICAL HEALING"
        self.state = ConvState.WAIT_NEED_HELP

    #: C64 SHP2 $9400's sacraments and $94EE-$960C's prompts, by heal type.
    _SACRAMENTS = {
        "CURE": "Curing", "FULLHEAL": "Healing",
        "RESURRECT": "Resurrection", "RECALL": "Recallings",
    }
    _WHOM = {
        "CURE": "Cure whom?-", "FULLHEAL": "Heal whom?-",
        "RESURRECT": "Resurrect whom?-", "RECALL": "Recall whom?-",
    }
    #: C64 SHP2 $94B7-$95D8 ("A curing will cost 100 g.p. Wilt thou pay?"),
    #: with vendor.xml's price.
    _COSTS = {
        "CURE": "A curing will cost {} g.p.", "FULLHEAL": "Healings cost {} g.p.",
        "RESURRECT": "Resurrection cost {} g.p.", "RECALL": "Recallings cost {} g.p.",
    }

    @staticmethod
    def _heal_key(item: VendorItemDef | None) -> str:
        raw = getattr(item, "heal_type", None)
        return str(getattr(raw, "name", raw) or "").upper()

    def next_dialog(self) -> bool:
        # Java HealerService.java:19-83
        if self.state == ConvState.WAIT_NEED_HELP:
            self.display(self.welcome_message)
            self.ask("Are you in need of help?")  # ours (no C64 line)
        elif self.state == ConvState.WAIT_GIVE_BLOOD:
            self.ask("Art thou willing to give 100 pts of thy blood to aid others?")
        elif self.state == ConvState.GIVE_BLOOD:
            self._player().hp = self._player().hp - 100
            self.display("Thou art a great help. We are in dire need!")
        elif self.state == ConvState.WAIT_WHICH_SERVICE:
            # C64 SHP2 $9400 "SACRAMENTS: 1-Curing, 2-Healing, ..." with the
            # port's letters
            items = list(self.vendor.items)
            rows = ["SACRAMENTS:"]
            for i, item in enumerate(items):
                name = self._SACRAMENTS.get(self._heal_key(item), str(item.name))
                rows.append(f" {item.choice.upper()}-{name}{'.' if i == len(items) - 1 else ','}")
            self.display("\n".join(rows))
            self.ask("Your needs:")
        elif self.state == ConvState.WAIT_WHO_SERVICE:
            self.ask(self._WHOM.get(self._heal_key(self.current_selected_item), "Heal whom?-"))
        elif self.state == ConvState.WAIT_PERFORM_SERVICE:
            item = self.current_selected_item
            cost = self._COSTS.get(self._heal_key(item), "Healings cost {} g.p.")
            self.display(cost.format(item.price))
            self.ask("Wilt thou pay?")
        elif self.state == ConvState.PERFORM_SERVICE:
            # Java HealerService.java:50-69
            party = getattr(self.member, "party", None)
            members = party.members if party is not None else [self.member]
            if self.current_count <= 0 or self.current_count > len(members):
                self.current_count = 1
            pm = members[self.current_count - 1] if members else None
            if pm is None:
                return True  # Java `break`: nothing displayed, state unchanged
            if pm.heal(self.current_selected_item.heal_type):
                # SpellNoize: the original's warble $FD($C0,$80) (LairWare
                # UltimaMisc.c:2217, "was Whine(0xC0,0x80)").
                cue(sfx.HEAL)
                self._player().adjust_gold(-self.current_selected_item.price)
                self.display("There you are. Please be more careful next time.")  # ours
            else:
                self.display(f"{pm.name}, thou art not in need of such service.")  # ours
            self.ask("Anything else?")  # C64 SHP5 $9512
            self.state = ConvState.ANYTHING_ELSE
        elif self.state == ConvState.FAREWELL:
            self.display("Fare thee well, my children.")  # C64 SHP2 $947C
            return False
        else:
            self.display(_WHAT)
            self.state = ConvState.WAIT_NEED_HELP
        return True

    def set_response(self, input: str) -> None:
        inp = (input or "").lower()
        # Java HealerService.java:86-146
        if self.state in (ConvState.WAIT_NEED_HELP, ConvState.ANYTHING_ELSE):
            if inp.startswith("y"):
                self.state = ConvState.WAIT_WHICH_SERVICE
            elif self._player().hp >= 400:
                self.state = ConvState.WAIT_GIVE_BLOOD
            else:
                # USER-APPROVED PLAYABILITY FIX (2026-11-16, item 44): Java
                # HealerService.java:94-96 loops back to WAIT_NEED_HELP,
                # trapping hp < 400 in an infinite prompt; exit via FAREWELL.
                self.state = ConvState.FAREWELL
        elif self.state == ConvState.WAIT_WHICH_SERVICE:
            item = self.vendor.get_item(inp)
            if item is not None and self.check_can_pay(item):
                self.current_selected_item = item
                self.state = ConvState.WAIT_WHO_SERVICE
            else:
                self.state = ConvState.WAIT_NEED_HELP
        elif self.state == ConvState.WAIT_WHO_SERVICE:
            try:
                count = int(inp)
            except ValueError:
                count = 1
            self.current_count = count
            self.state = ConvState.WAIT_PERFORM_SERVICE
        elif self.state == ConvState.WAIT_PERFORM_SERVICE:
            if inp.startswith("y"):
                self.state = ConvState.PERFORM_SERVICE
            else:
                # C64 SHP2 $9641 (LairWare Clerical's 232)
                self.display("Without proper offerings I can not help!")
                self.state = ConvState.WAIT_NEED_HELP
        elif self.state == ConvState.WAIT_GIVE_BLOOD:
            if inp.startswith("y"):
                self.state = ConvState.GIVE_BLOOD
            else:
                # USER-APPROVED PLAYABILITY FIX (2026-11-16, item 44): Java
                # HealerService.java:131-133 loops back to WAIT_NEED_HELP;
                # declining blood donation exits cleanly via FAREWELL.
                self.state = ConvState.FAREWELL
        elif self.state == ConvState.GIVE_BLOOD:
            if inp.startswith("y"):
                self.state = ConvState.WAIT_NEED_HELP
            else:
                self.state = ConvState.FAREWELL

    # --- Java HealerService.java:149-164 -------------------------------------
    def check_can_pay(self, item: VendorItemDef | None) -> bool:
        if item is None:
            self.display(_WHAT)
            return False
        if item.price > self._player().gold:
            self.display("I'm sorry but thou hast not gold enough.")  # C64 SHP2 $967F
            cue(sfx.ERROR)  # Clerical, UltimaMisc.c:2203
            return False
        return True

    def _prompt_for_state(self) -> tuple[str, str, bool]:
        if self.state == ConvState.WAIT_NEED_HELP:
            return ("In need of help?", "(y or n)", True)
        if self.state == ConvState.ANYTHING_ELSE:
            return ("Anything else?", "(y or n)", True)
        if self.state == ConvState.WAIT_WHICH_SERVICE:
            return ("Your needs:", "(letter)", True)
        if self.state == ConvState.WAIT_WHO_SERVICE:
            return ("Heal whom?-", "", True)
        if self.state == ConvState.WAIT_PERFORM_SERVICE:
            return ("Wilt thou pay?", "(y or n)", True)
        if self.state == ConvState.WAIT_GIVE_BLOOD:
            return ("Give blood?", "(y or n)", True)
        if self.state == ConvState.GIVE_BLOOD:
            return ("More help?", "(y or n)", True)
        return ("Reply", "(y or n)", True)

    def _tag_for_state(self) -> str:
        if self.state == ConvState.WAIT_WHICH_SERVICE:
            return "item"
        if self.state == ConvState.WAIT_WHO_SERVICE:
            return "who"
        if self.state in (ConvState.ANYTHING_ELSE, ConvState.WAIT_GIVE_BLOOD, ConvState.GIVE_BLOOD):
            return "more"
        return "confirm"


#: Java ``VendorClassSet.getVendorImpl`` (vendor/VendorClassSet.java:58-94).
#: All eight Java ``InventoryType`` impls are ported; unknown types still map
#: to None so the town screen keeps its generic-menu fallback.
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
