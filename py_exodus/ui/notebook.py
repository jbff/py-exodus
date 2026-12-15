"""The notebook, shown: a pop-up over the map for each fact or
place the party learns, and the notebook itself (F5) over the game.

The notebook is the party's ``discovery`` dict (autoplay/discovery.py), kept
in every game: by discovery autoplay for itself, else by the note-taker
(autoplay/notetaker.py). Both queue pop-ups on ``party.discovery_toasts`` (title, text,
source); ``draw_toast`` shows them one at a time, each for a few seconds.
"""
from __future__ import annotations

from typing import Any

import pygame

from py_exodus.screens.base import BaseScreen
from py_exodus.ui.text_log import (
    EGA_BLACK,
    EGA_BRIGHT_CYAN,
    EGA_BRIGHT_GREEN,
    EGA_DARK_GRAY,
    EGA_LIGHT_GRAY,
    EGA_WHITE,
    EGA_YELLOW,
    get_hud_font,
)

TOAST_MS = 4000
HINT = "Left/Right or 1-4: page · Up/Down: more · F5 or any other key closes · game paused"

_FRAME_BG = (28, 24, 16)
_FRAME_EDGE = (200, 160, 40)
_RULE = (90, 80, 70)


def _u(v: float, scale: int) -> int:
    return int(round(v * scale / 3))


def _font(size: int, scale: int) -> pygame.font.Font:
    return get_hud_font(max(5, _u(size, scale)))


def _scale(surface: pygame.Surface) -> int:
    return 3 if surface.get_width() >= 640 else 1


_SMALL_WORDS = frozenset({"of", "the", "and", "in", "to"})


def nice(name: str) -> str:
    """A place name as the notebook writes it: "DARDIN'S PIT" -> "Dardin's Pit"."""
    words = str(name).lower().split()
    return " ".join(
        w if (i and w in _SMALL_WORDS) else w[:1].upper() + w[1:] for i, w in enumerate(words)
    )


def cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _fit(font: pygame.font.Font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "...")[0] > width:
        text = text[:-1]
    return text.rstrip() + "..."


# --- the pop-up -----------------------------------------------------------------

_toast: dict[str, Any] = {"shown": None, "since": 0}


def queue_toast(party: Any, title: str, text: str, source: str = "") -> None:
    toasts = party.__dict__.setdefault("discovery_toasts", [])
    toasts.append((title, text, source))
    del toasts[:-4]


def draw_toast(surface: pygame.Surface, screen: Any, now_ms: int | None = None) -> None:
    """The newest notebook entry over the map, for TOAST_MS."""
    party = getattr(screen, "party", None)
    if party is None or getattr(screen, "is_overlay", False):
        return
    now = pygame.time.get_ticks() if now_ms is None else now_ms
    queue = party.__dict__.get("discovery_toasts")
    shown = _toast["shown"]
    if shown is None or now - _toast["since"] >= TOAST_MS:
        shown = queue.pop(0) if queue else None
        _toast["shown"], _toast["since"] = shown, now
    if shown is None:
        return
    title, text, source = shown
    scale = _scale(surface)
    w = int(surface.get_width() * 0.52)
    x, y = _u(16, scale), _u(16, scale)
    ft, fb, fs = _font(18, scale), _font(20, scale), _font(15, scale)
    inner = w - 2 * _u(14, scale)
    lines = [(ft, f"Notebook · {title}", EGA_YELLOW), (fb, _fit(fb, cap(text), inner), EGA_WHITE)]
    if source:
        lines.append((fs, _fit(fs, source, inner), EGA_LIGHT_GRAY))
    h = sum(f.get_linesize() for f, _, _ in lines) + 2 * _u(10, scale)
    box = pygame.Surface((w, h), pygame.SRCALPHA)
    box.fill((*_FRAME_BG, 235))
    surface.blit(box, (x, y))
    pygame.draw.rect(surface, _FRAME_EDGE, (x, y, w, h), max(1, _u(3, scale)))
    ty = y + _u(10, scale)
    for f, t, colour in lines:
        surface.blit(f.render(t, True, colour), (x + _u(14, scale), ty))
        ty += f.get_linesize()


