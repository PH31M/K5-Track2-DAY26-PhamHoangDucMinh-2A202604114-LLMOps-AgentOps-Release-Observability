"""Test tự viết cho các trường hợp biên của digest (CP2), gate (CP3), release (CP4) và drift (B2)."""

import json

import pytest

from lab.bundle import compute_digest
from lab.drift import psi
from lab.gate import QUALITY_CHECKS, decide

BUNDLE = {"name": "x", "description": "d", "commit_message": "c", "model": "logix-mini",
          "params": {"temperature": 0.2, "max_tokens": 256}, "prompt": "Trả về JSON",
          "tools": [{"name": "lookup_order", "parameters": {"order_id": "string"}}]}


# ---------- CP2: digest ----------
def test_digest_independent_of_key_order_including_nested():
    reordered = {"tools": BUNDLE["tools"], "prompt": BUNDLE["prompt"],
                 "params": {"max_tokens": 256, "temperature": 0.2}, "model": "logix-mini"}
    assert compute_digest(reordered) == compute_digest(BUNDLE)


@pytest.mark.parametrize("field", ["name", "description", "commit_message", "owner"])
def test_digest_ignores_descriptive_fields(field):
    assert compute_digest({**BUNDLE, field: "giá trị khác"}) == compute_digest(BUNDLE)


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(model="logix-pro"),
    lambda d: d["params"].update(max_tokens=40),
    lambda d: d.update(prompt=d["prompt"] + " "),
    lambda d: d["tools"][0]["parameters"].update(orderId=d["tools"][0]["parameters"].pop("order_id")),
])
def test_digest_changes_with_any_pinned_field(mutate):
    other = json.loads(json.dumps(BUNDLE))
    mutate(other)
    assert compute_digest(other) != compute_digest(BUNDLE)


# ---------- CP3: gate ----------
def test_gate_fails_small_drop_still_above_absolute_level(policy, metrics):
    """Tụt 3 điểm (0.80 -> 0.77) vẫn 'trông ổn' nhưng phải FAIL vì score_drop > 0.02."""
    g = decide(metrics(), metrics(score=0.77), policy)
    assert g["decision"] == "FAIL"
    failed = [c["name"] for c in g["checks"] if not c["ok"]]
    assert failed == ["score_drop"] and len(g["reasons"]) == 1


def test_gate_drop_exactly_at_threshold_passes(policy, metrics):
    assert decide(metrics(score=0.80), metrics(score=0.78), policy)["decision"] == "PASS"


def test_gate_reports_all_failed_checks(policy, metrics):
    g = decide(metrics(), metrics(json_valid_rate=0.5, tool_error_rate=0.5, score=0.5,
                                  p95_latency_ms=5000.0, cost_per_item_usd=0.001), policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"]] == list(QUALITY_CHECKS)
    assert not any(c["ok"] for c in g["checks"]) and len(g["reasons"]) == 5


@pytest.mark.parametrize("side,kw", [
    ("candidate", {"judge_coverage": 0.8}),
    ("baseline", {"n": 10}),
    ("candidate", {"score": None}),
    ("baseline", {"p95_latency_ms": 0.0}),
    ("baseline", {"cost_per_item_usd": 0.0}),
])
def test_gate_inconclusive_beats_fail(policy, metrics, side, kw):
    """Thiếu bằng chứng -> INCONCLUSIVE, kể cả khi candidate còn hỏng check khác (tool_error 50%)."""
    base, cand = metrics(), metrics(tool_error_rate=0.5)
    (base if side == "baseline" else cand).update(kw)
    g = decide(base, cand, policy)
    assert g["decision"] == "INCONCLUSIVE" and g["reasons"]


def test_gate_inconclusive_when_metric_key_missing(policy, metrics):
    cand = metrics()
    del cand["cost_per_item_usd"]
    g = decide(metrics(), cand, policy)
    assert g["decision"] == "INCONCLUSIVE"
    assert any("cost_per_item_usd" in r for r in g["reasons"])


# ---------- CP4: release ----------
class _Reg:
    def __init__(self):
        self.labels = {"production": 1}
        self.versions = {1: {"version": 1, "digest": "sha256:aaaa"}}

    def register(self, bundle):
        for e in self.versions.values():
            if e["digest"] == bundle.digest:
                return e
        v = max(self.versions) + 1
        self.versions[v] = {"version": v, "digest": bundle.digest}
        return self.versions[v]

    def set_label(self, version, label="production", reason=""):
        self.labels[label] = version
        return self.versions[version]

    def by_label(self, label="production"):
        return self.versions[self.labels[label]]


class _Bundle:
    digest = "sha256:bbbb"
    data = {}
    path = None


def _release(tmp_path, policy, decision, override=None):
    from lab.release import AUDIT_FIELDS, decide_and_record

    reg = _Reg()
    rec = decide_and_record(release_id="rel-x", gate_result={"decision": decision}, candidate=_Bundle(),
                            baseline_entry=reg.by_label(), registry=reg, audit_path=tmp_path / "a.jsonl",
                            policy=policy, dataset_version="ds-x", evidence={"gate": "g.json"}, actor="me",
                            override=override)
    assert set(AUDIT_FIELDS) <= set(rec)
    lines = (tmp_path / "a.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0]) == rec
    return reg, rec


def test_release_inconclusive_pauses(tmp_path, policy):
    reg, rec = _release(tmp_path, policy, "INCONCLUSIVE")
    assert rec["action"] == "paused" and reg.labels["production"] == 1
    assert rec["production_version_after"] == 1 and rec["candidate_version"] == 2 and rec["stage"] == "production"


def test_release_valid_override_promotes(tmp_path, policy):
    ov = {"name": "emergency-promotion-v1", "reason": "Sales ép", "ticket": "INC-1"}
    reg, rec = _release(tmp_path, policy, "FAIL", override=ov)
    assert rec["action"] == "override-promoted" and reg.labels["production"] == 2
    assert rec["override"] == ov and rec["production_version_after"] == 2


@pytest.mark.parametrize("ov", [
    {"name": "yolo", "reason": "gấp", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "   ", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "gấp"},
])
def test_release_invalid_override_writes_nothing(tmp_path, policy, ov):
    from lab.release import decide_and_record

    reg = _Reg()
    with pytest.raises(ValueError):
        decide_and_record(release_id="rel-x", gate_result={"decision": "FAIL"}, candidate=_Bundle(),
                          baseline_entry=reg.by_label(), registry=reg, audit_path=tmp_path / "a.jsonl",
                          policy=policy, dataset_version="ds-x", evidence={}, actor="me", override=ov)
    assert reg.labels["production"] == 1
    assert not (tmp_path / "a.jsonl").exists()


# ---------- B2: drift ----------
def test_psi_zero_for_identical_and_positive_for_shift():
    e = {"a": 0.5, "b": 0.3, "c": 0.2}
    assert psi(e, e) == pytest.approx(0.0)
    assert psi(e, {"a": 0.2, "b": 0.3, "c": 0.5}) > 0.2


def test_psi_handles_missing_categories_with_eps():
    value = psi({"a": 1.0}, {"a": 0.5, "b": 0.5})
    assert value > 0 and value == pytest.approx(psi({"a": 1.0, "b": 0.0}, {"a": 0.5, "b": 0.5}))
