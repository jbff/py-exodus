"""Discovery mode's notebook, shown: a pop-up over the map for each fact or
place the party learns, and the notebook itself (F5) over the game.

The notebook is the party's ``discovery`` dict (autoplay/discovery.py). The
controller queues pop-ups on ``party.discovery_toasts`` (title, text,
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
HINT = "F5 closes · any key closes · game paused"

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
                status = "not yet canvassed"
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
        f"Pub lines bought: {nb.get('pub', 0)}",
        f"Oracle lines bought: {nb.get('oracle', 0)}",
    ]
    if nb.get("dig_sites"):
        out.append("Exotics dug at " + ", ".join(f"{s[0]},{s[1]}" for s in nb["dig_sites"]))
    cleared = len(nb.get("dcleared", ()))
    if cleared or nb.get("dseen"):
        out.append(f"Dungeon levels cleared: {cleared} of 56")
    return out


class NotebookScreen(BaseScreen):
    """The notebook over the game; any key closes it."""

    is_overlay = True

    def __init__(self, party: Any, return_screen: BaseScreen | None = None, **kwargs: Any) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.party = party
        self._backdrop: pygame.Surface | None = None

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key not in (
            pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LCTRL, pygame.K_RCTRL,
            pygame.K_LALT, pygame.K_RALT, pygame.K_LGUI, pygame.K_RGUI,
        ):
            self.exit_screen()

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
        surface.blit(fh.render("Notebook", True, EGA_YELLOW), (_u(44, scale), _u(30, scale)))
        top = _u(78, scale)
        bottom = frame.bottom - _u(40, scale)
        col_w = (frame.width - _u(60, scale)) // 2
        left_x, right_x = _u(44, scale), _u(44, scale) + col_w + _u(20, scale)

        def heading(text, x, y):
            surface.blit(fb.render(text, True, EGA_BRIGHT_CYAN), (x, y))
            return y + fb.get_linesize() + _u(2, scale)

        def rows(items, x, y, colours=(EGA_WHITE, EGA_LIGHT_GRAY)):
            """Each (main, aside) on one line; what does not fit is counted."""
            step = fs.get_linesize()
            room = max(0, (bottom - y) // step)
            shown = items if len(items) <= room else items[: max(0, room - 1)]
            for main, aside in shown:
                img = fs.render(_fit(fs, main, col_w * 2 // 3), True, colours[0])
                surface.blit(img, (x, y))
                if aside:
                    surface.blit(
                        fs.render(_fit(fs, aside, col_w - img.get_width() - _u(16, scale)), True, colours[1]),
                        (x + img.get_width() + _u(10, scale), y),
                    )
                y += step
            if len(shown) < len(items):
                surface.blit(fs.render(f"...and {len(items) - len(shown)} more", True, EGA_DARK_GRAY), (x, y))
                y += step
            return y

        facts = fact_lines(nb)
        y = heading(f"What I have learned ({len(facts)})", left_x, top)
        y = rows([(cap(n), f"({nice(w)})" if w else "") for n, w in facts] or [("Nothing yet", "")], left_x, y)
        found = learned_lines(nb)
        if found and y < bottom - 3 * fs.get_linesize():
            y += _u(8, scale)
            y = heading(f"Found in the dungeons ({len(found)})", left_x, y)
            rows([(cap(t), f"({w})") for w, t in found], left_x, y)

        places = place_lines(nb)
        y = heading(f"Places found ({len(places)})", right_x, top)
        y = rows(places or [("None yet", "")], right_x, y, (EGA_BRIGHT_GREEN, EGA_LIGHT_GRAY))
        y += _u(8, scale)
        questions = discovery.open_questions(nb)
        if questions and y < bottom - 3 * fs.get_linesize():
            y = heading("Still to find out", right_x, y)
            y = rows([(q[:1].upper() + q[1:], "") for q in questions], right_x, y)
            y += _u(8, scale)
        if y < bottom - 2 * fs.get_linesize():
            y = heading("Counts", right_x, y)
            rows([(s, "") for s in summary_lines(nb)], right_x, y)

        hint = fs.render(HINT, True, EGA_DARK_GRAY)
        surface.blit(hint, (frame.centerx - hint.get_width() // 2, frame.bottom - _u(30, scale)))
        pygame.draw.line(
            surface, _RULE, (frame.left + _u(20, scale), top - _u(8, scale)),
            (frame.right - _u(20, scale), top - _u(8, scale)), 1,
        )
