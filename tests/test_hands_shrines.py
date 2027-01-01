"""The visit to Ambrosia (py_exodus/hands/ambrosia_jobs.py), in the real
game: the party is put on the map, with a frigate where one is needed."""
import json
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.autoplay.batch import build_party
from py_exodus.constants import Profession, Race, Spell, Status, Transport
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.entities.stat_targets import stats_short
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import BESIDE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order, Walk
from py_exodus.hands.sea_jobs import to_the_whirlpool
from py_exodus.player.trips import Trips
from py_exodus.quest.book import Book
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot
from py_exodus.screens.overworld import AMBROSIA_LANDING
from py_exodus.special_commands import CARD_SQUARES
from py_exodus.world.shrine import POINT, shrine_stat
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import run

AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
SHRINES = dict(zip(CARD_SLOTS, CARD_SQUARES))
STATS = {card: shrine_stat(x) for card, (x, _) in SHRINES.items()}
WEST_LAKE, NORTH_BAY = (18, 56), (35, 10)  # where a pirate leaves its frigate
WEST_SHORE, NORTH_SHORE = (18, 55), (36, 10)  # beside them
SEARCH = ["o", *"search", "return"]
#: The shrines as the walkthrough's Book knows them, by Card.
KNOWN = {card: list(at) for card, at in SHRINES.items()}


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full(assets):
    return Chart.full(assets)


@pytest.fixture
def play(assets):
    """The standard party at the landing, no gold, 8 keys, and no monster."""
    play = PlaySession(assets).start(party=build_party())
    screen = play.screen
    screen.map_id = AMBROSIA
    screen._load_world_map()
    screen.creatures.clear()
    screen.random_encounters_enabled = False
    for m in play.party.members:
        m.gold, m.food = 0, 500
    play.party.members[0].character.keys = 8
    return put(play, AMBROSIA_LANDING)


def put(play, at):
    play.party.x, play.party.y = at
    return play


def purses(play, *gold):
    for m, n in zip(play.party.members, gold):
        m.gold = n


def visit(play, chart, need="stats", ship=None, before=lambda n: None, shrines=KNOWN, order=None):
    """The job to its end, and its keys. ``shrines``: those the Book knows."""
    book = Book()
    if ship:
        play.party.dynamic_objects.append({"tile": "frigate", "x": ship[0], "y": ship[1]})
        book.note_ships(AMBROSIA, (), {ship})
    hands = Hands(chart, book)
    hands.give(order or Order("ambrosia", need, None, shrines=shrines))
    return run(play, hands, before)


def beside(chart, card):
    x, y = SHRINES[card]
    return next((x + dx, y + dy) for dx, dy in BESIDE if chart.open_to(AMBROSIA, x + dx, y + dy, Transport.FOOT))


def holders(play, card):
    return [i for i, m in enumerate(play.party.members, 1) if m.cards[CARD_SLOTS.index(card)]]


def searches(*who):
    return [key for i in who for key in (*SEARCH, str(i))]


def stat(play, name):
    return [getattr(m, name) for m in play.party.members]


def bought_out(play, *but):
    """Nobody is short of any stat, ``but`` those."""
    for m, short in zip(play.party.members, stats_short(play.party.members)):
        for name, n in short.items():
            if name not in but:
                setattr(m, name, getattr(m, name) + n)


def visited(play, before=None):
    """What notes each shrine the party stands on, in order."""
    stood = []

    def note(n):
        at = play.party.x, play.party.y
        card = next((c for c, square in SHRINES.items() if square == at), None)
        if card and stood[-1:] != [card]:
            stood.append(card)

    return stood, note


# --- the Cards ------------------------------------------------------------------


