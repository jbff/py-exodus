"""Christmas in Sosaria, in Ultima III's tiles.

    uv run python examples/christmas.py
    uv run python examples/christmas.py --c64     # in the Commodore 64's tiles

The Ranger walks the 11x11 board from the bottom up, one step for each eighth
note of Jingle Bells, and leaves the picture behind him. Then the children
come in and open their presents with APPAR UNEM.

Space: play it again. M: sound on or off. Esc: quit.
"""
from __future__ import annotations

import argparse
import sys
from array import array
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pygame  # noqa: E402

from py_exodus import sound_effects  # noqa: E402
from py_exodus.assets import AssetManager  # noqa: E402
from py_exodus.speaker import wav_bytes  # noqa: E402
from py_exodus.ui.pixel_font import c64_font  # noqa: E402

N, T, FPS = 11, 16, 30
EIGHTH = 0.15  # seconds: one step of the Ranger, one eighth note

# --- the picture: change it here ---------------------------------------------------

SCENE = """
#####*#####
#::##^##::#
#::#^r^#::#
###b^^^r###
##^^r^b^^##
#r^b^^^r^b#
,,,,,|,,,,,
,,$,$,$,$,,
,,,,,,,,,,,
,,,,,,,,,,,
r-N-O-E-L-b
""".split()
KEY = {"#": "floor", "^": "forest", "*": "energy_field", ":": "moongate", "|": "mountains", ",": "grass",
       "$": "chest", "r": "fire", "b": "magic", "-": "space", "N": "N", "O": "O", "E": "E", "L": "L"}
TWINKLE = {"fire": "magic", "magic": "fire"}

# who, the side they come in from, their present's column, and what is in it
CHILDREN = [("jester", -1, 4, "horse"), ("merchant", N, 6, "frigate"),
            ("fighter", -1, 2, "castle"), ("thief", N, 8, "dragon")]
GIFT_ROW = 7

# --- the tune: (note, eighths); 128 eighths, for 121 squares and a breath -----------

A_PART = "E2 E2 E4 E2 E2 E4 E2 G2 C3 D1 E8 F2 F2 F3 F1 F2 E2 E2 E1 E1 "
TUNE = (A_PART + "E2 D2 D2 E2 D4 G4 " + A_PART + "G2 G2 F2 D2 C8").split()
HZ = {"C": 523.25, "D": 587.33, "E": 659.26, "F": 698.46, "G": 783.99}


def jingle_bells() -> pygame.mixer.Sound:
    """The chorus as a PC speaker would play it: one square wave."""
    rate, _, channels = pygame.mixer.get_init()
    pcm = array("h")
    for note in TUNE:
        n = int(int(note[1:]) * EIGHTH * rate)
        gap = int(0.03 * rate)
        for i in range(n):
            level = 0 if i > n - gap else (1 if (i * HZ[note[0]] / rate) % 1 < 0.5 else -1)
            fade = 1 - 0.6 * i / n
            pcm.extend([int(3200 * level * fade)] * channels)
    return pygame.mixer.Sound(buffer=pcm.tobytes())


# --- the show ------------------------------------------------------------------------

