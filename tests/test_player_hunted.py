"""A town that turned on the party, by the player: a fight in one, whoever
began it, sets every guard on the party till it leaves. So it goes out at
once, comes back to a town that is new, and talks on with those it has not
heard yet (the Book's pages ``heard_in`` and ``foes``); and the way out past
the guards (py_exodus/hands/pursuit.py)."""
from collections import Counter
from types import SimpleNamespace

import pytest

from py_exodus.constants import SOSARIA, Status
from py_exodus.entities.character import max_hp_at
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.player.player import Player
from py_exodus.quest.planner import Errand
from py_exodus.quest.view import Spot
from py_exodus.screens.town import TownScreen
from tests.play_driver import PlaySession
from tests.quest_helpers import gate
from tests.test_hands_lord_british import new_game

LEVELS = 5, 5, 4, 5


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def arrive(seen, gold):
    """The party as it came to Grey in the whole games, at the town's gate,
    sent in to talk."""
    party, player = seen.game.party, seen.player
    for m, level in zip(party.members, LEVELS):
        m.character.level, m.character.max_hp = level, max_hp_at(level)
        m.hp, m.food, m.gold, m.keys, m.powder, m.status = max_hp_at(level), 400, gold // 4, 0, 0, Status.GOOD
    party.x, party.y = seen.spot.x, seen.spot.y
    player.planner.errands, player._outs, player._now = [Errand("talk", "learn", seen.spot, 10**5, out=True)], [], None


def visits(assets, name, seed, gold=200, stop=None, most=6):
    """The town visited by a discovery party till it is crossed off, or
    ``stop`` says so. A visit is from its gate till the party stands on
    Sosaria again, with nothing given to it on the way; it comes to each as
    to the first, and all it knows is its own."""
    game, spot = new_game(assets, seed=seed), Spot(SOSARIA, *gate(name))
    player = Player.new(assets, discovery=True)
    player.book.add("town", spot, 0)
    player.book.add("untalked", spot, 0)
    seen = SimpleNamespace(game=game, player=player, spot=spot, talks=Counter(), fights=[], looks=[], visits=0, left=[])
    talk, fight = TownScreen._talk_to_direction, TownScreen._start_exodus_combat

    def talked(screen, direction, speaker=None):
        him = screen._find_npc_at(screen.avatar_x + direction.dx, screen.avatar_y + direction.dy)
        if him is not None and him.vendor is None:
            seen.talks[him.number] += 1
        talk(screen, direction, speaker)

    def fought(screen, npc):
        seen.fights.append((seen.visits, npc.tile_name, npc.number))
        fight(screen, npc)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(TownScreen, "_talk_to_direction", talked)
        mp.setattr(TownScreen, "_start_exodus_combat", fought)
        while spot in player.book.spots("untalked") and seen.visits < most:
            seen.visits += 1
            arrive(seen, gold)
            inside = False
            for _ in range(200_000):
                sight = look(game.sm)
                if sight.over or inside and sight.map_id == SOSARIA or stop and stop(seen):
                    break
                if sight.place == "town":
                    inside = True
                    errand = player.planner.errands[-1:]
                    seen.looks.append((seen.visits, sight.hunted, errand[0].emergency if errand else None))
                player.step(game.sm)
                game.sm.update(1 / 60)
            seen.left.append([m.hp for m in game.party.members])
            if sight.over or stop and stop(seen):
                break
    return seen


@pytest.mark.parametrize("seed, gold", [(0, 100), (1, 250), (2, 100), (3, 250)])
def test_grey_is_talked_through_and_nobody_dies(assets, seed, gold):
    """One there looks like any other and attacks. (Seeds 0-19 were run by
    script; the test keeps four.)"""
    seen = visits(assets, "GREY", seed, gold)
    assert all(hp > 0 for left in seen.left for hp in left), seen.left
    assert seen.spot not in seen.player.book.spots("untalked") and seen.game.screen.map_id == SOSARIA
    assert max(seen.talks.values()) == 1, "talked to twice"


def first_fight(assets, seed=0):
    """Grey, till the party is out of it after the first fight."""
    return visits(assets, "GREY", seed, stop=lambda seen: seen.fights and getattr(seen.game.screen, "map_id", None) == SOSARIA)


def test_once_hunted_it_is_hunted_till_it_is_out(assets):
    """No flicker: from the fight on, whoever is in sight, every look says so;
    and the errand on is the way out, till the town is left."""
    seen = first_fight(assets)
    of_visit = [(up, emergency) for visit, up, emergency in seen.looks if visit == seen.fights[0][0]]
    first = [up for up, _ in of_visit].index(True)
    assert all(up for up, _ in of_visit[first:])
    assert {emergency for _, emergency in of_visit[first + 1:]} == {"hunted"}


def test_who_attacked_is_known_by_the_fight_only(assets):
    """And kept, over a save: hostile from then on, and never talked to."""
    seen = first_fight(assets)
    _, name, who = seen.fights[0]
    town = seen.player.chart.leads_to(seen.spot.x, seen.spot.y)
    assert seen.player.book.foes(town) == {who} and name != "guard"
    assert Player.from_dict(seen.player.to_dict(), assets).book.foes(town) == {who}
    assert not Player.new(assets, discovery=True).book.foes(town)


def test_who_was_heard_is_heard_over_a_save(assets):
    """A game taken up again from its save does not begin the town anew."""
    seen = visits(assets, "GREY", 1, stop=lambda seen: len(seen.talks) == 5)
    town = seen.player.chart.leads_to(seen.spot.x, seen.spot.y)
    again = Player.from_dict(seen.player.to_dict(), assets).book.heard_in(town)
    assert again and again <= set(seen.talks) and len(again) >= 4


def test_a_guard_out_of_sight_is_mostly_where_the_party_takes_him_to_be(assets, monkeypatch):
    """While the guards hunt it, the party keeps in mind those it has seen,
    and works out their steps (someone it can't see may hold one up: he is
    a step behind from then on, which counts as there); never on a square in
    sight without them. Outside the town nobody is kept. (Of seeds 0-23, 23
    say so; on 0 it is 338 looks of 744.)"""
    minded, note, games = Counter(), Hands.note, []

    def noted(hands, sight):
        note(hands, sight)
        if sight.place == "town" and sight.hunted:
            people = {n.number: (n.x, n.y) for n in games[0].screen.game_map.npcs}
            for guard in (f for f in hands._known if f.name == "guard"):
                at = (guard.x, guard.y)
                real = people.get(guard.who, (99, 99))
                minded[at in sight.seen, max(abs(at[0] - real[0]), abs(at[1] - real[1])) <= 1] += 1

    def stop(seen):
        games[:] = [seen.game]
        return seen.fights and getattr(seen.game.screen, "map_id", None) == SOSARIA

    monkeypatch.setattr(Hands, "note", noted)
    seen = visits(assets, "GREY", 1, stop=stop)
    assert minded[False, True] > max(20, minded[False, False]) and not minded[True, False], minded
    seen.player.step(seen.game.sm)
    assert not [f for f in seen.player.hands._known if f.name == "guard"]