# --- what the notebook screen lists -----------------------------------------------

#: The quest page's topics, each with the facts it gathers (user 2026-12-14:
#: "what do I know about exotics? marks?" at a glance).
TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Exodus and the Snake", ("snake", "invoke", "mark_snake", "pray", "circle", "evocare")),
    ("Marks", ("mark_kings", "marks_dungeons", "mark_names", "devil_guard", "fire_dungeon")),
    ("Exotics and Dawn", ("exotics", "exotics_dawn", "dig", "dig_isles", "dawn", "dawn_where")),
    ("Ambrosia and the Cards", ("ambrosia", "whirlpool", "shrines", "search", "card_names", "insert", "card_order")),
    ("Time", ("time_lord", "time_dungeon")),
    ("Getting About", ("moongates", "bribe")),
)
OTHER_TOPIC = "Other"
#: discovery.open_questions' wording -> its topic.
QUESTION_TOPIC = {
    "dig where?": "Exotics and Dawn",
    "where is Dawn?": "Exotics and Dawn",
    "what order?": "Ambrosia and the Cards",
    "what invocation?": "Exodus and the Snake",
    "how past the snake?": "Exodus and the Snake",
}
PAGES = ("Quest", "Places", "Dungeons", "Log")


def topic_of(fact: str) -> str:
    for name, facts in TOPICS:
        if fact in facts:
            return name
    return OTHER_TOPIC


# A page is a list of blocks; a block is (heading, [(kind, main, aside)]),
# kind "fact", "place", "dim" or "line". Blocks are kept whole in a column
# where they fit.
Block = tuple[str, list[tuple[str, str, str]]]


def quest_blocks(nb: dict) -> list[Block]:
    """What the party knows, by topic, each with its open questions."""
    from py_exodus.autoplay import discovery

    by_topic: dict[str, list[tuple[str, str, str]]] = {}
    for (note, where), fact in zip(fact_lines(nb), nb.get("facts", ())):
        by_topic.setdefault(topic_of(fact), []).append(("fact", cap(note), f"({nice(where)})" if where else ""))
    sites = nb.get("dig_sites") or []
    if sites:
        by_topic.setdefault("Exotics and Dawn", []).append(
            ("fact", "Exotics dug up at " + ", ".join(f"[{s[0]},{s[1]}]" for s in sites), ""))
    for q in discovery.open_questions(nb):
        by_topic.setdefault(QUESTION_TOPIC.get(q, OTHER_TOPIC), []).append(("dim", "? " + cap(q), ""))
    order = [name for name, _ in TOPICS] + [OTHER_TOPIC]
    blocks = [(name, by_topic[name]) for name in order if by_topic.get(name)]
    return blocks or [("Nothing learned yet", [("dim", "Talk to people in the towns.", "")])]


def places_blocks(nb: dict) -> list[Block]:
    from py_exodus.autoplay import discovery

    towns, dungeons, other = [], [], []
    names = dict(place_lines(nb))
    for mid in nb.get("places", ()):
        from py_exodus.autoplay.subgoal import place_name

        name = nice(place_name(mid))
        status = names.get(name, "")
        if mid in discovery.TOWNS:
            out = len(nb.get("unreached", {}).get(str(mid), ()))
            if out:
                status += f", {out} out of reach"
            towns.append(("place", name, status))
        elif mid == 2:
            other.append(("place", name, status))
        else:
            dungeons.append(("place", name, status))
    blocks = []
    if towns:
        blocks.append((f"Towns and castles ({len(towns)})", towns))
    if dungeons:
        blocks.append((f"Dungeons ({len(dungeons)})", dungeons))
    if other:
        blocks.append(("Elsewhere", other))
    blocks.append(("Counts", [("line", t, "") for t in summary_lines(nb)]))
    if len(blocks) == 1:
        blocks.insert(0, ("No places found yet", []))
    return blocks