@pytest.mark.parametrize("card", CARD_SLOTS)
def test_every_living_member_searches(play, full, card):
    """From the square beside each shrine; the others' Cards are held."""
    for m in play.party.members[1:2]:
        m.character.cards = [int(c != card) for c in CARD_SLOTS]
    put(play, beside(full, card))
    end, keys = visit(play, full, f"card:{card}")
    assert end == Done() and keys[1:] == searches(1, 2, 3, 4) and holders(play, card) == [1, 2, 3, 4]


def test_who_has_it_does_not_search_nor_do_the_dead(play, full):
    first, second = (m.character for m in play.party.members[:2])
    first.cards = [1, 1, 1, 0]
    second.status, second.hp = Status.DEAD, 0
    third = play.party.members[2].character
    put(play, SHRINES["love"])
    third.cards = [0, 0, 0, 1]
    assert visit(play, full, "card:love") == (Done(), searches(1, 4))


def test_a_card_held_by_the_dead_does_not_count(play, full):
    """A living member searches again."""
    for m in play.party.members[:2]:
        m.character.cards = [1, 1, 1, 0]
    dead = play.party.members[3].character
    dead.cards, dead.status, dead.hp = [1, 1, 1, 1], Status.DEAD, 0
    put(play, beside(full, "love"))
    end, _ = visit(play, full, "card:love")
    assert end == Done() and holders(play, "love") == [1, 2, 3, 4]


def test_for_cards_the_nearest_first_and_no_gold_is_given(play, full):
    """The shrine with no way, for want of a ship, is passed over."""
    purses(play, 500, 500, 500, 500)
    stood, note = visited(play)
    end, _ = visit(play, full, "card:moons", before=note)
    assert end == Done() and stood == ["love", "death"]
    assert holders(play, "sol") == holders(play, "moons") == [] and play.party.gold == 2000


def test_a_card_the_party_holds_is_not_gone_for(play, full):
    play.party.members[0].character.cards = [1, 1, 1, 1]
    assert visit(play, full, "card:love") == (Done(), [])


# --- the stats ------------------------------------------------------------------


@pytest.mark.parametrize("card, start, ship", [
    ("love", AMBROSIA_LANDING, None),
    ("death", AMBROSIA_LANDING, None),
    ("sol", WEST_SHORE, WEST_LAKE),
    ("moons", NORTH_SHORE, NORTH_BAY),
])  # fmt: skip
def test_gold_becomes_points_at_each_shrine(play, full, card, start, ship):
    """Forty points, to whoever is furthest short first: from the landing,
    or from the shore a ship lies by."""
    name = STATS[card]
    put(play, start)
    bought_out(play, name)
    purses(play, 1000, 1000, 1000, 1040)
    before, short = stat(play, name), [s.get(name, 0) for s in stats_short(play.party.members)]
    end, _ = visit(play, full, ship=ship)
    given = [now - was for now, was in zip(stat(play, name), before)]
    first = short.index(max(short))
    assert end == Done() and sum(given) == 40 and given[first] == min(40, short[first])
    assert play.party.gold == 40 and holders(play, card) == [1, 2, 3, 4]


def test_no_offering_above_what_is_short(play, full):
    """The game keeps the rest. Three points short, and one, with gold for
    plenty, and one who is short of nothing."""
    bought_out(play)
    for m, less in zip(play.party.members, (3, 1, 0, 12)):
        m.strength -= less
    purses(play, 5000, 0, 0, 0)
    put(play, SHRINES["love"])
    end, keys = visit(play, full)
    assert end == Done() and stat(play, "strength") == [55, 66, 55, 25] and play.party.gold == 5000 - 16 * POINT
    assert keys == [*searches(1, 2, 3, 4), "j", "4", "e", "4", "9", "3", "escape", "j", "1", "e", "1", "3", "escape",
                    "j", "2", "e", "2", "1", "escape"]  # fmt: skip