class Show:
    def __init__(self, tileset: str = "ega") -> None:
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        tall = pygame.display.Info().current_h
        self.zoom = max(2, int(tall * 0.85) // (N * T))
        self.window = pygame.display.set_mode((N * T * self.zoom,) * 2)
        pygame.display.set_caption("Yuletide in Sosaria")
        self.art = AssetManager(ROOT / "assets", tileset=tileset)
        self.art.load_tiles()
        self.board = pygame.Surface((N * T, N * T))
        self.font = c64_font()
        self.time, self.sounds, self.muted = 0.0, {}, False
        if pygame.mixer.get_init():
            self.sounds = {name: pygame.mixer.Sound(file=BytesIO(wav_bytes(sound_effects.samples(name))))
                           for name in ("u3_walk", "u3_spell_b")}
            self.sounds["tune"] = jingle_bells()

    def play(self, name: str, volume: float = 0.5) -> None:
        if name in self.sounds and not self.muted:
            self.sounds[name].set_volume(volume)
            self.sounds[name].play()

    def script(self):
        """The story: each yield is a wait in seconds."""
        self.squares: dict[tuple[int, int], str] = {}
        self.people: dict[str, tuple[int, int]] = {}
        self.words, self.flash = None, False
        yield 0.8
        self.play("tune")
        for i, y in enumerate(reversed(range(N))):
            for x in range(N) if i % 2 == 0 else reversed(range(N)):
                self.people["ranger"] = (x, y)
                yield EIGHTH
                self.squares[x, y] = KEY[SCENE[y][x]]
        self.people.clear()  # off the board's edge; the picture is whole
        yield 7 * EIGHTH + 1.2

        for who, door, column, present in CHILDREN:
            step = 1 if column > door else -1
            for x in range(door + step, column + step, step):
                self.people[who] = (x, GIFT_ROW + 1)
                self.play("u3_walk", 0.4)
                yield 0.17
            yield 0.3
            self.words = ("APPAR UNEM", column)
            yield 0.7
            self.flash = True
            self.play("u3_spell_b")
            yield max(0.3, sound_effects.seconds("u3_spell_b"))
            self.flash = False
            self.squares[column, GIFT_ROW] = "fire"
            yield 0.2
            self.squares[column, GIFT_ROW] = present
            yield 0.9
            self.words = None
            yield 0.3

        yield 0.5
        self.play("tune")
        home = dict(self.people)
        for beat in range(32):  # a dance, to the whole chorus again
            for k, (who, (x, y)) in enumerate(home.items()):
                self.people[who] = (x, y + (beat + k) % 2)
            yield 4 * EIGHTH
        self.people.update(home)

    def draw(self) -> None:
        tick = int(self.time * 5)
        self.board.fill((0, 0, 0))
        for (x, y), name in self.squares.items():
            if y < GIFT_ROW - 1 or y == N - 1:  # the lights, not a present's burst
                if (tick // 3 + x) % 2:
                    name = TWINKLE.get(name, name)
            self.board.blit(self.art.get_tile_surface(name, tick), (x * T, y * T))
        for who, (x, y) in self.people.items():
            self.board.blit(self.art.get_tile_surface(who, tick // 2), (x * T, y * T))
        if self.flash:
            negative = pygame.Surface(self.board.get_size())
            negative.fill((255, 255, 255))
            negative.blit(self.board, (0, 0), special_flags=pygame.BLEND_RGB_SUB)
            self.board.blit(negative, (0, 0))
        if self.words:
            text, column = self.words
            w = self.font.width(text)
            box = pygame.Rect(0, 0, w + 6, 13)
            box.midtop = (column * T + T // 2, (GIFT_ROW + 2) * T + 1)
            box.clamp_ip(self.board.get_rect())
            pygame.draw.rect(self.board, (0, 0, 0), box)
            pygame.draw.rect(self.board, (255, 255, 255), box, 1)
            self.board.blit(self.font.render(text, (255, 255, 255)), (box.x + 3, box.y + 3))
        pygame.transform.scale(self.board, self.window.get_size(), self.window)

    def run(self) -> None:
        clock, story, wait = pygame.time.Clock(), self.script(), 0.0
        wait = next(story)
        while True:
            for e in pygame.event.get():
                key = e.key if e.type == pygame.KEYDOWN else None
                if e.type == pygame.QUIT or key in (pygame.K_ESCAPE, pygame.K_q):
                    return
                if key == pygame.K_m:
                    self.muted = not self.muted
                    if self.muted:
                        pygame.mixer.stop()
                if key == pygame.K_SPACE:
                    if pygame.mixer.get_init():
                        pygame.mixer.stop()
                    story = self.script()
                    wait = next(story)
            dt = clock.tick(FPS) / 1000
            self.time += dt
            wait -= dt
            while wait <= 0:  # at the end the picture stays, still twinkling
                wait += next(story, float("inf"))
            self.draw()
            pygame.display.flip()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Christmas in Sosaria, in Ultima III's tiles.")
    ap.add_argument("--c64", action="store_true", help="draw it in the Commodore 64's tiles")
    Show("c64" if ap.parse_args().c64 else "ega").run()
    pygame.quit()