def dungeon_blocks(nb: dict) -> list[Block]:
    """Each dungeon the party knows: levels cleared and peered, and the
    fountains, marks and winds found there, by level."""
    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.autoplay.subgoal import place_name

    blocks = []
    for mid in dk.DUNGEONS:
        cleared = sorted(p[1] + 1 for p in nb.get("dcleared", ()) if p[0] == mid)
        peered = sorted(p[1] + 1 for p in nb.get("peered", ()) if p[0] == mid)
        book = nb.get("dlearned", {}).get(str(mid), {})
        known = mid in nb.get("places", ()) or str(mid) in nb.get("dseen", {})
        if not (cleared or peered or book or known):
            continue
        lines = []
        if cleared:
            lines.append(("line", f"Levels cleared: {', '.join(map(str, cleared))}", ""))
        if peered:
            lines.append(("line", f"Levels peered: {', '.join(map(str, peered))}", ""))
        # One line for all the winds, one for all the traps (user 2026-12-14),
        # one for all the gremlins.
        hidden: dict[str, dict[int, list[str]]] = {"WIND_TRAP": {}, "PIT_TRAP": {}, "GREMLINS": {}}
        for key, tile in sorted(book.items(), key=lambda kv: (int(kv[0].split(",")[2]), kv[0])):
            x, y, z = (int(v) for v in key.split(","))
            if tile in hidden:
                hidden[tile].setdefault(z + 1, []).append(f"[{x},{y}]")
                continue
            lines.append(("fact", cap(dk.LEARNED_TEXT.get(tile, tile.lower())), f"(level {z + 1} [{x},{y}])"))
        for tile, label in (("WIND_TRAP", "Strange winds"), ("PIT_TRAP", "Traps"), ("GREMLINS", "Gremlins")):
            if hidden[tile]:
                lines.append(("fact", f"{label}: " + ", ".join(
                    f"level {z} {' '.join(spots)}" for z, spots in sorted(hidden[tile].items())), ""))
        if not lines:
            entered = str(mid) in nb.get("dseen", {})
            lines.append(("dim", "Nothing found yet" if entered else "Not yet entered", ""))
        blocks.append((nice(place_name(mid)), lines))
    return blocks or [("No dungeon entered yet", [])]


def log_blocks(nb: dict) -> list[Block]:
    """Every clue line, as heard, in the order heard."""
    heard = nb.get("heard", ())
    lines = [("line", f"{i}. \"{t}\"", f"({nice(w)})") for i, (t, w) in enumerate(heard, 1)]
    return [(f"Every clue heard ({len(lines)})", lines or [("dim", "Nothing heard yet", "")])]


PAGE_BLOCKS = (quest_blocks, places_blocks, dungeon_blocks, log_blocks)


def fact_lines(nb: dict) -> list[tuple[str, str]]:
    """(note, where heard) for each fact, in the order learned."""
    from py_exodus.autoplay import discovery

    where: dict[str, str] = {}
    for frag, place in nb.get("heard", ()):
        for f2, facts in discovery._CLUES_NORM:
            if f2 == frag:
                for f in facts:
                    where.setdefault(f, place)
    return [(discovery.FACT_NOTES.get(f, f), where.get(f, "")) for f in nb.get("facts", ())]


def place_lines(nb: dict) -> list[tuple[str, str]]:
    """(place, what the party has done there) for each place found."""
    from py_exodus.autoplay import discovery
    from py_exodus.autoplay.subgoal import place_name

    out = []
    for mid in nb.get("places", ()):
        name = nice(place_name(mid))
        if mid in discovery.TOWNS:
            if str(mid) not in nb.get("canvassed", {}):
                been = mid in nb.get("visited", ()) or nb.get("talked", {}).get(str(mid))
                status = "visited" if been else "not yet visited"
            elif nb.get("unreached", {}).get(str(mid)):
                status = "partly cleared"
            else:
                status = "cleared"
        elif mid == 2:
            status = "seen"
        else:
            cleared = sum(1 for p in nb.get("dcleared", ()) if p[0] == mid)
            peered = sum(1 for p in nb.get("peered", ()) if p[0] == mid)
            parts = []
            if cleared:
                parts.append(f"{cleared} of 8 levels cleared")
            if peered:
                parts.append(f"{peered} peered")
            status = ", ".join(parts) if parts else (
                "entered" if nb.get("dseen", {}).get(str(mid)) else "not yet entered"
            )
        out.append((name, status))
    return out


