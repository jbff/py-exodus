"""The moons' rule, in one place: the game and the hands both read it.

The party record holds a celestial phase 0..23 and a count of the Sosaria
turns. The phase goes up by one every fourth turn (LairWare MoonGateUpdate).
Trammel is the slow moon, ``phase // 3``, and Felucca the fast one,
``phase % 8``; both run 0..7, new moon to the last waning crescent.

A gate stands at the site whose number is Trammel's, and a party that is on
it at the end of a turn is carried to the site whose number is Felucca's;
when the two are equal it goes nowhere (``gate``).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import TypeVar

from py_exodus.constants import MOON_FACES

PHASES = 24  # one round of both moons
TURNS_PER_PHASE = 4  # Sosaria turns
CYCLE = PHASES * TURNS_PER_PHASE  # turns in a round: 96

Site = TypeVar("Site")


def phases(celestial: int) -> tuple[int, int]:
    """Trammel and Felucca (0-7) from the celestial phase."""
    return (min(MOON_FACES - 1, celestial // (PHASES // MOON_FACES)), celestial % MOON_FACES)


def celestial(trammel: int, felucca: int) -> int | None:
    """The phase the two moons show, which is the only one that shows them;
    None for a pair that is never shown. What the moons leave unknown is the
    count within the phase, 0 to 3 turns (``phase_after``)."""
    for p in range(PHASES):
        if phases(p) == (trammel, felucca):
            return p
    return None


def step(celestial: int, turns: int) -> tuple[int, int]:
    """One Sosaria turn that moves the moons: the new phase and turn count."""
    turns += 1
    if turns % TURNS_PER_PHASE == 0:
        celestial = (celestial + 1) % PHASES
    return celestial, turns


def phase_after(celestial: int, count: int, turns: int) -> int:
    """The phase after ``turns`` turns of the moons, when ``count`` turns of
    the party's count (taken mod 4) have gone since the phase last changed."""
    return (celestial + (count % TURNS_PER_PHASE + turns) // TURNS_PER_PHASE) % PHASES


def gate(sites: Mapping[int, Site], celestial: int) -> tuple[Site, Site] | None:
    """The gate that stands at this phase and where it leads, from the sites
    by number; None when the moons are alike (it leads to itself) or when the
    table has no such site."""
    return gate_of(sites, *phases(celestial))


def gate_of(sites: Mapping[int, Site], trammel: int, felucca: int) -> tuple[Site, Site] | None:
    """The same, from the two moons as they stand."""
    if trammel == felucca or trammel not in sites or felucca not in sites:
        return None
    return sites[trammel], sites[felucca]