def test_under_a_hundred_gold_is_no_point(play, full):
    """250 gold in four purses is two points; what is left buys nothing."""
    bought_out(play, "strength")
    purses(play, 70, 60, 60, 60)
    put(play, SHRINES["love"])
    end, keys = visit(play, full)
    assert end == Done() and keys[-6:] == ["j", "2", "e", "2", "2", "escape"]
    assert play.party.gold == 50 and stat(play, "strength")[1] == 27


def test_the_dead_buy_nothing_but_their_gold_is_joined(play, full):
    bought_out(play, "strength")
    dead = play.party.members[1]
    dead.status, dead.hp = Status.DEAD, 0
    purses(play, 0, 300, 0, 0)
    put(play, SHRINES["love"])
    assert visit(play, full)[0] == Done()
    assert stat(play, "strength") == [18, 25, 15, 15] and play.party.gold == 0


def test_magic_first(play, full):
    """Wisdom, though Strength is nearer; then no gold is left, and it is done."""
    purses(play, 1000, 1000, 1000, 1000)
    stood, note = visited(play)
    end, _ = visit(play, full, before=note)
    assert end == Done() and stood == ["death"] and stat(play, "wisdom") == [5, 5, 65, 5]


def test_a_shrine_with_no_way_is_passed_over(play, full):
    """On foot, with no ship: Wisdom, then not Intelligence nor Dexterity,
    but Strength, until nobody is short of either."""
    purses(play, 9999, 9999, 9999, 0)
    stood, note = visited(play)
    end, _ = visit(play, full, before=note)
    assert end == Done() and stood == ["death", "love"]
    assert {name for s in stats_short(play.party.members) for name in s} == {"intelligence", "dexterity"}


def test_with_no_way_to_any_it_says_so(play, full):
    """Once it has gone along the waters for a pirate, and there was none."""
    bought_out(play, "intelligence", "dexterity")
    purses(play, 1000)
    order = Order("ambrosia", "stats", None, shrines=KNOWN)
    end, keys = visit(play, full, order=order)
    assert end == Failed("no way") and keys and set(order.memory["passed"]) == {"moons", "sol"}


def test_with_no_gold_it_says_so(play, full):
    purses(play, 40, 40)
    assert visit(play, full) == (Failed("no gold"), [])


def test_nobody_is_short(play, full):
    bought_out(play)
    purses(play, 1000)
    assert visit(play, full) == (Done(), [])


def test_a_fight_in_the_middle(play, full):
    """It goes on from where it was, and no gold is lost."""
    bought_out(play, "strength")
    purses(play, 5000)
    x, y = SHRINES["love"]
    put(play, (x, y))
    before, fights = sum(stat(play, "strength")), []

    def ambush(n):
        if look(play.sm).place == "fight":
            fights.append(n)
        elif not fights and holders(play, "love") == [1, 2]:
            for m in play.party.members:
                m.hp = m.character.max_hp = 5000
            play.screen._trigger_combat("orc", {"tile_name": "orc", "x": x, "y": y + 1})

    end, _ = visit(play, full, before=ambush)
    points = sum(stat(play, "strength")) - before
    assert fights and end == Done() and holders(play, "love") == [1, 2, 3, 4]
    assert points == 50


# --- shrines not known which ------------------------------------------------------


def found(order):
    return order.memory.get("found", [])


def test_a_shrine_not_known_is_searched_and_entered_with_nothing(play, full):
    """One searches, one enters and offers nothing; then the rest search."""
    put(play, SHRINES["love"])
    order = Order("ambrosia", "card:love", None)
    hands = Hands(full, Book())
    hands.give(order)
    _, keys = run(play, hands, upto=13)
    assert keys[:12] == [*searches(1), "e", "1", "0"] and keys[12] == "o"
    assert found(order) == [["shrine:love", AMBROSIA, *SHRINES["love"], 0]]


