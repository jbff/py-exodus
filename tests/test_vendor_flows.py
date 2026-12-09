"""The shops (screens/vendor_dialog.py): the C64 flows and words
(SHP0-SHP7), charged to the member's own purse, never a party pool.
"""
import pytest

from py_exodus.assets import AssetManager
from py_exodus.constants import Profession, Race, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.defs import VendorDef, VendorItemDef
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens.town import TownScreen
from py_exodus.screens.vendor_dialog import create_vendor_dialog


@pytest.fixture(scope="module")
def pygame_setup():
    import pygame

    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield
    pygame.quit()


@pytest.fixture
def asset_mgr():
    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_tiles()
    am.load_xml_definitions()
    return am


def logtext(town: TownScreen) -> str:
    """What the player sees: wrapped log lines plus the open prompt row,
    re-joined into one normalized string. (A shop's question is asked once,
    as the prompt, so it reaches the history only when answered.)"""
    lines = list(town.text_log.history)
    if town.text_log.is_waiting_for_input:
        lines.append(town.text_log.current_prompt)
    return " ".join(" ".join(lines).split())


def make_party(gold_by_member=(1000,)):
    members = [
        PartyMember(Character(f"Hero{i}", "M", Race.HUMAN, Profession.FIGHTER, hp=100))
        for i in range(len(gold_by_member))
    ]
    party = Party(members, x=10, y=10, transport=Transport.FOOT)
    for member, gold in zip(party.members, gold_by_member):
        member.gold = gold
    return party


def make_food_vendor(price=20, quant=25):
    """FOOD vendor item from vendor.xml has no `choice` attribute:
    <item type="FOOD" price="20" quant="25" />"""
    return VendorDef(
        id="DAWN",
        name="The Sage Deli",
        owner="Shaman",
        vendor_type="FOOD",
        items=[VendorItemDef(choice="", item_type="FOOD", price=price, quantity=quant)],
    )


def make_tavern_vendor(ale_price=2):
    return VendorDef(
        id="FAWN",
        name="Sam's Canteen",
        owner="Sam",
        vendor_type="TAVERNINFO",
        generic_field1="Lamb Chops",
        items=[
            VendorItemDef(item_type="FOOD", name="Lamb Chops", price=1),
            VendorItemDef(item_type="FOOD", name="ale", price=ale_price),
            VendorItemDef(
                item_type="TAVERNINFO",
                price=20,
                description="%s says: Dawn is a city of myths and magic",
            ),
        ],
    )


def make_oracle_vendor():
    return VendorDef(
        id="BRITISH",
        name="",
        owner="Radrion",
        vendor_type="ORACLEINFO",
        items=[
            VendorItemDef(
                item_type="ORACLEINFO",
                price=100,
                description="%s says: You'll learn of marks and cards.",
            ),
            VendorItemDef(
                item_type="ORACLEINFO",
                price=200,
                description="%s says: Of marks there are but four.",
            ),
        ],
    )


def make_horse_vendor(price=100):
    """vendor.xml: <item type="HORSE" name="horse" choice="y" price="100" />"""
    return VendorDef(
        id="DAWN",
        name="the Stables",
        owner="Fitz",
        vendor_type="HORSE",
        items=[VendorItemDef(choice="y", item_type="HORSE", name="horse", price=price)],
    )



# ==========================================================================

from py_exodus.constants import ArmorType, Status, WeaponType


def make_weapon_vendor():
    """Windsor Weaponry (Dawn) sells 14 weapons (choices b..o) per vendor.xml."""
    from py_exodus.assets import AssetManager

    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_xml_definitions()
    return am.vendors.get("windsor weaponry")


def make_armor_vendor():
    from py_exodus.assets import AssetManager

    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_xml_definitions()
    return am.vendors.get("dawn armour")


