"""The notebook kept for the player, whoever is playing (user 2026-12-15).

Discovery autoplay writes its own notebook as it goes (controller ``_disc_*``)
and acts on it. In every other game, played by hand or by walkthrough
autoplay, the ``NoteTaker`` fills the same notebook (``party.discovery``)
from what the screen has shown: clue lines, places seen, levels peered,
fountains drunk from, marks touched, pub and oracle lines bought.

It only writes. Nothing outside discovery mode reads the notebook to decide
anything (``discovery.notebook`` is None there), so walkthrough autoplay plays
the same with it or without it. It adds nothing to the message window; a new
entry pops up over the map, except while autoplay plays (``quiet``).
"""
from __future__ import annotations

from typing import Any

from py_exodus.autoplay import discovery
from py_exodus.autoplay import dungeon_knowledge as dk
from py_exodus.autoplay import town_folk
from py_exodus.world.dungeon import DungeonTile

#: Where the Exotics lie (special_commands.do_dig), and what comes up.
_DIG_KINDS = {(33, 3): "weapon", (19, 44): "armour"}


class NoteTaker:
    def __init__(self) -> None:
        self._hist: Any = None  # the party's LogHistory, read up to _mark
        self._mark = 0
        self._tail = ""
        self._seen_at: tuple | None = None
        self._mapped_at: tuple | None = None

    def watch(self, screen: Any, quiet: bool = False) -> None:
        """Note what ``screen`` shows now; ``quiet``: no pop-ups."""
        party = getattr(screen, "party", None)
        if party is None or not hasattr(party, "members") or getattr(screen, "text_log", None) is None:
            return
        nb = discovery.ensure_notebook(party)
        new: list[tuple[str, str, str]] = []
        kind = type(screen).__name__
        if kind == "OverworldScreen" and str(getattr(screen, "map_id", "")) == "0":
            self._sosaria(screen, party, nb, new)
        elif kind in ("TownScreen", "DungeonScreen"):
            discovery.visit(nb, self._map_id(screen, party))
        if kind == "DungeonScreen":
            self._dungeon(screen, party, nb, new)
        self._listen(screen, party, nb, new)
        for what, n in party.__dict__.get("lines_bought", ()):
            discovery.line_bought(nb, what, n)
        for entry in new:
            discovery.note_find(nb, *entry)
        if quiet:
            party.__dict__.pop("discovery_toasts", None)
            return
        from py_exodus.ui.notebook import queue_toast

        for entry in new:
            queue_toast(party, *entry)

    def watch_map(self, screen: Any) -> None:
        """Remember what ``screen`` shows of a town, a castle or Ambrosia, and
        any map a gem shows (map_memory.py), and who is met and talked to in a
        town (town_folk.py). In every game, discovery autoplay's too: it keeps
        the rest of its notebook itself."""
        from py_exodus.autoplay import map_memory as mm
        from py_exodus.ui.renderer import occupied_cells
        from py_exodus.world.field_of_view import compute_fov

        party, gmap = getattr(screen, "party", None), getattr(screen, "game_map", None)
        if type(screen).__name__ not in ("OverworldScreen", "TownScreen") or gmap is None:
            return
        if not hasattr(party, "members"):
            return
        nb, mid = discovery.ensure_notebook(party), self._map_id(screen, party)
        if getattr(screen, "gem_view_active", False):
            mm.note_mapped(nb, mid)
        if mid == mm.SOSARIA:
            return  # its sight finds places too: _sosaria, or autoplay's own
        x, y = getattr(screen, "avatar_x", party.x), getattr(screen, "avatar_y", party.y)
        town = type(screen).__name__ == "TownScreen"
        heard = tuple(screen.talked_to) if town else ()
        at = (id(nb), mid, x, y, gmap.revision, heard, tuple((n.x, n.y) for n in gmap.npcs) if town else ())
        if at == self._mapped_at:
            return
        self._mapped_at = at
        occupied = occupied_cells(gmap, party, getattr(screen, "creatures", ()))
        seen = compute_fov(gmap, x, y, occupied=occupied)
        if town:  # before the squares are noted: an older save's tell whom it had met
            town_folk.note(party, nb, mid, gmap.npcs, seen, heard)
        mm.note_seen(nb, mid, seen)

    @staticmethod
    def _map_id(screen: Any, party: Any) -> int:
        from py_exodus.autoplay.controller import AutoPlayController

        return AutoPlayController._screen_map_id(screen, party)

    def _sosaria(self, screen, party, nb, new) -> None:
        from py_exodus.autoplay.controller import AutoPlayController
        from py_exodus.autoplay.subgoal import place_name
        from py_exodus.ui.notebook import nice
        from py_exodus.world.field_of_view import compute_fov

        gmap = getattr(screen, "game_map", None)
        if gmap is None:
            return
        px, py = getattr(screen, "avatar_x", party.x), getattr(screen, "avatar_y", party.y)
        dawn = AutoPlayController._dawn_open(screen)
        at = ("S", id(nb), px, py, dawn)
        if at == self._seen_at:
            return
        self._seen_at = at
        occupied = [(c["x"], c["y"]) for c in getattr(screen, "creatures", ()) if "x" in c and "y" in c]
        for mid in discovery.see(nb, compute_fov(gmap, px, py, occupied=occupied), dawn_open=dawn):
            x, y = discovery.PLACES[mid]
            new.append(("A place found", f"{nice(place_name(mid))} lies at [{x},{y}]", ""))

    def _dungeon(self, screen, party, nb, new) -> None:
        mid = self._map_id(screen, party)
        if mid not in dk.DUNGEONS:
            return
        st = screen.state
        if getattr(screen, "gem_view_active", False) and not dk.level_peered(nb, mid, st.z):
            nb["peered"].append([mid, st.z])
        used, screen.fixture_used = getattr(screen, "fixture_used", None), None
        if used is not None:
            self._fixture(nb, mid, *used, new)
        dk.learn_traps(nb, mid, st)
        lit = bool(getattr(st, "is_torch_on", False))
        at = ("D", id(nb), mid, st.x, st.y, st.z, st.dir, lit)
        if at == self._seen_at:
            return
        self._seen_at = at
        cells = dk.look(st.dmap, st.x, st.y, st.z, st.dir, lit=lit)
        dk.record_sight(nb, mid, st.z, cells)
        if st.current_tile == DungeonTile.WIND_TRAP:
            self._fixture(nb, mid, st.x, st.y, st.z, st.current_tile, new)

    @staticmethod
    def _fixture(nb, mid: int, x: int, y: int, z: int, tile, new) -> None:
        from py_exodus.autoplay.subgoal import place_name
        from py_exodus.ui.notebook import cap, nice

        if dk.learn_spot(nb, mid, x, y, z, tile) and tile != DungeonTile.WIND_TRAP:
            text = dk.LEARNED_TEXT.get(tile.name, tile.name.lower())
            new.append(("Learned", f"{cap(text)}, level {z + 1}", nice(place_name(mid))))

    def _listen(self, screen, party, nb, new) -> None:
        """Read the message window's new lines against the clue table."""
        from py_exodus.autoplay.subgoal import place_name
        from py_exodus.ui.notebook import nice, topic_of

        hist = screen.text_log.history
        if hist is not self._hist:
            self._hist, self._mark, self._tail = hist, 0, ""
        if self._mark >= hist.total:
            return
        text = " ".join(hist.since(self._mark))
        facts = discovery.learn(nb, f"{self._tail} {text}", place_name(self._map_id(screen, party)))
        self._mark, self._tail = hist.total, text[-160:]
        if type(screen).__name__ == "DungeonScreen":
            dk.note_warning(nb, self._map_id(screen, party), screen.state.z, text)
        heard = nb["heard"][-1] if facts and nb["heard"] else None
        for f in facts:
            source = f"{nice(heard[1])}: \"{heard[0]}\"" if heard else ""
            new.append((topic_of(f), discovery.FACT_NOTES.get(f, f), source))
        if discovery._DIG_FOUND in text.upper() and type(screen).__name__ == "OverworldScreen":
            x, y = getattr(screen, "avatar_x", party.x), getattr(screen, "avatar_y", party.y)
            kind = _DIG_KINDS.get((x, y))
            if kind and not any(s[:2] == [x, y] for s in nb["dig_sites"]):
                nb["dig_sites"].append([x, y, kind])
                new.append(("Found", f"the Exotic {kind}, dug at [{x},{y}]", ""))