def test_the_first_trip_gives_one_points_gold_at_each_shrine(play, full):
    """What it does is learnt by the giving, by who has the most gold, and
    no more is given (the user, 2027-01-01)."""
    purses(play, 1000, 3000)
    before = sum(stat(play, "strength")) + sum(stat(play, "wisdom"))
    put(play, SHRINES["love"])
    stood, note = visited(play)
    order = Order("ambrosia", "shrines", None)
    end, keys = visit(play, full, order=order, before=note)
    assert end == Done() and keys[: len(searches(1)) + 3] == [*searches(1), "e", "2", "1"]
    assert stood == ["love", "death"] and play.party.gold == 3800  # on foot there is no way to the others
    assert sum(stat(play, "strength")) + sum(stat(play, "wisdom")) == before + 2


@pytest.mark.parametrize("gold", (0, 99))
def test_with_no_gold_the_first_trip_still_learns_which_is_which(play, full, gold):
    purses(play, *[gold] * 4)
    order = Order("ambrosia", "shrines", None)
    end, keys = visit(play, full, order=order)
    assert end == Done() and play.party.gold == gold * 4 and "0" in keys
    assert [kind for kind, *_ in found(order)] == ["shrine:love", "shrine:death"]


def test_the_card_and_the_welcome_name_the_shrine(play, full):
    """On foot from the landing, with nothing known: the two shrines it can
    walk to are named by what is found there, the nearest first."""
    stood, note = visited(play)
    order = Order("ambrosia", "card:moons", None)
    end, _ = visit(play, full, order=order, before=note)
    assert stood == ["love", "death"] and end == Done()
    assert found(order) == [[f"shrine:{card}", AMBROSIA, *SHRINES[card], 0] for card in stood]
    assert holders(play, "love") == holders(play, "death") == [1, 2, 3, 4]


def test_a_shrine_is_named_only_by_what_was_found_on_it(play, full):
    """The Card of Love found, and the party taken off before its shrine was
    entered: the next one is not named after it. It is searched too, by
    somebody without that Card."""
    put(play, SHRINES["love"])
    order = Order("ambrosia", "card:sol", None)
    hands = Hands(full, Book())
    hands.give(order)
    run(play, hands, upto=len(searches(1)))
    assert holders(play, "love") == [1] and found(order) == []
    put(play, SHRINES["death"])
    _, keys = run(play, hands, upto=len(searches(2)) + 3)
    assert keys == [*searches(2), "e", "1", "0"]
    run(play, hands, upto=1)
    assert found(order) == [["shrine:death", AMBROSIA, *SHRINES["death"], 0]]


def test_a_card_all_hold_names_the_shrine_a_search_finds_nothing_at(play, full):
    """All hold Love, Moons and Death, and know only two of those shrines:
    the third is known by its search giving nothing new."""
    for m in play.party.members:
        m.character.cards = [int(c != "sol") for c in CARD_SLOTS]
    put(play, SHRINES["love"])
    order = Order("ambrosia", "card:sol", None, shrines={c: KNOWN[c] for c in ("moons", "death")})
    hands = Hands(full, Book())
    hands.give(order)
    run(play, hands, upto=len(searches(1)) + 4)
    assert found(order) == [["shrine:love", AMBROSIA, *SHRINES["love"], 0]]


def test_a_card_all_hold_does_not_name_another_shrine(play, full):
    """The same party on the shrine of Sol, not known either."""
    for m in play.party.members:
        m.character.cards = [int(c != "sol") for c in CARD_SLOTS]
    put(play, SHRINES["sol"])
    order = Order("ambrosia", "card:sol", None, shrines={c: KNOWN[c] for c in ("moons", "death")})
    hands = Hands(full, Book())
    hands.give(order)
    run(play, hands, upto=len(searches(1)) + 4)
    assert found(order) == [["shrine:sol", AMBROSIA, *SHRINES["sol"], 0]]