def make_guild_vendor():
    """vendor.xml GUILDITEM items: torches (5 for 30gp), gems, keys, powder."""
    return VendorDef(
        id="BRITISH",
        name="The Guild",
        owner="Freddy",
        vendor_type="GUILDITEM",
        items=[
            VendorItemDef(
                choice="a", item_type="GUILDITEM", name="Torches", price=30,
                quantity=5, guild_item_type="torch",
                description="I can give ya 5 long lasting Torches for a mere 30gp.",
            ),
            VendorItemDef(
                choice="b", item_type="GUILDITEM", name="Magic Gems", price=75,
                quantity=1, guild_item_type="gem",
                description="I've got magical mapping Gems, for only 75gp.",
            ),
            VendorItemDef(
                choice="c", item_type="GUILDITEM", name="Magic Keys", price=50,
                quantity=1, guild_item_type="key",
                description="Magical Keys, 1 use each, a fair price at 50gp.",
            ),
            VendorItemDef(
                choice="d", item_type="GUILDITEM", name="Powder", price=90,
                quantity=1, guild_item_type="powder",
                description="Negate time for opponents using a powder, for 90gp each.",
            ),
        ],
    )


def make_healer_vendor():
    """vendor.xml HEALER catalog: CURE 100, FULLHEAL 200, RESURRECT 500, RECALL 900."""
    return VendorDef(
        id="BRITISH",
        name="The Royal Healer",
        owner="Pendragon",
        vendor_type="HEALER",
        items=[
            VendorItemDef(choice="a", item_type="HEALER", name="Curing",
                          description="A curing", price=100, heal_type="CURE"),
            VendorItemDef(choice="b", item_type="HEALER", name="Healing",
                          description="A healing", price=200, heal_type="FULLHEAL"),
            VendorItemDef(choice="c", item_type="HEALER", name="Resurrection",
                          description="Resurrection from death", price=500, heal_type="RESURRECT"),
            VendorItemDef(choice="d", item_type="HEALER", name="Recalling",
                          description="Recall from ashes", price=900, heal_type="RECALL"),
        ],
    )



def test_pm_heal_unit_semantics():
    """pm.heal with LairWare's Clerical effects
    (UltimaMisc.c:1747-1784): need-checks return False; FULLHEAL heals the
    dead too; RESURRECT and RECALL change only the status; no wisdom
    adjustment."""
    m = PartyMember(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100))
    max_hp = m.max_hp

    assert m.heal("NONE") is True
    # CURE only when POISONED
    m.status = Status.POISONED
    assert m.heal("CURE") is True and m.status == Status.GOOD
    assert m.heal("CURE") is False
    # FULLHEAL rejected when DEAD or already full
    assert m.heal("FULLHEAL") is False
    m.hp = 40
    assert m.heal("FULLHEAL") is True and m.hp == max_hp
    m.status = Status.DEAD
    m.hp = 0
    assert m.heal("FULLHEAL") is True and m.hp == max_hp and m.status == Status.DEAD
    m.hp = 0
    # RESURRECT only when DEAD; HP left as it is, GOOD
    assert m.heal("RESURRECT") is True and m.hp == 0 and m.status == Status.GOOD
    assert m.heal("RESURRECT") is False  # no longer DEAD
    # RECALL only when ASH; HP left as it is, GOOD
    m.status = Status.ASH
    m.hp = 0
    assert m.heal("RECALL") is True and m.hp == 0 and m.status == Status.GOOD
    m.status = Status.GOOD
    assert m.heal("RECALL") is False
    # HEAL rejected when DEAD/full; mangles with 75 + rand%25
    m.hp = 10
    healed = m.heal("HEAL")
    assert healed and 85 <= m.hp <= 85 + 24 or m.hp == m.max_hp
    # unknown type -> False
    assert m.heal("WHIMSY") is False




def test_ported_vendor_escape_clears_prompt_and_restores_music(pygame_setup):
    """Pressing ESC at an active ported vendor prompt clears text_log prompt
    and invokes on_end to restore town music."""
    import pygame

    played_music: list[str] = []

    class _StubAudio:
        def play_music(self, name: str, **kwargs) -> None:
            played_music.append(name)

        def play_sfx(self, name: str, **kwargs) -> None:
            pass

    party = make_party((500,))
    town = TownScreen(party=party, map_id=3, audio=_StubAudio())
    town._start_vendor_shopping(make_weapon_vendor(), buyer=party.members[0])
    assert played_music == ["shopping"]
    assert town.text_log.is_waiting_for_input

    town.text_log.handle_char("b")
    assert town.text_log.is_waiting_for_input

    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="\x1b"))
    assert not town.text_log.is_waiting_for_input
    assert town.text_log._callback is None
    assert town.text_log._on_cancel is None
    assert played_music == ["shopping", "towns"]