def learned_lines(nb: dict) -> list[tuple[str, str]]:
    """(dungeon, what a fixture there turned out to be) for each fountain,
    mark and wind learned by use, by dungeon and level."""
    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.autoplay.subgoal import place_name

    out = []
    for mid in dk.DUNGEONS:
        book = nb.get("dlearned", {}).get(str(mid), {})
        for key, tile in sorted(book.items(), key=lambda kv: (int(kv[0].split(",")[2]), kv[0])):
            z = int(key.split(",")[2])
            text = dk.LEARNED_TEXT.get(tile, tile.lower())
            out.append((nice(place_name(mid)), f"level {z + 1}: {text}"))
    return out


def summary_lines(nb: dict) -> list[str]:
    from py_exodus.autoplay import discovery

    seen = discovery.seen_count(nb) * 100 // (discovery.SOSARIA_SIZE ** 2)
    out = [
        f"Sosaria seen: {seen}%",
        f"Pub lines bought: {discovery.lines_bought(nb, 'pub')}",
        f"Oracle lines bought: {discovery.lines_bought(nb, 'oracle')}",
    ]
    if nb.get("dig_sites"):
        out.append("Exotics dug at " + ", ".join(f"[{s[0]},{s[1]}]" for s in nb["dig_sites"]))
    cleared = len(nb.get("dcleared", ()))
    if cleared:
        out.append(f"Dungeon levels cleared: {cleared} of 56")
    return out