def test_a_known_shrine_is_not_entered_for_nothing(play, full):
    """The walkthrough's: no offering of nothing, no note."""
    for m in play.party.members:
        m.character.cards = [int(c != "love") for c in CARD_SLOTS]
    put(play, SHRINES["love"])
    order = Order("ambrosia", "card:love", None, shrines=KNOWN)
    end, keys = visit(play, full, order=order)
    assert end == Done() and keys == searches(1, 2, 3, 4) and found(order) == []


def test_the_shrines_of_the_cure_are_known_before_all_four_are(play, full):
    """A Ranger comes to it by two stats, so by two shrines."""
    healer(play, Profession.RANGER, Race.HUMAN, intelligence=10, wisdom=20)
    book, sight = Book(), look(play.sm)
    trips = Trips(full, load(), book)
    for card, met in (("love", set()), ("death", set()), ("moons", {"cure_shrine"}), ("sol", {"cure_shrine", "shrines"})):
        book.add(f"shrine:{card}", Spot(AMBROSIA, *SHRINES[card]))
        assert trips.known(sight) & {"cure_shrine", "shrines"} == met


def test_the_visit_looks_round_with_no_shrine_in_the_chart(play, assets):
    blank = Chart.blank(assets)
    blank.enter(AMBROSIA)
    sight = look(play.sm)
    blank.note(sight)
    walk = JOBS["ambrosia"](Order("ambrosia", "shrines", None), sight, blank)
    assert isinstance(walk, Walk) and walk.trip.startswith("look") and all(blank.tile(AMBROSIA, *at) for at in walk.goals)


def test_a_shrine_seen_is_gone_to(play, assets):
    """The nearest seen, not yet entered: Love's, as soon as it is in sight."""
    blank = Chart.blank(assets)
    blank.enter(AMBROSIA)
    put(play, beside(Chart.full(assets), "love"))
    sight = look(play.sm)
    blank.note(sight)
    walk = JOBS["ambrosia"](Order("ambrosia", "shrines", None), sight, blank)
    assert walk.goals == (SHRINES["love"],)


# --- the order ------------------------------------------------------------------


def test_on_sosaria_the_job_is_the_way_there(assets, full):
    """Out of a town first, and then by the whirlpool, which takes a ship."""
    play = PlaySession(assets).start(party=build_party())
    order = Order("ambrosia", "stats", None)
    sight = look(play.sm)
    assert JOBS["ambrosia"](order, sight, full) == to_the_whirlpool(Order("ambrosia", "stats", None), sight, full)
    assert visit(play, full)[0] == Failed("no way")
    indoors = replace(sight, place="town", map_id=MAP_NAME_TO_ID["LCB"])
    assert JOBS["ambrosia"](order, indoors, full) == Walk(indoors.map_id, full.ways_out(indoors.map_id))


def test_the_trip_for_the_cure_is_one_for_stats(play, full):
    """The buying order has Wisdom first: the healer's."""
    purses(play, 4500)
    assert visit(play, full, "cure_learnt")[0] == Done()
    healer = max(play.party.members, key=lambda m: m.wisdom)
    assert play.party.gold == 0 and Spell.ALCORT.castable_with(healer.profession, healer.max_mp)


def healer(play, profession, race, **stats):
    """The Cleric is somebody else, who comes to the cure by other stats."""
    m = play.party.members[2].character
    m.profession, m.race = profession, race
    for name, n in stats.items():
        setattr(m, name, n)


def test_the_gold_goes_first_to_who_comes_to_the_cure(play, full):
    """An Elf Druid, 60 points of Intelligence from it, before the Wizard,
    who is shorter of it; and to the shrine of Intelligence first."""
    healer(play, Profession.DRUID, Race.ELF, intelligence=10, wisdom=10)
    purses(play, 4500)
    put(play, NORTH_SHORE)
    stood, note = visited(play)
    end, _ = visit(play, full, "cure_learnt", ship=NORTH_BAY, before=note)
    assert end == Done() and stood == ["moons"] and stat(play, "intelligence")[2:] == [55, 25]
    purses(play, 4500)
    visit(play, full, "cure_learnt", ship=NORTH_BAY)
    druid = play.party.members[2]
    assert druid.intelligence == 70 and Spell.ALCORT.castable_with(druid.profession, druid.max_mp)
    assert play.party.gold == 0 and stat(play, "intelligence")[3] == 25 + 30  # the rest as on any trip


