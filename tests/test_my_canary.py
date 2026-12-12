"""B1 — test tự viết cho StickyRouter (canary giữ nguyên bundle theo session).

Các test này phải FAIL nếu `assign` "bốc thăm lại" theo tỉ lệ hiện tại ở mỗi lượt thay vì nhớ cohort.
"""

from lab.canary import StickyRouter

SESSIONS = [f"TICKET-{i:04d}" for i in range(400)]


def _first_with_bucket(router, predicate):
    return next(s for s in SESSIONS if predicate(router.bucket(s)))


def test_open_session_keeps_stable_when_percent_ramps_up():
    """Ticket mở lúc canary 5% và rơi vào stable, sau khi tăng 5% -> 25% -> 50% vẫn phải ở stable.

    Router bốc thăm lại mỗi lượt sẽ chuyển session có bucket trong [5, 50) sang canary giữa hội thoại.
    """
    r = StickyRouter()
    r.set_percent(5)
    sid = _first_with_bucket(r, lambda b: 5 <= b < 25)
    assert r.assign(sid) == "stable"
    for pct in (25, 50):
        r.set_percent(pct)
        assert r.assign(sid) == "stable", f"session đổi bundle giữa chừng khi tăng lên {pct}%"
    # Session MỚI có cùng vùng bucket thì đi canary theo tỉ lệ mới.
    new_sid = next(s for s in SESSIONS if s != sid and 5 <= r.bucket(s) < 50 and s not in r.assignments)
    assert r.assign(new_sid) == "canary"


def test_canary_session_keeps_canary_when_percent_ramps_down_and_after_abort():
    """Session đã ở canary không bị đá về stable khi giảm tỉ lệ hay khi abort — chỉ drain có kiểm soát."""
    r = StickyRouter()
    r.set_percent(50)
    sid = _first_with_bucket(r, lambda b: b < 50)
    assert r.assign(sid) == "canary"
    r.set_percent(5 if r.bucket(sid) >= 5 else 0)
    assert r.assign(sid) == "canary"
    drained = r.abort()
    assert sid in drained
    assert r.assign(sid) == "canary"


def test_abort_routes_new_sessions_to_stable_and_returns_sorted_canary_sessions():
    r = StickyRouter()
    r.set_percent(50)
    cohorts = {s: r.assign(s) for s in SESSIONS[:60]}
    canary = sorted(s for s, c in cohorts.items() if c == "canary")
    assert canary, "với 50% phải có session canary"
    assert r.abort() == canary
    assert r.aborted and r.canary_percent == 0
    # Sau abort, mọi session MỚI đều về stable, kể cả bucket rất nhỏ.
    fresh = [s for s in SESSIONS[60:] if r.bucket(s) < 50]
    assert fresh and all(r.assign(s) == "stable" for s in fresh)


def test_end_session_releases_assignment_and_is_not_drained():
    r = StickyRouter()
    r.set_percent(100)
    sid = SESSIONS[0]
    assert r.assign(sid) == "canary"
    r.end_session(sid)
    assert sid not in r.assignments
    assert sid not in r.abort()
    assert r.assign(sid) == "stable"  # ticket mở lại sau abort là session mới -> stable


def test_assignment_is_deterministic_per_session_and_tracks_percent():
    r1, r2 = StickyRouter(), StickyRouter()
    r1.set_percent(25)
    r2.set_percent(25)
    assert [r1.assign(s) for s in SESSIONS] == [r2.assign(s) for s in SESSIONS]
    share = sum(r1.assignments[s] == "canary" for s in SESSIONS) / len(SESSIONS)
    assert 0.15 <= share <= 0.35
