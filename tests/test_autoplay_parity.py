"""End-to-end seed-for-seed parity tests (ClassicPolicy vs GeneralPolicy)
and random-party smoke tests via autoplay.batch."""
import gzip
import json

from py_exodus.autoplay import batch


def _read_trace(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def test_standard_party_seed_parity_classic_vs_general(tmp_path):
    """On the canonical Thief/Fighter/Cleric/Wizard party, ClassicPolicy and
    GeneralPolicy must produce identical outcomes, step counts, and traces."""
    d_cls = tmp_path / "classic"
    d_gen = tmp_path / "general"
    d_cls.mkdir()
    d_gen.mkdir()

    res_cls = batch.run_seed(seed=0, out_dir=d_cls, max_steps=1000, policy="classic")
    res_gen = batch.run_seed(seed=0, out_dir=d_gen, max_steps=1000, policy="general")

    assert res_cls["outcome"] == res_gen["outcome"]
    assert res_cls["lv"] == res_gen["lv"]
    assert res_cls["gold"] == res_gen["gold"]
    assert res_cls["living"] == res_gen["living"]

    tr_cls = _read_trace(d_cls / "trace_0.jsonl.gz")
    tr_gen = _read_trace(d_gen / "trace_0.jsonl.gz")
    assert len(tr_cls) == len(tr_gen)
    # Strip wall-clock timestamps if present, compare every gameplay/decision field.
    def _norm(ev):
        return {k: v for k, v in ev.items() if k not in ("t", "wall_s", "elapsed", "wall", "when")}

    assert [_norm(e) for e in tr_cls] == [_norm(e) for e in tr_gen]


def test_general_policy_random_party_batch_smoke(tmp_path):
    out = tmp_path / "rand"
    out.mkdir()
    res = batch.run_seed(
        seed=7, out_dir=out, max_steps=400, policy="general", random_party=True
    )
    assert any(res["outcome"].startswith(p) for p in ("WON@", "WIPED@", "STEP_CAP@"))
    assert not res["outcome"].startswith("CRASHED@")