def test_text_log_clear_does_not_fire_on_cancel_and_enter_clears_on_cancel():
    """TextLog.clear() drops on_cancel without calling it, and handle_enter()
    clears the previous prompt's on_cancel before firing chained prompts."""
    from py_exodus.ui.text_log import TextLog

    log = TextLog(max_lines=5)
    cancelled: list[str] = []
    submitted: list[str] = []

    log.prompt(
        "First?",
        callback=submitted.append,
        on_cancel=lambda: cancelled.append("clear"),
    )
    log.clear()
    assert not log.is_waiting_for_input
    assert cancelled == []

    def _on_first(val: str) -> None:
        submitted.append(val)
        log.prompt("Second?", callback=submitted.append)

    log.prompt(
        "First?",
        callback=_on_first,
        on_cancel=lambda: cancelled.append("stale"),
    )
    log.submit_input("ok")
    assert submitted == ["ok"]
    assert log.is_waiting_for_input

    log.handle_escape()
    assert not log.is_waiting_for_input
    assert cancelled == []



# --- The C64 shops (SHP0-SHP7; user 2026-12-09: no line that is not the C64's)


def _drive(vendor, inputs, gold=1000, setup=None, members=1):
    party = make_party((gold,) + (0,) * (members - 1))
    member = party.members[0]
    if setup:
        setup(member)
    town = TownScreen(party=party, map_id=1)
    town._start_vendor_shopping(vendor, buyer=member)
    for value in inputs:
        assert town.text_log.is_waiting_for_input, (value, logtext(town))
        town.text_log.submit_input(value)
    return town, member


#: Lines of the old (gdx) shops that must never come back.
_GDX_LINES = (
    "May I interest", "Like to see my goods", "Are you in need of help",
    "Can I interest thee", "Take it?", "Will ya buy", "Deal?", "Excellent!",
    "I will give you", "swine", "Food er Ale", "plates", "Here ye arr",
    "blood", "Please be more careful", "not in need of such service",
    "Welcome to The", "Owner:", "BOUGHT", "(y or n)", "(letter)", "(b or s)",
    "kindly",
)


def _no_gdx(town):
    text = logtext(town)
    for line in _GDX_LINES:
        assert line not in text, line


def test_grocer_rations_and_anything_else():
    town, member = _drive(make_food_vendor(price=1, quant=1), [], gold=100)
    food = member.food
    assert "YE LOCAL GROCER RATIONS: 1g EACH, How many?-" in logtext(town)
    assert town.text_log.prompt_tag == "shop:rations"
    town.text_log.submit_input("50")
    assert member.food == food + 50 and member.gold == 50
    assert logtext(town).endswith("anything else?")
    assert town.text_log.prompt_tag == "shop:more"
    town.text_log.submit_input("y")
    assert logtext(town).endswith("RATIONS: 1g EACH, How many?-")
    assert logtext(town).count("YE LOCAL GROCER") == 1
    town.text_log.submit_input("10")
    town.text_log.submit_input("n")
    assert member.food == food + 60
    assert logtext(town).endswith("thanks, come again!")
    assert not town.text_log.is_waiting_for_input
    _no_gdx(town)


def test_grocer_cannot_pay_throws_you_out():
    town, member = _drive(make_food_vendor(price=1, quant=1), ["50"], gold=20)
    assert member.gold == 20
    assert logtext(town).endswith("OUT! YOU SCUM!")
    assert not town.text_log.is_waiting_for_input


def test_grocer_full_larder_asks_again():
    town, _member = _drive(make_food_vendor(price=1, quant=1), ["9999"], gold=100000)
    assert "Not enough room!" in logtext(town)
    assert town.text_log.prompt_tag == "shop:full"  # autoplay walks away


