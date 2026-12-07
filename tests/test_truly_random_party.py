"""party_gen's truly random parties: unconstrained but rule-valid."""
import random

from py_exodus.autoplay import party_gen as gen
from py_exodus.entities.character import Character


def test_random_stats_always_valid_and_varied():
    seen = set()
    for seed in range(500):
        s, d, i, w = gen.random_stats(random.Random(seed))
        assert s + d + i + w == 50
        assert all(5 <= v <= 25 for v in (s, d, i, w))
        seen.add((s, d, i, w))
    assert len(seen) > 100  # genuinely random, not a fixed table


def test_truly_random_parties_pass_creation_rules():
    for seed in range(200):
        party = gen.generate_truly_random_party(random.Random(seed))
        assert len(party) == 4
        assert [c.roster_slot for c in party] == [1, 2, 3, 4]
        for c in party:
            ok, err = Character.validate_creation(c.race, c.profession, c.str, c.dex, c.int, c.wis)
            assert ok, err