class NotebookScreen(BaseScreen):
    """The notebook over the game, in pages: the quest by topic, places,
    dungeons, and the log of every clue heard. Left/Right (or 1-4) turn the
    page, Up/Down (PgUp/PgDn) show more of a long one; any other key closes."""

    is_overlay = True
    _NAV = {
        pygame.K_LEFT: ("page", -1), pygame.K_RIGHT: ("page", 1), pygame.K_TAB: ("page", 1),
        pygame.K_UP: ("scroll", -1), pygame.K_DOWN: ("scroll", 1),
        pygame.K_PAGEUP: ("scroll", -1), pygame.K_PAGEDOWN: ("scroll", 1),
        pygame.K_1: ("goto", 0), pygame.K_2: ("goto", 1), pygame.K_3: ("goto", 2), pygame.K_4: ("goto", 3),
    }

    def __init__(self, party: Any, return_screen: BaseScreen | None = None, **kwargs: Any) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.party = party
        self.page = 0
        self.scroll = 0  # in column pairs
        self._backdrop: pygame.Surface | None = None

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN or event.key in (
            pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LCTRL, pygame.K_RCTRL,
            pygame.K_LALT, pygame.K_RALT, pygame.K_LGUI, pygame.K_RGUI,
        ):
            return
        nav = self._NAV.get(event.key)
        if nav is None:
            self.exit_screen()
            return
        what, n = nav
        if what == "scroll":
            self.scroll = max(0, self.scroll + n)  # render clamps the top
        else:
            self.page = n if what == "goto" else (self.page + n) % len(PAGES)
            self.scroll = 0

    def _draw_backdrop(self, surface: pygame.Surface) -> None:
        size = surface.get_size()
        if self._backdrop is None or self._backdrop.get_size() != size:
            surface.fill(EGA_BLACK)
            if self.return_screen is not None:
                self.return_screen.render(surface)
            dim = pygame.Surface(size, pygame.SRCALPHA)
            dim.fill((0, 0, 0, 170))
            surface.blit(dim, (0, 0))
            self._backdrop = surface.copy()
        else:
            surface.blit(self._backdrop, (0, 0))

    @staticmethod
    def flow(blocks: list[Block], rows: int) -> list[list[tuple[str, str, str]]]:
        """Lay blocks into columns of ``rows`` lines: a block starts a new
        column rather than split, unless it is taller than a column."""
        cols: list[list[tuple[str, str, str]]] = [[]]
        for title, lines in blocks:
            block = [("head", title, "")] + list(lines)
            col = cols[-1]
            gap = 1 if col else 0
            if col and len(col) + gap + len(block) > rows and len(block) <= rows:
                cols.append([])
                col, gap = cols[-1], 0
            if gap:
                col.append(("gap", "", ""))
            for line in block:
                if len(cols[-1]) >= rows:
                    cols.append([("head", f"{title} (cont.)", "")] if line[0] != "head" else [])
                cols[-1].append(line)
        return [c for c in cols if c]

    def render(self, surface: pygame.Surface) -> None:
        from py_exodus.autoplay import discovery

        width, height = surface.get_size()
        scale = _scale(surface)
        self._draw_backdrop(surface)
        frame = pygame.Rect(_u(24, scale), _u(20, scale), width - 2 * _u(24, scale), height - 2 * _u(20, scale))
        pygame.draw.rect(surface, _FRAME_BG, frame)
        pygame.draw.rect(surface, _FRAME_EDGE, frame, max(1, _u(4, scale)))
        nb = getattr(self.party, "discovery", None) or discovery.new_notebook()

        fh, fs, fb = _font(26, scale), _font(15, scale), _font(17, scale)
        title = fh.render("Notebook", True, EGA_YELLOW)
        surface.blit(title, (_u(44, scale), _u(30, scale)))
        # the page tabs
        tx = _u(44, scale) + title.get_width() + _u(30, scale)
        for i, name in enumerate(PAGES):
            img = fb.render(f"{i + 1} {name}", True, EGA_YELLOW if i == self.page else EGA_DARK_GRAY)
            ty = _u(30, scale) + title.get_height() - img.get_height()
            surface.blit(img, (tx, ty))
            if i == self.page:
                pygame.draw.line(surface, EGA_YELLOW, (tx, ty + img.get_height()),
                                 (tx + img.get_width(), ty + img.get_height()), max(1, _u(2, scale)))
            tx += img.get_width() + _u(24, scale)

        top = _u(78, scale)
        bottom = frame.bottom - _u(44, scale)
        col_w = (frame.width - _u(60, scale)) // 2
        xs = (_u(44, scale), _u(44, scale) + col_w + _u(20, scale))
        step = fs.get_linesize()
        rows = max(1, (bottom - top) // step)
        cols = self.flow(PAGE_BLOCKS[self.page](nb), rows)
        pairs = max(1, (len(cols) + 1) // 2)
        self.scroll = min(self.scroll, pairs - 1)
        colours = {"fact": EGA_WHITE, "line": EGA_WHITE, "place": EGA_BRIGHT_GREEN, "dim": EGA_DARK_GRAY}
        for x, col in zip(xs, cols[2 * self.scroll: 2 * self.scroll + 2]):
            y = top
            for kind, main, aside in col:
                if kind == "head":
                    surface.blit(fb.render(_fit(fb, main, col_w), True, EGA_BRIGHT_CYAN), (x, y))
                elif kind != "gap":
                    img = fs.render(_fit(fs, main, col_w * 2 // 3 if aside else col_w), True, colours[kind])
                    surface.blit(img, (x, y))
                    if aside:
                        surface.blit(
                            fs.render(_fit(fs, aside, col_w - img.get_width() - _u(16, scale)), True, EGA_LIGHT_GRAY),
                            (x + img.get_width() + _u(10, scale), y),
                        )
                y += step

        foot = HINT
        if pairs > 1:
            foot = f"Part {self.scroll + 1} of {pairs} · " + foot
        hint = fs.render(_fit(fs, foot, frame.width - _u(40, scale)), True, EGA_DARK_GRAY)
        surface.blit(hint, (frame.centerx - hint.get_width() // 2, frame.bottom - _u(30, scale)))
        pygame.draw.line(
            surface, _RULE, (frame.left + _u(20, scale), top - _u(8, scale)),
            (frame.right - _u(20, scale), top - _u(8, scale)), 1,
        )