def test_pub_drink_line_and_another():
    town, member = _drive(make_tavern_vendor(ale_price=7), [], gold=100)
    assert "WELCOME TO THE PUB! Here friend, have a drink! IT COST 7g YOU PAY?-" in logtext(town)
    assert town.text_log.prompt_tag == "shop:pay"
    town.text_log.submit_input("25")
    assert member.gold == 75
    assert "%s says: Dawn is a city of myths and magic" in logtext(town)
    assert logtext(town).endswith("another?")
    town.text_log.submit_input("y")
    assert logtext(town).endswith("YOU PAY?-")
    town.text_log.submit_input("7")
    assert "Thank you," in logtext(town)
    town.text_log.submit_input("n")
    assert logtext(town).endswith("'been a pleasure!!")
    _no_gdx(town)


@pytest.mark.parametrize("paid, gold, line", [
    ("5", 100, "LEAVE MY SHOP! YOU SCUM!!"),
    ("", 100, "LEAVE MY SHOP! YOU SCUM!!"),
    ("50", 20, "WHAT? CAN'T PAY! LEAVE MY SHOP! YOU SCUM!!"),
])
def test_pub_throws_you_out(paid, gold, line):
    town, member = _drive(make_tavern_vendor(ale_price=7), [paid], gold=gold)
    assert member.gold == gold
    assert logtext(town).endswith(line)
    assert not town.text_log.is_waiting_for_input


def test_oracle_offer_and_more():
    town, member = _drive(make_oracle_vendor(), [], gold=1000)
    assert "RADRION PROPHET OF LIFE How many 100g do you offer?" in logtext(town)
    town.text_log.submit_input("x")  # no answer: the question stands
    assert town.text_log.prompt_tag == "shop:offer"
    town.text_log.submit_input("2")
    assert member.gold == 800
    assert "Of marks there are but four." in logtext(town)
    assert town.text_log.prompt_tag == "shop:more"
    town.text_log.submit_input("y")
    town.text_log.submit_input("0")
    assert "If thou can solve my rhyme" in logtext(town)
    town.text_log.submit_input("n")
    assert logtext(town).endswith("goodbye")


def test_oracle_be_off():
    town, member = _drive(make_oracle_vendor(), ["5"], gold=100)
    assert member.gold == 100
    assert logtext(town).endswith("BE OFF!")


def test_horses_one_question():
    town, member = _drive(make_horse_vendor(price=200), [], gold=1000, members=4)
    assert "EQUINE EMPORIUM: 4-Horses cost, 800gp. will you buy?" in logtext(town)
    town.text_log.submit_input("n")
    assert logtext(town).endswith("Ah, too bad.")
    town, member = _drive(make_horse_vendor(price=200), ["y"], gold=500, members=4)
    assert member.gold == 500
    assert logtext(town).endswith("I'm sorry but you haven't the gold!")
    town, member = _drive(make_horse_vendor(price=200), ["y"], gold=1000, members=4)
    assert member.gold == 200
    assert "May you ride fast and true!" in logtext(town)
    _no_gdx(town)


def test_weapons_list_buy_one_a_letter():
    town, member = _drive(make_weapon_vendor(), [], gold=1000)
    assert "Welcome to the WEAPONS SHOP! list (Y/N)?-" in logtext(town)
    assert town.text_log.prompt_tag == "shop:list"
    town.text_log.submit_input("y")
    assert "AVAILABLE: B:DAGGERS-5g" in logtext(town)
    assert "O:+4 SWDS-4550g" in logtext(town)
    assert logtext(town).endswith("Buy or Sell?-")
    town.text_log.submit_input("b")
    assert town.text_log.prompt_tag == "shop:item"
    town.text_log.submit_input("b")
    assert member.weapons[WeaponType.DAGGER] == 1 and member.gold == 995
    assert "Here you are may it serve well!" in logtext(town)
    # One piece a letter, then the question again.
    assert town.text_log.prompt_tag == "shop:again"
    town.text_log.submit_input("c")
    assert member.weapons[WeaponType.MACE] == 1 and member.gold == 965
    town.text_log.submit_input("z")
    assert logtext(town).endswith("very well, then.")
    assert not town.text_log.is_waiting_for_input
    _no_gdx(town)