def test_the_trip_for_stats_goes_to_the_furthest_short_as_before(play, full):
    healer(play, Profession.DRUID, Race.ELF, intelligence=10, wisdom=10)
    purses(play, 4500)
    put(play, NORTH_SHORE)
    visit(play, full, "stats", ship=NORTH_BAY)
    assert stat(play, "intelligence")[2:] == [10, 25 + 45]


def test_the_cure_by_two_stats(play, full):
    """A Human Ranger's: none of the gold is left at the first shrine for
    anybody else while it buys points of the cure at the second."""
    healer(play, Profession.RANGER, Race.HUMAN, intelligence=60, wisdom=60)
    purses(play, 4500)
    put(play, NORTH_SHORE)
    stood, note = visited(play)
    visit(play, full, "cure_learnt", ship=NORTH_BAY, before=note)
    ranger = play.party.members[2]
    assert (ranger.wisdom, ranger.intelligence) == (70, 70) and stood == ["death", "moons"]
    assert play.party.gold == 0 and stat(play, "intelligence")[3] == 25 + 25


def test_a_ranger_raises_both_stats_on_each_trip(play, full):
    """His magic is half the lower one, and the gold of one trip leaves
    them level, so there is magic after the first (the user, 2026-12-26)."""
    healer(play, Profession.RANGER, Race.HUMAN, intelligence=10, wisdom=20)
    purses(play, 4500)
    put(play, NORTH_SHORE)
    stood, note = visited(play)
    visit(play, full, "cure_learnt", ship=NORTH_BAY, before=note)
    ranger = play.party.members[2]
    assert (ranger.wisdom, ranger.intelligence) == (37, 38) and stood == ["death", "moons"]
    assert play.party.gold == 0 and ranger.compute_max_mp() == 18


def test_with_the_second_shrine_out_of_reach_a_ranger_buys_at_the_first(play, full):
    """On foot there is no way to Intelligence: the rest of the gold goes to Wisdom."""
    healer(play, Profession.RANGER, Race.HUMAN, intelligence=10, wisdom=20)
    purses(play, 4500)
    visit(play, full, "cure_learnt")
    ranger = play.party.members[2]
    assert (ranger.wisdom, ranger.intelligence) == (65, 10) and play.party.gold == 0


def test_with_no_way_to_the_cures_shrine_it_buys_as_on_any_trip(play, full):
    """On foot there is none to Intelligence."""
    healer(play, Profession.DRUID, Race.ELF, intelligence=10, wisdom=10)
    purses(play, 1000)
    stood, note = visited(play)
    end, _ = visit(play, full, "cure_learnt", before=note)
    assert end == Done() and stood == ["love"] and play.party.gold == 0


def test_what_it_remembers_can_be_saved(play, full):
    purses(play, 9999)
    order = Order("ambrosia", "shrines", None)
    hands = Hands(full, Book())
    hands.give(order)
    assert run(play, hands, upto=3)[0] is None
    assert Order.from_dict(json.loads(json.dumps(order.to_dict()))) == order


def test_the_picture_shows_the_cards_and_the_points_short(play):
    dead, other = play.party.members[0], play.party.members[1]
    dead.character.cards, other.character.cards = [1, 0, 0, 1], [0, 1, 1, 0]
    dead.status, dead.hp = Status.DEAD, 0
    seen = look(play.sm).members
    assert [m.cards for m in seen] == [{"death", "love"}, {"sol", "moons"}, frozenset(), frozenset()]
    assert [dict(m.short) for m in seen] == stats_short(play.party.members) and not seen[0].short and seen[1].short
