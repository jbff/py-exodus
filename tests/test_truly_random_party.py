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


def test_random_stats_come_up_evenly():
    """Every valid set of four is as likely as any other (user,
    2026-12-08): an even split (12, 13, 12, 13) no rarer than a lopsided
    one, and no stat favoured by its place in the order."""
    rng = random.Random(1)
    n = 200_000
    counts: dict[tuple[int, int, int, int], int] = {}
    sums = [0, 0, 0, 0]
    for _ in range(n):
        st = gen.random_stats(rng)
        counts[st] = counts.get(st, 0) + 1
        for k, v in enumerate(st):
            sums[k] += v
    # 5,456 ways to share 30 over four stats, less the 4 x 220 that give
    # one stat more than 20.
    assert len(counts) == 4576
    mean = n / 4576
    assert min(counts.values()) > mean * 0.5 and max(counts.values()) < mean * 1.6
    assert all(abs(total / n - 12.5) < 0.1 for total in sums)


def test_truly_random_parties_pass_creation_rules():
    for seed in range(200):
        party = gen.generate_truly_random_party(random.Random(seed))
        assert len(party) == 4
        assert [c.roster_slot for c in party] == [1, 2, 3, 4]
        for c in party:
            ok, err = Character.validate_creation(c.race, c.profession, c.str, c.dex, c.int, c.wis)
            assert ok, err


def test_a_batch_deals_again_until_someone_can_heal():
    """User 2026-12-15: a party with nobody to cast Sanctu measures the deal."""
    kept = redealt = 0
    for seed in range(60):
        first = gen.generate_truly_random_party(random.Random(seed))
        party = gen.generate_truly_random_party_with_healer(random.Random(seed))
        assert any(gen.can_cast_sanctu(c) for c in party)
        if any(gen.can_cast_sanctu(c) for c in first):
            kept += 1
            assert [(c.name, c.profession) for c in party] == [(c.name, c.profession) for c in first]
        else:
            redealt += 1
    assert kept and redealt