def test_weapons_cannot_pay_ends_the_visit():
    town, member = _drive(make_weapon_vendor(), ["n", "b", "f"], gold=40)
    assert member.gold == 40
    assert logtext(town).endswith("I'm sorry but you haven't the gold!")
    assert not town.text_log.is_waiting_for_input


def test_weapons_stack_of_99_is_full():
    town, member = _drive(
        make_weapon_vendor(), ["n", "b", "b"], gold=1000,
        setup=lambda m: m.weapons.__setitem__(WeaponType.DAGGER, 99),
    )
    assert member.gold == 1000
    assert "Not enough room!" in logtext(town)
    assert town.text_log.prompt_tag == "shop:full"


def test_weapons_sell_one_a_letter_at_full_price():
    town, member = _drive(
        make_weapon_vendor(), ["n", "s"], gold=0,
        setup=lambda m: m.weapons.__setitem__(WeaponType.MACE, 2),
    )
    assert town.text_log.prompt_tag == "shop:sell_item"
    assert logtext(town).endswith("for sale?-")
    town.text_log.submit_input("c")
    assert member.weapons[WeaponType.MACE] == 1 and member.gold == 30
    assert "Thank you!" in logtext(town)
    assert town.text_log.prompt_tag == "shop:sell_again"
    town.text_log.submit_input("c")
    assert member.weapons.get(WeaponType.MACE, 0) == 0 and member.gold == 60
    town.text_log.submit_input("c")
    assert logtext(town).endswith("You don't own one of those!")
    assert not town.text_log.is_waiting_for_input
    _no_gdx(town)


def test_sell_the_readied_weapon_leaves_hands():
    def setup(m):
        m.weapon = WeaponType.SWORD
    _town, member = _drive(make_weapon_vendor(), ["n", "s", "g"], gold=0, setup=setup)
    assert member.weapon == WeaponType.NONE and member.gold == 200


def test_sell_past_9999_gold_is_cancelled():
    town, member = _drive(
        make_weapon_vendor(), ["n", "s", "o"], gold=9000,
        setup=lambda m: m.weapons.__setitem__(WeaponType.SWORD_P4, 1),
    )
    assert member.gold == 9000 and member.weapons[WeaponType.SWORD_P4] == 1
    assert logtext(town).endswith("More gold than thou can carry! Sale cancelled.")


def test_sell_what_the_shop_does_not_sell_ends_the_visit():
    town, _member = _drive(make_armor_vendor(), ["n", "s", "z"], gold=0)
    assert logtext(town).endswith("oh well, maybe next time.")


def test_armour_buy():
    town, member = _drive(make_armor_vendor(), ["y"], gold=100)
    assert "Welcome to the ARMOUR SHOP!" in logtext(town)
    assert "B:CLOTH-75gp" in logtext(town)
    town.text_log.submit_input("b")
    town.text_log.submit_input("b")
    assert member.armors[ArmorType.CLOTH] == 1 and member.gold == 25
    assert "Here you are may it serve you well!" in logtext(town)
    town.text_log.submit_input("c")
    assert logtext(town).endswith("I'm very sorry but you haven't the gold!")
    _no_gdx(town)


def test_guild_one_screen_c64_keys():
    town, member = _drive(make_guild_vendor(), [], gold=1000)
    text = logtext(town)
    assert "THE GUILD WE HAVE: Torches-5/30g Gems-75g Keys-50g Powders-90g YOUR NEED:" in text
    assert town.text_log.prompt_tag == "shop:item"
    town.text_log.submit_input("t")
    assert member.torches == 5 and member.gold == 970
    assert logtext(town).endswith("Anything else?")
    town.text_log.submit_input("y")
    town.text_log.submit_input("k")
    town.text_log.submit_input("y")
    town.text_log.submit_input("g")
    town.text_log.submit_input("y")
    town.text_log.submit_input("p")
    assert (member.keys, member.gems, member.powder) == (1, 1, 1)
    assert member.gold == 1000 - 30 - 50 - 75 - 90
    town.text_log.submit_input("n")
    assert logtext(town).endswith("Thank you, come again!")
    _no_gdx(town)


