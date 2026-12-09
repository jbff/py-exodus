"""LairWare parity, batch S (shops and services).

Each test pins one rule from the LairWare Mac port (refs/ultima3/Sources),
the rules authority; the docstring quotes the File.c:line it ports. Ledger:
docs/superpowers/plans/lw-parity-ledger.md, table "S - Shops".
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from py_exodus.assets import AssetManager
from py_exodus.constants import ArmorType, Profession, Race, Status, Transport, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens.town import TownScreen

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def assets():
    am = AssetManager()
    am.load_tiles()
    am.load_definitions()
    return am


def _party(*golds: int) -> Party:
    members = [
        PartyMember(Character(f"Hero{i}", "M", Race.HUMAN, Profession.FIGHTER, hp=300))
        for i in range(len(golds) or 1)
    ]
    party = Party(members, x=10, y=10, transport=Transport.FOOT)
    for m, g in zip(party.members, golds or (1000,)):
        m.gold = g
    return party


def _vendor(assets, town: str, vtype: str):
    for v in assets.vendor_classes[vtype].vendors:
        if v.id.upper() == town.upper():
            return v
    raise LookupError((town, vtype))


def _log(town: TownScreen) -> str:
    lines = list(town.text_log.history)
    if town.text_log.is_waiting_for_input:
        lines.append(town.text_log.current_prompt)
    return " ".join(" ".join(lines).split())


def _shop(vendor, party: Party, member: int = 0) -> TownScreen:
    town = TownScreen(party=party, map_id=1)
    town._start_vendor_shopping(vendor, buyer=party.members[member])
    return town


# --- Transact: which shop is where -------------------------------------------

_LW_SHOP = {0: "TAVERNINFO", 1: "FOOD", 2: "HEALER", 3: "WEAPON", 4: "ARMOR",
            5: "GUILDITEM", 6: "ORACLEINFO", 7: "HORSE"}


def _counter_stands(town: str, x: int, y: int) -> list[tuple[int, int]]:
    """Where a party can stand to Transact with the merchant at (x, y): a
    counter tile (0x94..0xE7, port tiles 37..57) between them, and floor or
    grass (not wall, water or another shopkeeper) to stand on."""
    d = json.loads((ROOT / "assets" / "maps" / f"{town.lower()}.json").read_text())
    keepers = {(n["x"], n["y"]) for n in d["npcs"] if n["tile"] == 16}
    under = {(n["x"], n["y"]): n["underlying"] for n in d["npcs"]}
    stands = []
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        px, py = x - 2 * dx, y - 2 * dy
        if not (0 <= px < 64 and 0 <= py < 64) or (px, py) in keepers:
            continue
        if 37 <= d["tiles"][y - dy][x - dx] <= 57 and under.get((px, py), d["tiles"][py][px]) in (1, 2, 8):
            stands.append((px, py))
    return stands


def test_transact_every_shop_type_is_its_counter_row(assets):
    """UltimaMain.c:2313-2324: Transact needs a counter tile (0x94..0xE7)
    with the merchant (0x40) behind it, and the shop is ``shopNum = (ypos &
    0x07)``, the party's row. Every shop in data/shops.json is such a merchant
    and each spot a party can Transact with it from selects its own shop
    type. (LCB's barkeep at (17, 12), boxed in behind his neighbour, has no spot until he
    walks.)"""
    for vtype, vc in assets.vendor_classes.items():
        for v in vc.vendors:
            stands = _counter_stands(v.id, v.start_x, v.start_y)
            assert stands or (v.id, v.start_x, v.start_y) == ("LCB", 17, 12), (v.id, v.start_x, v.start_y)
            assert all(_LW_SHOP[py & 7] == vtype for _px, py in stands), (v.id, v.start_x, v.start_y, vtype)


def test_transact_lairware_shop_list(assets):
    """UltimaMain.c:2313-2324 on the town maps: Devil Guard has the horse
    shop at (11, 13) (stand row 15 -> 7), Grey has none; Death Gulch
    (52, 35), Montor West (32, 51) and Moon (18, 51) have grocers (row & 7
    == 1); the Castle British cook at (16, 21) has no counter, so he talks
    ("Like the food?") and sells nothing."""
    def at(town, x, y):
        return assets.get_vendor(town, x, y)

    assert at("DEVIL", 11, 13).vendor_type == "HORSE"
    assert all(v.id.upper() != "GREY" for v in assets.vendor_classes["HORSE"].vendors)
    for town, x, y in (("DEATH", 52, 35), ("MONTOR_W", 32, 51), ("MOON", 18, 51)):
        assert at(town, x, y).vendor_type == "FOOD", town
    assert at("BRITISH", 16, 21) is None


# --- Weapons and armour: prices, Dawn's stock, the 99 cap --------------------


def test_weaponlist_prices_and_dawn_stock(assets):
    """UltimaMisc.c:1794-1796, 1897-1899: ``opnum = 'I'; if (Party[4] == 37)
    opnum = 'P';`` (armour 'F' / 'H'): Dawn (Sosaria x 37) sells weapons
    B..O and armour B..G, every other shop B..H and B..E, at WeaponsArmour
    prices (index input + 25 / input + 41)."""
    weapons = [5, 30, 60, 125, 350, 200, 250, 400, 1050, 800, 1200, 2700, 6550, 4550]
    armour = [75, 195, 575, 2500, 6130, 8250]
    for v in assets.vendor_classes["WEAPON"].vendors:
        n = 14 if v.id.upper() == "DAWN" else 7
        assert [i.price for i in v.items] == weapons[:n], (v.id, v.start_x, v.start_y)
        assert [i.choice for i in v.items] == [chr(ord("b") + k) for k in range(n)]
    for v in assets.vendor_classes["ARMOR"].vendors:
        n = 6 if v.id.upper() == "DAWN" else 4
        assert [i.price for i in v.items] == armour[:n], (v.id, v.start_x, v.start_y)


def test_shop_weapon_buy_refused_at_99(assets):
    """UltimaMisc.c:1835-1840: ``if (Player[rosNum][49 + input] > 98) {
    UPrintMessageRewrapped(260); ... goto shop3; }`` -- the count includes
    the readied weapon; at 99 the shop says "Not enough room!" and asks
    again, charging nothing."""
    party = _party(5000)
    m = party.members[0]
    m.weapon = WeaponType.DAGGER
    m.weapons[WeaponType.DAGGER] = 98  # 99 with the readied one
    town = _shop(_vendor(assets, "LCB", "WEAPON"), party)
    for key in ("n", "b", "b"):
        town.text_log.submit_input(key)
    assert "Not enough room!" in _log(town)
    assert m.gold == 5000 and m.weapons[WeaponType.DAGGER] == 98
    assert "Your interest?-" in town.text_log.current_prompt
    assert town.text_log.prompt_tag == "shop:full"  # autoplay walks away


def test_shop_weapon_buy_up_to_99(assets):
    """UltimaMisc.c:1835-1848: one piece a letter; at 98 one more fits
    (98 -> 99), the next is refused with message 260 and not charged."""
    party = _party(5000)
    m = party.members[0]
    m.weapons[WeaponType.DAGGER] = 97
    town = _shop(_vendor(assets, "LCB", "WEAPON"), party)
    for key in ("n", "b", "b", "b"):
        town.text_log.submit_input(key)
    assert m.weapons[WeaponType.DAGGER] == 99 and m.gold == 4990
    assert "Not enough room!" not in _log(town)
    town.text_log.submit_input("b")
    assert "Not enough room!" in _log(town)
    assert m.weapons[WeaponType.DAGGER] == 99 and m.gold == 4990


def test_shop_armour_buy_refused_at_99(assets):
    """UltimaMisc.c:1938-1943: ``if (Player[rosNum][41 + input] > 98)`` ->
    message 260, nothing charged (worn armour counts)."""
    party = _party(5000)
    m = party.members[0]
    m.armor = ArmorType.CLOTH
    m.armors[ArmorType.CLOTH] = 98
    town = _shop(_vendor(assets, "LCB", "ARMOR"), party)
    for key in ("n", "b", "b"):
        town.text_log.submit_input(key)
    assert "Not enough room!" in _log(town)
    assert m.gold == 5000 and m.armors[ArmorType.CLOTH] == 98


def test_autoplay_walks_away_from_a_full_stack(assets):
    """Autoplay answers the item question again after message 260 "Not
    enough room!" (UltimaMisc.c:1835-1840 re-asks) with ESC, not the same
    letter forever."""
    import pygame

    from py_exodus.autoplay.controller import AutoPlayController
    from py_exodus.state_machine import StateMachine

    party = _party(5000)
    m = party.members[0]
    m.weapons[WeaponType.DAGGER] = 99
    town = _shop(_vendor(assets, "LCB", "WEAPON"), party)
    for key in ("n", "b", "b"):
        town.text_log.submit_input(key)
    assert "Not enough room!" in _log(town)
    ctrl = AutoPlayController(enabled=True)
    ctrl._shop_item_letter = "b"
    sm = StateMachine(asset_mgr=assets, audio=None)
    assert ctrl._handle_town_prompt(sm, town) == pygame.K_ESCAPE


def _autoplay_visit(assets, town, setup):
    """Let autoplay answer the shop until it walks away; the keys it sent."""
    import pygame

    from py_exodus.autoplay.controller import AutoPlayController
    from py_exodus.state_machine import StateMachine

    ctrl = AutoPlayController(enabled=True)
    setup(ctrl)
    sm = StateMachine(asset_mgr=assets, audio=None)
    sent = []
    while town.text_log.is_waiting_for_input and len(sent) < 20:
        key = ctrl._handle_town_prompt(sm, town)
        if key == pygame.K_ESCAPE:
            sent.append("ESC")
            town.text_log.handle_escape()
        else:
            sent.append(pygame.key.name(key))
            town.text_log.submit_input(pygame.key.name(key))
    return sent


def test_autoplay_sells_one_piece_a_letter(assets):
    """C64 SHP3 / LairWare shop case 3: a sale is one piece a letter, and
    "for sale?-" comes back after each; autoplay answers the letter once a
    piece and walks away when the plan is done."""
    party = _party(0)
    m = party.members[0]
    m.weapons[WeaponType.DAGGER] = 3
    town = _shop(_vendor(assets, "LCB", "WEAPON"), party)

    def setup(ctrl):
        ctrl._sell_plan = (1, "b", 2)
        ctrl._sell_asked = False

    assert _autoplay_visit(assets, town, setup) == ["n", "s", "b", "b", "ESC"]
    assert m.weapons[WeaponType.DAGGER] == 1 and m.gold == 10


def test_autoplay_buys_one_piece_a_visit(assets):
    party = _party(1000)
    m = party.members[0]
    town = _shop(_vendor(assets, "LCB", "WEAPON"), party)

    def setup(ctrl):
        ctrl._shop_item_letter = "c"

    assert _autoplay_visit(assets, town, setup) == ["n", "b", "c", "ESC"]
    assert m.weapons[WeaponType.MACE] == 1 and m.gold == 970


def test_autoplay_guild_and_healer_c64_keys(assets):
    """The guild takes K/T/P/G and the healer 1-4 (C64 SHP5, SHP2)."""
    party = _party(1000)
    m = party.members[0]
    town = _shop(_vendor(assets, "FAWN", "GUILDITEM"), party)
    assert _autoplay_visit(assets, town, lambda c: setattr(c, "_shop_item_letter", "k")) == ["k", "n"]
    assert m.keys == 1 and m.gold == 950

    party = _party(1000, 0)
    party.members[1].status = Status.POISONED
    town = _shop(_vendor(assets, "BRITISH", "HEALER"), party)

    def setup(ctrl):
        ctrl._shop_item_letter = "1"
        ctrl._heal_patient_idx = 2

    assert _autoplay_visit(assets, town, setup) == ["1", "2", "y"]
    assert party.members[1].status == Status.GOOD and party.members[0].gold == 900


# --- Grocer --------------------------------------------------------------------


def test_grocer_one_gold_per_ration(assets):
    """UltimaMisc.c:1660-1690 (message 192 "RATIONS: 1 g.p. EACH, How many
    would you like?"): every grocer sells single rations at 1 gold each; the
    count is the food bought."""
    for v in assets.vendor_classes["FOOD"].vendors:
        (item,) = v.items
        assert (item.price, item.quantity) == (1, 1), v.id
    party = _party(500)
    m = party.members[0]
    m.food = 100
    town = _shop(_vendor(assets, "YEW", "FOOD"), party)
    town.text_log.submit_input("137")
    assert m.food == 237 and m.gold == 363


def test_grocer_not_enough_room_past_9999(assets):
    """UltimaMisc.c:1668-1673: ``if (input > (9999 - existingFood)) {
    UPrintMessageRewrapped(260); ... goto shop1; }`` -- refused and asked
    again; exactly the room left is sold."""
    party = _party(500)
    m = party.members[0]
    m.food = 9900
    town = _shop(_vendor(assets, "YEW", "FOOD"), party)
    town.text_log.submit_input("100")
    assert "Not enough room!" in _log(town)
    assert m.food == 9900 and m.gold == 500
    assert town.text_log.current_prompt == "How many?-"
    assert town.text_log.prompt_tag == "shop:full"
    town.text_log.submit_input("99")
    assert m.food == 9999 and m.gold == 401


# --- Pub -------------------------------------------------------------------------


def _pub(assets, gold: int = 500):
    party = _party(gold)
    town = _shop(_vendor(assets, "FAWN", "TAVERNINFO"), party)
    return party.members[0], town


def test_pub_drink_costs_seven(assets):
    """UltimaMisc.c:1609-1619 (message 186 "It cost 7 g.p."; C64 SHP0
    $941E "IT COST 7g"): ``if (input < 7)`` -> "LEAVE MY SHOP! YOU SCUM!!"
    and the visit ends, nothing paid."""
    m, town = _pub(assets)
    assert "IT COST 7g YOU PAY?-" in _log(town)
    town.text_log.submit_input("6")
    assert m.gold == 500
    assert not town.text_log.is_waiting_for_input


@pytest.mark.parametrize(
    "pay, clue",
    [
        (7, "Thank you,"),  # C64 SHP0 $94B0 (LairWare: "Thank you, kindly!")
        (9, "Thank you,"),
        (10, "Ambrosia, ever heard of it?"),
        (29, "Dawn, the city of myths & magic!"),
        (30, "The conjunction of the moons finds link!"),
        (45, "Nasty creatures, nasty dark"),
        (50, "None return or so I'm told"),
        (60, "Shrines of knowledge"),
        (70, "Fountains fair & fountains foul"),
        (80, "EXODUS: Ultima III which is next?"),
        (99, "Seek ye out the Lord of Time"),
    ],
)
def test_pub_clue_by_amount_paid(assets, pay, clue):
    """UltimaMisc.c:1628-1632: the whole payment is taken and the line is
    ``Pub[input / 10]`` (Pub.plist, ten lines for 7-9, 10-19, ... 90-99)."""
    m, town = _pub(assets)
    town.text_log.submit_input(str(pay))
    assert m.gold == 500 - pay
    assert clue in _log(town)


def test_pub_pays_at_most_two_digits(assets):
    """UltimaMisc.c:1612 ``input = UInputNum(tx, ty);`` and UltimaText.c:469-
    479: UInputNum reads two characters, so 99 is the most a drink costs."""
    m, town = _pub(assets)
    town.text_log.submit_input("150")
    assert m.gold == 500 - 15
    assert "Ambrosia, ever heard of it?" in _log(town)


def test_pub_empty_answer_pays_nothing_and_is_thrown_out(assets):
    """UInputNum of an empty line is 0 (UltimaText.c:469-479), under the 7:
    nothing paid, the visit over."""
    m, town = _pub(assets)
    town.text_log.submit_input("")
    assert m.gold == 500
    assert "LEAVE MY SHOP! YOU SCUM!!" in _log(town)
    assert not town.text_log.is_waiting_for_input


# --- Oracle ----------------------------------------------------------------------


def test_oracle_offering_is_one_digit(assets):
    """UltimaMisc.c:2065-2071: ``while (... (input < 0 || input > 9)) input =
    CursorKey(false) - '0';`` then ``input *= 100`` -- one key, 0-9 hundred
    gold. A typed "15" is the 1 (100 gold and Radrion[1]), never 1,500."""
    party = _party(5000)
    m = party.members[0]
    town = _shop(_vendor(assets, "BRITISH", "ORACLEINFO"), party)
    assert town.text_log.single_char
    town.text_log.submit_input("15")
    assert m.gold == 4900
    assert "you'll learn of marks & playing cards & hidden holy shrines." in _log(town)


def test_oracle_ignores_a_key_that_is_no_digit(assets):
    """The same loop: a key outside 0-9 is no answer. Nothing is paid, the
    question stands, and the greeting is not said again."""
    party = _party(5000)
    m = party.members[0]
    town = _shop(_vendor(assets, "BRITISH", "ORACLEINFO"), party)
    greetings = _log(town).count("PROPHET OF LIFE")
    town.text_log.submit_input("x")
    assert m.gold == 5000
    assert town.text_log.is_waiting_for_input and town.text_log.single_char
    assert _log(town).count("PROPHET OF LIFE") == greetings
    town.text_log.submit_input("2")
    assert m.gold == 4800


# --- Healer ------------------------------------------------------------------------


def test_clerical_prices(assets):
    """UltimaMisc.c:1726, 1743, 1760, 1777: Clerical(rosNum, 100 / 200 / 500
    / 900) for curing, healing, resurrection and recalling."""
    for v in assets.vendor_classes["HEALER"].vendors:
        assert [(i.heal_type, i.price) for i in v.items] == [
            ("CURE", 100), ("FULLHEAL", 200), ("RESURRECT", 500), ("RECALL", 900)
        ], (v.id, v.start_x, v.start_y)


def test_clerical_heal_any_member_even_dead():
    """UltimaMisc.c:1747-1750: healing sets HP to max HP with no status test
    (``Player[..][26] = Player[..][28]``): a dead member is healed too (and
    stays dead)."""
    m = PartyMember(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=300))
    m.status = Status.DEAD
    m.hp = 0
    assert m.heal("FULLHEAL") is True
    assert m.hp == m.max_hp and m.status == Status.DEAD


def test_clerical_resurrect_and_recall_keep_hp():
    """UltimaMisc.c:1766-1767, 1783-1784: ``if (..[17] == 'D') ..[17] =
    'G';`` (and 'A' -> 'G'): only the status changes; HP is left as it is
    (0 for the dead, or the max a Healing gave first)."""
    m = PartyMember(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=300))
    m.status = Status.DEAD
    m.hp = 0
    assert m.heal("RESURRECT") is True
    assert m.status == Status.GOOD and m.hp == 0
    m.status = Status.ASH
    m.hp = m.max_hp
    assert m.heal("RECALL") is True
    assert m.status == Status.GOOD and m.hp == m.max_hp


# --- Guild -------------------------------------------------------------------------


def test_guild_prices_and_quantities(assets):
    """UltimaMisc.c:2010-2023: torches 5 for 30, keys 50, powders 90, gems
    75 (one each)."""
    want = {"torch": (30, 5), "key": (50, 1), "powder": (90, 1), "gem": (75, 1)}
    for v in assets.vendor_classes["GUILDITEM"].vendors:
        got = {i.guild_item_type: (i.price, i.quantity) for i in v.items}
        assert got == want, (v.id, v.start_x, v.start_y)


def test_guild_not_enough_room_past_99(assets):
    """UltimaMisc.c:2036-2040: ``if (Player[rosNum][attrib] + qty > 99) {
    UPrintMessageRewrapped(260); ErrorTone(); goto shop5a; }`` -- 95 torches
    can't take a bundle of 5 (nothing charged); 94 can (to 99)."""
    party = _party(1000)
    m = party.members[0]
    m.torches = 95
    town = _shop(_vendor(assets, "FAWN", "GUILDITEM"), party)
    town.text_log.submit_input("t")
    assert "Not enough room!" in _log(town)
    assert m.torches == 95 and m.gold == 1000
    assert town.text_log.prompt_tag == "shop:full"
    m.torches = 94
    town.text_log.submit_input("t")
    assert m.torches == 99 and m.gold == 970


# --- Horse -------------------------------------------------------------------------


def test_horses_cost_200_per_member(assets):
    """UltimaMisc.c:2112: ``opnum = Party[2] * 200;`` -- a horse for each
    member, 200 gold apiece (four members: 800)."""
    party = _party(1000, 0, 0, 0)
    m = party.members[0]
    vendor = assets.get_vendor("DEVIL", 11, 13)
    town = _shop(vendor, party)
    town.add_creature = lambda *a, **k: None
    town.board = lambda *a, **k: None
    town.text_log.submit_input("y")
    assert "800" in _log(town)
    town.text_log.submit_input("y")
    assert m.gold == 200


def test_horses_refused_short_of_party_price(assets):
    """UltimaMisc.c:2139-2146: ``if (gold < opnum)`` -> "I'm sorry but you
    haven't the gold!" -- 799 gold can't buy four horses."""
    party = _party(799, 0, 0, 0)
    m = party.members[0]
    town = _shop(assets.get_vendor("DEVIL", 11, 13), party)
    town.text_log.submit_input("y")
    town.text_log.submit_input("y")
    assert m.gold == 799
