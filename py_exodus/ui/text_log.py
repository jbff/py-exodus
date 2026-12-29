"""HUD Scrolling Text Log and Interactive Command/Dialogue Stream.

Scroll-back ruling (user bug 2026-11-09). The shared ``TextLog`` used by
the overworld, town, dungeon and combat screens scrolls back:

- PRIMARY: a viewport offset (``scroll_offset``) lets the player scroll UP
  through the full message history. The mouse wheel scrolls at any time;
  PageUp/PageDown always work; arrow keys scroll ONLY while the log is
  waiting on a prompt that cannot consume them (e.g. the single-letter
  vendor "Buy what?" prompt) — during a direction prompt the arrows are
  answers, not scroll keys, and while no prompt is waiting they remain
  avatar-command keys.
- While scrolled up (offset > 0), new arriving lines never yank the view
  back to the bottom (the offset pins the view in place); at offset 0 the
  view sticks to the bottom as messages arrive.
- Any key OTHER than a scroll key that gets consumed by an active prompt
  returns the view to the bottom FIRST, so an answer is never given
  against a scrolled-away view.
- A long list (a shop's wares, a member's weapons) prints one entry to a
  row and waits for a key between pages (``add_paged``), as the C64 did.
  Nothing else pauses; scroll-back covers review.
- A small "▲ N" indicator is drawn in the log corner while the view is
  scrolled away from the bottom.

SECONDARY: when no font is supplied, the log picks its font size by
measured font metrics — the largest size that does not reduce the row
budget of the readable floor (size 10 / linesize 12). At the real scale-3
log strip (528x72 native) this is 5 readable rows where the old ladder
showed 3.

C64 FACE (``--font c64``, ``face="c64"``): the log is drawn in the C64
original's 8x8 font (py_exodus/ui/pixel_font.py ``c64_font``), wrapped at
``C64_COLS`` characters (the C64's sixteen) and drawn in capitals, as the
C64 prints, at the largest whole-pixel scale that fits ``C64_SIZE_COLS``
in the panel (2 at 960x720), with one font pixel between rows. A prompt longer than a row
wraps onto the rows above its last.
"""
from __future__ import annotations

import re
import textwrap
from collections.abc import Callable
from functools import lru_cache
from typing import Any
from pathlib import Path

import pygame

# --- Classic EGA 16 Color Palette (RGB tuples) ---
EGA_BLACK = (0, 0, 0)
EGA_BROWN = (170, 85, 0)
EGA_LIGHT_GRAY = (170, 170, 170)
EGA_DARK_GRAY = (85, 85, 85)
EGA_BRIGHT_GREEN = (85, 255, 85)
EGA_BRIGHT_CYAN = (85, 255, 255)
EGA_BRIGHT_RED = (255, 85, 85)
EGA_BRIGHT_MAGENTA = (255, 85, 255)
EGA_YELLOW = (255, 255, 85)
EGA_WHITE = (255, 255, 255)

_FONT_CACHE: dict[tuple[str | None, int], pygame.font.Font] = {}

_DEFAULT_FONT = "BarlowSemiCondensed-Medium.ttf"  # OFL, assets/fonts/OFL-Barlow.txt

_CANDIDATE_FONT_PATHS = [
    Path("assets/fonts/BarlowSemiCondensed-Medium.ttf"),
    Path(__file__).parent.parent.parent / "assets/fonts/BarlowSemiCondensed-Medium.ttf",
]


def get_hud_font(size: int = 16, font_name: str | None = None) -> pygame.font.Font:
    """Retrieve or load cached TrueType/bitmap font with graceful fallback."""
    key = (font_name, size)
    if key in _FONT_CACHE:
        font_obj = _FONT_CACHE[key]
        try:
            # Check if font is still valid in case pygame.font.quit() was called
            font_obj.get_linesize()
            return font_obj
        except (pygame.error, Exception):
            _FONT_CACHE.pop(key, None)

    if not pygame.font.get_init():
        pygame.font.init()

    font_obj: pygame.font.Font | None = None

    # Default UI font: Barlow Semi Condensed (user's pick, 2026-11-22)
    search_name = font_name if font_name not in (None, "default", "hud") else _DEFAULT_FONT

    for base in _CANDIDATE_FONT_PATHS:
        candidate = base.parent / search_name
        if candidate.exists():
            try:
                font_obj = pygame.font.Font(str(candidate), size)
                break
            except (pygame.error, OSError, RuntimeError):
                continue

    # Fallback to default font or system font
    if font_obj is None:
        try:
            font_obj = pygame.font.Font(None, size)
        except (pygame.error, OSError, RuntimeError):
            try:
                font_obj = pygame.font.SysFont("Courier, monospace", size)
            except (pygame.error, OSError, RuntimeError):
                font_obj = pygame.font.Font(None, size)

    _FONT_CACHE[key] = font_obj
    return font_obj