def test_guild_other_key_and_no_funds():
    town, member = _drive(make_guild_vendor(), ["x"], gold=1000)
    assert logtext(town).endswith("Thank you, come again!")
    town, member = _drive(make_guild_vendor(), ["p"], gold=50)
    assert member.gold == 50 and member.powder == 0
    assert logtext(town).endswith("I'm sorry, but you have not the funds!")


def test_healer_sacrament_whom_then_pay():
    party = make_party((1000, 0))
    payer, patient = party.members
    patient.status = Status.POISONED
    town = TownScreen(party=party, map_id=1)
    town._start_vendor_shopping(make_healer_vendor(), buyer=payer)
    text = logtext(town)
    assert ("CLERICAL HEALING SACRAMENTS: 1-Curing, 2-Healing, 3-Resurrection,"
            " 4-Recallings. Your needs:") in text
    assert town.text_log.prompt_tag == "shop:item"
    town.text_log.submit_input("9")  # no answer
    assert town.text_log.prompt_tag == "shop:item"
    town.text_log.submit_input("1")
    assert logtext(town).endswith("Cure whom?-")
    assert town.text_log.prompt_tag == "shop:who"
    town.text_log.submit_input("2")
    assert logtext(town).endswith("A curing will cost 100 g.p. Wilt thou pay?")
    assert town.text_log.prompt_tag == "shop:confirm"
    town.text_log.submit_input("y")
    assert payer.gold == 900
    assert patient.status == Status.GOOD
    assert logtext(town).endswith("Fare thee well, my children.")
    assert not town.text_log.is_waiting_for_input
    _no_gdx(town)


def test_healer_charges_only_when_it_works():
    """Ruling 14 (S-18): no gold for a needless or invalid treatment, and no
    line of the port's own about it."""
    town, member = _drive(make_healer_vendor(), ["1", "1", "y"], gold=1000)
    assert member.gold == 1000
    assert logtext(town).endswith("Fare thee well, my children.")
    town, member = _drive(make_healer_vendor(), ["3", "4", "y"], gold=1000)  # no member 4
    assert member.gold == 1000
    _no_gdx(town)


@pytest.mark.parametrize("inputs, gold, line", [
    (["0"], 1000, "Fare thee well, my children."),
    (["3", "1", "n"], 1000, "Without proper offerings I can not help!"),
    (["4", "1", "y"], 100, "I'm sorry but thou hast not gold enough."),
])
def test_healer_ends(inputs, gold, line):
    town, member = _drive(make_healer_vendor(), inputs, gold=gold)
    assert member.gold == gold
    assert logtext(town).endswith(line)
    assert not town.text_log.is_waiting_for_input


def test_healer_resurrect_and_recall():
    party = make_party((2000, 0, 0))
    payer, dead, ash = party.members
    dead.status, dead.hp = Status.DEAD, 0
    ash.status, ash.hp = Status.ASH, 0
    town = TownScreen(party=party, map_id=1)
    town._start_vendor_shopping(make_healer_vendor(), buyer=payer)
    for key in ("3", "2", "y"):
        town.text_log.submit_input(key)
    assert dead.status == Status.GOOD and dead.hp == 0
    town._start_vendor_shopping(make_healer_vendor(), buyer=payer)
    for key in ("4", "3", "y"):
        town.text_log.submit_input(key)
    assert ash.status == Status.GOOD
    assert payer.gold == 2000 - 500 - 900


def test_unknown_vendor_type_says_nothing(pygame_setup):
    party = make_party((500,))
    town = TownScreen(party=party, map_id=1)
    before = list(town.text_log.history)
    town._start_vendor_shopping(VendorDef(id="x", vendor_type="GUILD"), buyer=party.members[0])
    assert list(town.text_log.history) == before
    assert not town.text_log.is_waiting_for_input


def test_dispatch_keyed_on_vendor_type():
    """Each shop type has its dialog; an unknown type has none."""
    for make in (make_food_vendor, make_tavern_vendor, make_oracle_vendor, make_horse_vendor,
                 make_weapon_vendor, make_armor_vendor, make_guild_vendor, make_healer_vendor):
        assert create_vendor_dialog(make(), None, None) is not None
    assert create_vendor_dialog(VendorDef(id="x", vendor_type="GUILD"), None, None) is None