#: Lines the game-wide log keeps (user 2026-12-14: one log for the whole
#: game, its tail capped).
HISTORY_CAP = 2000


class Command(str):
    """A log line that is a command given at the prompt: drawn with the
    prompt's triangle, dimmed, in the margin. A step (``STEPS``) given again
    straight after is counted on its line, "North x2" (user 2026-12-21)."""

    word: str
    times: int

    def __new__(cls, word: str, times: int = 1) -> Command:
        self = super().__new__(cls, word if times == 1 else f"{word} x{times}")
        self.word, self.times = word, times
        return self


#: The commands counted when repeated: steps, turns and passes.
STEPS = frozenset({
    "north", "south", "east", "west", "advance", "retreat", "turn left", "turn right", "pass",
})


class LogHistory(list):
    """The game's message history, shared by every screen's TextLog so
    scrolling back shows towns, dungeons and fights in order. Keeps the last
    ``HISTORY_CAP`` lines; ``total`` counts every line ever added, so a
    reader can ask for the lines since a mark (``since``)."""

    def __init__(self) -> None:
        super().__init__()
        self.total = 0

    def add(self, line: str) -> None:
        self.append(line)
        self.total += 1
        if len(self) > HISTORY_CAP + 200:  # trimmed in batches
            del self[: len(self) - HISTORY_CAP]

    def since(self, mark: int) -> list[str]:
        """The lines added after ``total`` was ``mark`` (those still kept)."""
        first = self.total - len(self)
        return list(self[max(0, mark - first):])


def shared_history(party: Any) -> LogHistory:
    """The party's game-wide history (one per game, not saved)."""
    if party is None:
        return LogHistory()
    hist = party.__dict__.get("_log_history")
    if not isinstance(hist, LogHistory):
        hist = LogHistory()
        party.__dict__["_log_history"] = hist
    return hist


@lru_cache(maxsize=2048)
def drawn(font: pygame.font.Font, text: str, color: tuple[int, ...]) -> pygame.Surface:
    """``text`` as ``font`` draws it, smoothed, in ``color``. The panels
    draw the same words at every frame, sixty times a second, and drawing
    them was most of a frame's work; the same words in the same font and
    colour are the same picture, so each is drawn once. For blitting only:
    never drawn on."""
    return font.render(text, True, color)


@lru_cache(maxsize=4096)
def _fitted(font: pygame.font.Font, raw: str, width: int) -> tuple[str, ...]:
    """``raw`` word-wrapped to ``width`` pixels in ``font``. The same words
    in the same font always wrap the same, and the game says the same lines
    over and over (a step's direction, a fight's), so each is measured once."""
    return tuple(TextLog._wrap_words(raw, lambda t: font.size(t)[0] <= width))


class TextLog:
    """Maintains scrolling HUD message history and interactive input prompt stream.

    Supports word-wrapping to viewport width, history buffering, backspace editing,
    cancellation, and sequential/nested prompts for vendor shopping and dialogues.
    """

    def __init__(
        self,
        max_lines: int = 5,
        wrap_width: int | None = None,
        font: pygame.font.Font | None = None,
        face: str | None = None,
        history: LogHistory | None = None,
    ) -> None:
        self.max_lines = max_lines
        self.wrap_width = wrap_width
        self._font = font
        #: "c64": drawn in the C64 original's 8x8 font (--font c64).
        self.face = face

        self.lines: list[str] = []
        self.history: LogHistory = history if history is not None else LogHistory()

        self.is_waiting_for_input: bool = False
        self.current_prompt: str = ""
        # What the waiting prompt asks, for code that answers it (autoplay):
        # a shop question is tagged ("shop:item", "shop:confirm", ...) so the
        # answer never depends on the shop's wording.
        self.prompt_tag: str | None = None
        self.input_buffer: str = ""
        self.single_char: bool = False
        self._allow_empty: bool = True
        self._callback: Callable[[str], None] | None = None
        self._on_cancel: Callable[[], None] | None = None
        # Scroll-back viewport: 0 = stuck to the newest line; N = the window
        # ends N history lines above the newest (N grows as lines arrive so
        # a scrolled-up view stays pinned). See module docstring for the
        # scroll-back ruling.
        self.scroll_offset: int = 0
        # History row budget, refreshed by render(); scroll/page helpers use
        # it when no explicit row count is passed.
        self.visible_rows: int = 1
        # Font size chosen by the last render() (readable floor is 10).
        self.font_size: int = 13
        # Rows the waiting prompt takes (the c64 face wraps a long one).
        self.prompt_rows: int = 1
        # A command key was read: the next line is the command's own.
        self._command: bool = False
        # The last row is the prompt's alone (the game screens; ``render``).
        self._prompt_row: bool = False
        # Whether the answered prompt is added to the log (``prompt``).
        self._echo: bool = True
        #: Called when a prompt is answered or cancelled and none follows.
        self.on_settled: Callable[[], None] | None = None

    def add_message(self, msg: str) -> None:
        """Add a message to the scrolling log, wrapping text if wrap_width is set."""
        if not msg:
            self._append_line("")
            return

        # Split existing newlines first
        raw_lines = msg.split("\n")
        for raw in raw_lines:
            if self.wrap_width is not None:
                for w in self._wrap(raw):
                    self._append_line(w)
            else:
                self._append_line(raw)

    def laid_out(self, text: str) -> str:
        """A text in the C64's own sixteen-column layout (its line breaks
        and the spaces that centre its rows): as it is in the c64 face;
        the spacing dropped in a proportional one, where it centres
        nothing."""
        if self.c64:
            return text
        return "\n".join(" ".join(row.split()) for row in text.split("\n"))

    #: The tag of the wait between a long list's pages (``add_paged``).
    PAGE_TAG = "page"
    #: What the wait shows (user 2026-12-14).
    PAGE_PROMPT = "(more)"

    def page_rows(self) -> int:
        """Rows of a list that show at once above a one-row prompt."""
        rows = self.visible_rows if self.visible_rows > 1 else self.TALL_ROWS
        return max(1, rows - 1)

    def add_paged(
        self,
        rows: list[str],
        then: Callable[[], None] | None = None,
        answers: bool = False,
    ) -> None:
        """Print a list one entry to a row, a panel's worth at a time, as
        the C64 paged its long lists: a key shows the next page, and
        ``then`` runs after the last. With ``answers``, ``then`` opens the
        prompt the list is for, and a letter or digit typed at a page break
        is that prompt's answer (the pages left are not shown)."""
        size = self.page_rows()
        for row in rows[:size]:
            self.add_message(row)
        rest = rows[size:]
        if not rest:
            if then is not None:
                then()
            return

        def _next(key: str = "") -> None:
            key = key.strip()
            if answers and key and then is not None:
                then()
                if self.is_waiting_for_input:
                    self.submit_input(key)
                return
            self.add_paged(rest, then, answers)

        self._wait_page(_next)

    def add_passages(self, passages: list[str], then: Callable[[], None] | None = None) -> None:
        """Print passages that are read one at a time (the whirlpool's
        three): each waits for a key before the next, and ``then`` runs
        after the key that follows the last."""
        self.add_message(passages[0])
        self._wait_page(lambda _="": self.add_passages(passages[1:], then) if passages[1:] else (then and then()))

    def _wait_page(self, go: Callable[[str], None]) -> None:
        """Wait for any key at ``PAGE_PROMPT``; the wait leaves no line."""
        self.prompt(
            self.PAGE_PROMPT, callback=go, single_char=True,
            on_cancel=lambda: go(""), tag=self.PAGE_TAG, echo=False,
        )

    #: The log's text width in pixels at 3x and the size it is measured at
    #: (the size render picks): the width of the C64's sixteen columns (user
    #: 2026-12-19: the wide pane is never filled).
    WRAP_PX = 256
    #: The margin at the left, which holds the prompt's triangle as the C64's
    #: frame did ($5085: glyph $1D at column 24, the text from column 25).
    GUTTER = 14
    WRAP_FONT_SIZE = 18
    #: A pane narrower than this is only as wide as the wrapped lines
    #: (ui/layout.py's 272px): their size is the most it can show.
    NARROW = 300
    #: The c64 face's columns: the C64 text window's sixteen, which its
    #: words are laid out for.
    C64_COLS = 16
    #: The columns that set the c64 face's size: 32 eight-pixel characters
    #: at scale 2 fill the 960x720 panel's 520px.
    C64_SIZE_COLS = 32

    @property
    def c64(self) -> bool:
        """Whether the log is drawn in the C64 original's font."""
        return self.face == "c64"

    def _wrap(self, raw: str) -> list[str]:
        """Word-wrap one line to the pane's pixel width. The C64 words are
        capitals, which run wider than the old 64-character budget allowed
        for; a font that will not load falls back to that budget, and a
        log given a narrower budget than the screens' 64 keeps it."""
        if self.wrap_width < 64:
            if len(raw) <= self.wrap_width:
                return [raw]
            return textwrap.wrap(raw, width=self.wrap_width) or [""]
        if self.c64:
            return self._wrap_c64(raw)
        try:
            font = self._font or get_hud_font(size=self.WRAP_FONT_SIZE)
        except (pygame.error, Exception):
            if len(raw) <= self.wrap_width:
                return [raw]
            return textwrap.wrap(raw, width=self.wrap_width) or [""]
        return list(_fitted(font, raw, self.WRAP_PX))

    def _wrap_c64(self, raw: str) -> list[str]:
        """Word-wrap to ``C64_COLS`` characters; a longer word is cut."""
        cols = self.C64_COLS
        lines = self._wrap_words(raw, lambda t: len(t) <= cols)
        return [ln[i:i + cols] for ln in lines for i in range(0, max(1, len(ln)), cols)]

    @staticmethod
    def _wrap_words(raw: str, fits: Callable[[str], bool]) -> list[str]:
        """Greedy word wrap of ``raw`` (split on single spaces)."""
        if fits(raw):
            return [raw]
        lines: list[str] = []
        cur = ""
        for word in raw.split(" "):
            trial = f"{cur} {word}" if cur else word
            if cur and not fits(trial):
                lines.append(cur)
                cur = word
            else:
                cur = trial
        lines.append(cur)
        return lines or [""]

    def _append_line(self, line: str) -> None:
        """Internal helper to append line to history and visible scrolling lines."""
        if self._command and line:
            self._command = False
            last = self.history[-1] if self.history else None
            if isinstance(last, Command) and last.word == line and line.lower() in STEPS:
                self.history[-1] = line = Command(line, last.times + 1)
                if self.lines:
                    self.lines[-1] = line
                return
            line = Command(line)
        self.history.add(line)
        self.lines.append(line)
        if len(self.lines) > self.max_lines:
            self.lines.pop(0)
        if self.scroll_offset:
            # A scrolled-up view stays pinned to the same history content;
            # only a bottom-stuck view (offset 0) rides along with arrivals.
            # Never past the oldest line kept (the history is trimmed).
            self.scroll_offset = min(self.scroll_offset + 1, max(0, len(self.history) - 1))

    def begin_command(self) -> None:
        """A command key was read at the prompt: the first line that follows
        is the command (the C64 printed it beside the prompt's triangle)."""
        self._command = True

    # --- Scroll-back (module docstring rules) ---

    def _snap_to_bottom(self) -> None:
        """Return the viewport to the newest line (offset 0)."""
        self.scroll_offset = 0

    def _history_rows(self) -> int:
        """History rows the viewport shows: the prompt's rows (one, or more
        when the c64 face wraps a long prompt) are not history."""
        if not self.is_waiting_for_input and not self._prompt_row:
            return max(1, self.visible_rows)
        return max(1, self.visible_rows - self.prompt_rows)

    def _window_offset(self, rows: int) -> int:
        """Effective offset for a window of `rows` history lines."""
        return min(self.scroll_offset, max(0, len(self.history) - rows))

    def visible_line_texts(self, rows: int | None = None) -> list[str]:
        """The history lines the current viewport shows for `rows` rows."""
        budget = self.visible_rows if rows is None else max(1, rows)
        end = len(self.history) - self._window_offset(budget)
        return list(self.history[max(0, end - budget):end])

    def scroll_up(self, lines: int = 1) -> bool:
        """Show older history lines. True when the viewport moved.

        The cap counts the effective history rows shown while a prompt is
        waiting (visible_rows - 1: the last row is the prompt line) so the
        single oldest line stays reachable in the vendor-menu scenario.
        """
        cap = max(0, len(self.history) - self._history_rows())
        target = min(self.scroll_offset + max(1, lines), cap)
        if target == self.scroll_offset:
            return False
        self.scroll_offset = target
        return True

    def scroll_down(self, lines: int = 1) -> bool:
        """Move toward the newest lines. True when the viewport moved."""
        target = max(0, self.scroll_offset - max(1, lines))
        if target == self.scroll_offset:
            return False
        self.scroll_offset = target
        return True

    def page_up(self) -> bool:
        """Scroll back a full viewport of rows."""
        return self.scroll_up(max(1, self.visible_rows))

    def page_down(self) -> bool:
        """Scroll forward a full viewport of rows."""
        return self.scroll_down(max(1, self.visible_rows))

    def handle_wheel(self, event: pygame.event.Event) -> bool:
        """Process a MOUSEWHEEL event (mouse wheel scrolls at any time)."""
        if event.type != pygame.MOUSEWHEEL:
            return False
        delta = int(getattr(event, "y", 0))
        if delta > 0:
            return self.scroll_up(delta)
        if delta < 0:
            return self.scroll_down(-delta)
        return False

    def handle_scroll_key(self, key: int) -> bool:
        """PageUp/PageDown scroll-back in every state; True = key consumed."""
        if key == pygame.K_PAGEUP:
            self.page_up()
            return True
        if key == pygame.K_PAGEDOWN:
            self.page_down()
            return True
        return False

    def scroll_indicator_text(self) -> str:
        """Corner indicator while the viewport is scrolled off the bottom."""
        return f"{self.SCROLL_MARK} {self.scroll_offset}" if self.scroll_offset > 0 else ""

    #: The indicator's triangle. The c64 face draws it; Barlow has no such
    #: glyph, so the TTF path draws a triangle in its place.
    SCROLL_MARK = "\u25b2"

    def prompt(
        self,
        query: str,
        callback: Callable[[str], None] | None = None,
        single_char: bool | None = None,
        on_cancel: Callable[[], None] | None = None,
        allow_empty: bool = True,
        tag: str | None = None,
        echo: bool = True,
        max_len: int | None = None,
    ) -> None:
        """Initiate an interactive prompt stream query (e.g. 'Direction?', 'Buy what?').
        ``echo`` off keeps the answered prompt out of the log; ``max_len``
        is the most characters the answer takes (more are not shown)."""
        self._echo = echo
        self._max_len = max_len
        self.is_waiting_for_input = True
        self.current_prompt = query
        self.prompt_tag = tag
        self.input_buffer = ""
        self._allow_empty = allow_empty
        self._callback = callback
        self._on_cancel = on_cancel
        # A newly opened prompt is always answered from the bottom-most view
        # (arrival pinning above stays unchanged).
        self._snap_to_bottom()

        if single_char is not None:
            self.single_char = single_char
        else:
            q_lower = query.lower()
            if any(term in q_lower for term in ("name", "yell", "other command", "phrase")):
                self.single_char = False
            elif (
                re.search(r"\([a-z0-9]-[a-z0-9]\)", q_lower)
                or re.search(r"\[[a-z0-9]\]", q_lower)
                or any(
                    term in q_lower
                    for term in (
                        "direction",
                        "dir",
                        "n,s,e,w",
                        "which member",
                        "member #",
                        "choice",
                        "sex",
                        "race",
                        "class",
                        "w/c",
                        "y/n",
                    )
                )
            ):
                self.single_char = True
            else:
                self.single_char = False

    def handle_char(self, char: str) -> bool:
        """Process a single character input into the active prompt buffer."""
        if not self.is_waiting_for_input:
            return False

        if char == "\b":
            return self.handle_backspace()
        if char in ("\r", "\n"):
            self.handle_enter()
            return True

        if char.isprintable():
            # Consumed prompt keys always answer against the bottom-most view
            self._snap_to_bottom()
            if getattr(self, "_max_len", None) and len(self.input_buffer) >= self._max_len:
                return True  # full: the key is taken and not shown
            self.input_buffer += char
            if self.single_char:
                self.handle_enter()
            return True

        return False

    def handle_backspace(self) -> bool:
        """Remove the trailing character from the active input buffer."""
        if not self.is_waiting_for_input:
            return False

        if self.input_buffer:
            self._snap_to_bottom()
            self.input_buffer = self.input_buffer[:-1]
            return True
        return False

    def handle_enter(self) -> None:
        """Commit the current input buffer, add to history, and fire callback."""
        if not self.is_waiting_for_input:
            return
        if not self._allow_empty and not self.input_buffer.strip():
            return

        val = self.input_buffer
        prompt_str = self.current_prompt
        cb = self._callback

        # Reset prompt state first so subsequent prompts inside callback are preserved
        self.is_waiting_for_input = False
        self.current_prompt = ""
        self.prompt_tag = None
        self.input_buffer = ""
        self.single_char = False
        self._allow_empty = True
        self._callback = None
        self._on_cancel = None
        self._snap_to_bottom()

        # Add the completed prompt + input line to message log
        if prompt_str and self._echo:
            if val:
                self.add_message(f"{prompt_str} {val}")
            else:
                self.add_message(prompt_str)

        # Trigger callback with captured input
        if cb is not None:
            cb(val)
        self._settled()

    def handle_escape(self) -> None:
        """Cancel the active prompt without executing the input callback."""
        if not self.is_waiting_for_input:
            return

        cancel_cb = self._on_cancel
        self.is_waiting_for_input = False
        self.current_prompt = ""
        self.prompt_tag = None
        self.input_buffer = ""
        self.single_char = False
        self._allow_empty = True
        self._callback = None
        self._on_cancel = None
        self._snap_to_bottom()
        if cancel_cb is not None:
            cancel_cb()
        self._settled()

    def _settled(self) -> None:
        """A prompt closed and no other opened: tell the screen
        (``on_settled``), whose command's questions are over."""
        if self.on_settled is not None and not self.is_waiting_for_input:
            self.on_settled()

    def submit_input(self, text: str) -> None:
        """Programmatically submit input text for the active prompt."""
        self.input_buffer = text
        self.handle_enter()

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Process a Pygame KEYDOWN/MOUSEWHEEL event for prompt input.

        Scroll keys (mouse wheel, PageUp/PageDown) work in every state; arrow
        keys scroll only while the waiting prompt cannot consume them. Any
        key consumed by the prompt returns the view to the bottom first.
        """
        # Mouse wheel scrolls history in any state (module docstring ruling)
        if self.handle_wheel(event):
            return True

        if event.type != pygame.KEYDOWN:
            return False

        # PageUp/PageDown always scroll-back, with or without an active prompt
        if event.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            return self.handle_scroll_key(event.key)

        if not self.is_waiting_for_input:
            return False

        # Direction prompt shortcut: arrow keys and keypad auto-commit direction
        is_direction_prompt = any(
            k in self.current_prompt.lower()
            # The C64 direction prompts: DIRECT-, DIR-, Attack-, Look-.
            # ("Unlock- WHOSE KEY-" asks for a member, not a direction.)
            for k in ("dir", "n,s,e,w", "where", "attack-", "look-")
        )
        if is_direction_prompt:
            if event.key in (pygame.K_UP, pygame.K_KP8):
                self.submit_input("NORTH")
                return True
            if event.key in (pygame.K_DOWN, pygame.K_KP2):
                self.submit_input("SOUTH")
                return True
            if event.key in (pygame.K_LEFT, pygame.K_KP4):
                self.submit_input("WEST")
                return True
            if event.key in (pygame.K_RIGHT, pygame.K_KP6):
                self.submit_input("EAST")
                return True
        elif event.key in (pygame.K_UP, pygame.K_DOWN):
            # The waiting prompt cannot consume the up/down arrows (it is a
            # single-letter/phrase vendor-style prompt), so they scroll.
            return self.scroll_up(1) if event.key == pygame.K_UP else self.scroll_down(1)

        # Consumed prompt keys (escape/enter/backspace/characters) each return
        # the viewport to the bottom inside their own handlers below, so an
        # answer is never given against a scrolled-away view.

        if event.key == pygame.K_ESCAPE:
            self.handle_escape()
            return True

        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.handle_enter()
            return True
        if event.key == pygame.K_BACKSPACE:
            self.handle_backspace()
            return True

        u = getattr(event, "unicode", "")
        if u and u.isprintable():
            self.handle_char(u)
            return True

        return False

    def clear(self) -> None:
        """Clear visible lines and active prompt."""
        self.lines.clear()
        self.history.clear()
        self._snap_to_bottom()
        self._on_cancel = None
        self.handle_escape()

    def render(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect | tuple[int, int, int, int] | None = None,
        font: pygame.font.Font | None = None,
        text_color: tuple[int, int, int] = EGA_WHITE,
        prompt_color: tuple[int, int, int] = EGA_YELLOW,
        bg_color: tuple[int, int, int] | None = EGA_BLACK,
        draw_border: bool = True,
        ready: bool | None = None,
    ) -> None:
        """Render scrolling message lines and active prompt to pygame surface.

        ``ready`` (the game screens): whether a command is waited for. The
        last row is then the prompt's alone: the triangle and the cursor
        while one is, empty while the game is busy, so no line moves as it
        comes and goes. None: no command prompt here."""
        self._prompt_row = ready is not None
        if ready:
            self._command = False  # what the last command had to say is said
        w, h = surface.get_width(), surface.get_height()
        if rect is None:
            if w <= 320:
                target_rect = pygame.Rect(0, 150, 176, h - 150)
            else:
                scale = w / 320.0
                target_rect = pygame.Rect(
                    0,
                    int(150 * scale),
                    int(176 * scale),
                    h - int(150 * scale),
                )
        else:
            target_rect = pygame.Rect(rect)

        if bg_color is not None:
            surface.fill(bg_color, target_rect)

        if draw_border:
            pygame.draw.rect(surface, EGA_DARK_GRAY, target_rect, width=1)

        if self.c64 and font is None and self._font is None:
            self._render_c64(surface, target_rect, text_color, prompt_color, bool(ready))
            return

        f = font or self._font
        if f is None:
            self.font_size = self._pick_font_size(target_rect.height)
            if target_rect.height >= 150 and target_rect.width < self.NARROW:
                # A pane as wide as the wrapped lines: the size they were measured at.
                self.font_size = min(self.font_size, self.WRAP_FONT_SIZE)
            f = get_hud_font(size=self.font_size)

        line_height = max(8, f.get_linesize())
        max_renderable = max(1, (target_rect.height - 4) // line_height)
        self.visible_rows = max_renderable

        # Viewport window over the full history (scroll-back ruling: offset 0
        # shows the newest lines; offset N ends N lines above the newest;
        # while waiting the prompt keeps the last row pinned).
        # The prompt wraps like the log's lines (a long typed answer ran on
        # over the party panel), its cursor, a solid block, with it.
        margin = self._margin(target_rect.width)
        cursor_w = max(3, f.size("0")[0])
        prompt: list[str] = [""] if self._prompt_row else []
        if self.is_waiting_for_input:
            limit = min(target_rect.width - margin - 2, self.WRAP_PX) if margin > 4 else target_rect.width - 8
            prompt = self._wrap_words(
                f"{self.current_prompt} {self.input_buffer}",
                lambda t: f.size(t)[0] + cursor_w <= limit,
            )
            prompt = prompt[-max(1, max_renderable - 1):]  # a history row stays
        self.prompt_rows = max(1, len(prompt))
        rows_hist = max(1, max_renderable - len(prompt))
        visible_history = self.visible_line_texts(rows_hist)

        lines_to_draw: list[tuple[str, tuple[int, int, int]]] = [
            (line, text_color) for line in visible_history
        ]
        lines_to_draw += [(line, prompt_color) for line in prompt]

        # Nothing is drawn outside the panel (one word wider than a row).
        old_clip = surface.get_clip()
        surface.set_clip(target_rect.clip(old_clip))
        draw_x = target_rect.x + margin
        draw_y = target_rect.y + 2
        for idx, (text, col) in enumerate(lines_to_draw):
            line_surf = drawn(f, text, col)
            surface.blit(line_surf, (draw_x, draw_y + idx * line_height))
        if self.is_waiting_for_input or ready:
            last = lines_to_draw[-1][0]
            cap = f.get_ascent() * 3 // 4
            top = draw_y + (len(lines_to_draw) - 1) * line_height + f.get_ascent() - cap
            surface.fill(prompt_color, (draw_x + f.size(last)[0], top, cursor_w, cap + 1))
        self._draw_marks(surface, target_rect, lines_to_draw, len(prompt), line_height,
                         f.get_ascent() * 5 // 8, prompt_color, bool(ready))

        if self.scroll_offset > 0:
            # Barlow has no triangle glyph: one is drawn beside the count.
            ind_surf = f.render(str(self.scroll_offset), True, EGA_YELLOW)
            ix = target_rect.right - ind_surf.get_width() - 3
            surface.blit(ind_surf, (ix, target_rect.y + 2))
            size = max(6, ind_surf.get_height() // 2)
            top = target_rect.y + 2 + (ind_surf.get_height() - size) // 2
            left = ix - size - 4
            pygame.draw.polygon(
                surface, EGA_YELLOW,
                [(left + size // 2, top), (left, top + size), (left + size, top + size)],
            )
        surface.set_clip(old_clip)

    @classmethod
    def _margin(cls, width: int) -> int:
        """The text's left margin: room for the triangle where the pane is
        a game screen's, else the plain four pixels."""
        return cls.GUTTER if width >= cls.WRAP_PX else 4

    def _draw_marks(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        lines: list[tuple[str, tuple[int, int, int]]],
        prompt_rows: int,
        line_height: int,
        centre: int,
        colour: tuple[int, int, int],
        ready: bool,
    ) -> None:
        """The prompt's solid triangle (the C64's glyph $1D) in the margin:
        bright where a command is waited for or being completed, dim beside
        each command given. ``centre``: its middle below a row's top."""
        if self._margin(rect.width) < self.GUTTER:
            return
        half = 5
        first = len(lines) - prompt_rows
        live = ready or (self.is_waiting_for_input and self._command)
        for idx, (text, _) in enumerate(lines):
            if idx < first and isinstance(text, Command):
                shade = tuple(c * 9 // 20 for c in colour)
            elif idx == first and live:
                shade = colour
            else:
                continue
            x, y = rect.x + 4, rect.y + 2 + idx * line_height + centre
            pygame.draw.polygon(surface, shade, [(x, y - half), (x + half + 1, y), (x, y + half)])

    @classmethod
    def c64_scale(cls, width: int) -> int:
        """The c64 face's whole-pixel scale: the largest that fits
        ``C64_SIZE_COLS`` characters in ``width`` less the 4px margins, or
        ``C64_COLS`` in a pane only that wide."""
        cols = cls.C64_SIZE_COLS if width >= cls.NARROW else cls.C64_COLS
        return max(1, (width - 8) // (cols * 8))

    def _render_c64(
        self,
        surface: pygame.Surface,
        target_rect: pygame.Rect,
        text_color: tuple[int, int, int],
        prompt_color: tuple[int, int, int],
        ready: bool,
    ) -> None:
        """The log in the C64 original's 8x8 font (module docstring)."""
        from py_exodus.ui.pixel_font import c64_font

        face = c64_font()
        scale = self.c64_scale(target_rect.width)
        line_height = 9 * scale  # 8 rows and one blank font pixel
        self.visible_rows = max(1, (target_rect.height - 4) // line_height)
        prompt: list[str] = ["\u2588" if ready else ""] if self._prompt_row else []
        if self.is_waiting_for_input:
            # The C64's block cursor.
            prompt = self._wrap_c64(f"{self.current_prompt} {self.input_buffer}\u2588")
            # The prompt keeps at least one history row above it.
            prompt = prompt[-max(1, self.visible_rows - 1):]
        self.prompt_rows = max(1, len(prompt))
        rows_hist = self._history_rows()
        # Lines logged in the other font, before Settings changed it, are
        # wider than the C64's columns.
        shown = [
            row for line in self.visible_line_texts(rows_hist)
            for row in ([line] if len(line) <= self.C64_COLS else self._wrap_c64(line))
        ]
        lines = [(line, text_color) for line in shown[-rows_hist:]]
        lines += [(line, prompt_color) for line in prompt]
        x, y = target_rect.x + self._margin(target_rect.width), target_rect.y + 2
        for idx, (text, col) in enumerate(lines):
            surface.blit(face.render(text, col, scale), (x, y + idx * line_height))
        self._draw_marks(surface, target_rect, lines, len(prompt), line_height, 4 * scale, prompt_color, ready)
        indicator = self.scroll_indicator_text()
        if indicator:
            ind = face.render(indicator, EGA_YELLOW, scale)
            surface.blit(ind, (target_rect.right - ind.get_width() - 3, target_rect.y + 2))

    # The log shows at least three rows, in the largest size that fits them
    # (user 2026-11-22: the old 5-row, size-13 log was too small to read).
    _MIN_FONT_SIZE = 10
    _MIN_ROWS = 3
    #: Rows of the 960x720 panel (528x192): the longest messages read
    #: together (the whirlpool's three, a Ready list and its answer, a
    #: spell's name and kills) fit without scrolling.
    TALL_ROWS = 8
    _FONT_SIZE_LADDER = (20, 18, 16, 14, 12, 10)

    @classmethod
    def _pick_font_size(cls, height: int) -> int:
        """Largest font size that still fits three rows in the rect (rows
        measured with each size's real ``get_linesize()`` against the height
        minus 2px padding on each edge); size 10 when nothing fits three."""
        usable = max(1, height - 4)
        # The tall 960x720 panel: the largest size that still gives it the
        # rows the longest messages need (TALL_ROWS), else the 3-row rule.
        if height >= 150:
            for size in cls._FONT_SIZE_LADDER:
                if usable // max(1, get_hud_font(size=size).get_linesize()) >= cls.TALL_ROWS:
                    return size
        for size in cls._FONT_SIZE_LADDER:
            if usable // max(1, get_hud_font(size=size).get_linesize()) >= cls._MIN_ROWS:
                return size
        return cls._MIN_FONT_SIZE
