"""Pipeline → credit-history feature rebuild (v2 9.4b, D-046) on CreditRiskDW_test.
A successful run rebuilds every feature set once; a failed build is mailed but never undoes the load."""
import pytest

from src.history import features
from src.pipeline import __main__ as cli
from src.pipeline import notify
from tests.conftest import make_rows
from tests.test_history_views import _ready
from tests.test_pipeline_db import _inbox_file, db  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not _ready(), reason="run sql 025–033 on the test DB")


def _builds(cur, since: int):
    return cur.execute("SELECT feature_set, status, triggered_by, rows_customers FROM ops.feature_build "
                       "WHERE feature_build_id > ? ORDER BY feature_build_id", since).fetchall()


def _last_id(cur) -> int:
    return cur.execute("SELECT ISNULL(MAX(feature_build_id), 0) FROM ops.feature_build").fetchone()[0]


def test_run_rebuilds_features_once(db, small_limits):
    start = _last_id(db)
    _inbox_file(small_limits, make_rows(100, 1, "2026-01"), "applications_2026_01.csv")
    _inbox_file(small_limits, make_rows(100, 101, "2026-02"), "applications_2026_02.csv")
    assert cli.run() == 0
    rows = _builds(db, start)
    assert [r.feature_set for r in rows] == list(features.FEATURE_SETS)          # once per set, not per file
    assert all(r.status == "SUCCESS" and r.triggered_by == "pipeline:run" and r.rows_customers == 200 for r in rows)
    status = dict(db.execute("SELECT feature_set, is_current FROM ai.vw_feature_build_status").fetchall())
    assert set(status.values()) == {"Yes"}


def test_failed_build_alerts_but_keeps_load(db, small_limits, monkeypatch):
    mails = []
    monkeypatch.setattr(notify, "send_safe", lambda subject, body, *a, **k: mails.append(subject) or True)
    monkeypatch.setattr(features, "FEATURE_SETS", {"bureau": "analytics.usp_does_not_exist"})
    _inbox_file(small_limits, make_rows(100, 1, "2026-01"))
    assert cli.run() == 0                                   # the load itself succeeded
    assert db.execute("SELECT COUNT(*) FROM analytics.fact_application").fetchone()[0] == 100
    last = db.execute("SELECT last_status, is_current FROM ai.vw_feature_build_status "
                      "WHERE feature_set = 'bureau'").fetchone()
    assert tuple(last) == ("FAILED", "No")
    assert mails == ["WARNING: feature build failed (bureau)"]


def test_empty_inbox_builds_nothing(db, small_limits):
    start = _last_id(db)
    (small_limits / "inbox").mkdir(exist_ok=True)
    assert cli.run() == 0
    assert _builds(db, start) == []


def test_rollback_makes_features_not_current(db, small_limits):
    """After a load is rolled back the fact table shrinks; the feature status must say so until the next build."""
    _inbox_file(small_limits, make_rows(100, 1, "2026-01"), "applications_2026_01.csv")
    _inbox_file(small_limits, make_rows(100, 101, "2026-02"), "applications_2026_02.csv")
    assert cli.run() == 0
    load_id = db.execute("SELECT MAX(load_id) FROM ops.load_file WHERE status = 'SUCCESS'").fetchone()[0]
    db.execute("EXEC ops.usp_rollback_load @load_id = ?", load_id).fetchall()
    status = dict(db.execute("SELECT feature_set, is_current FROM ai.vw_feature_build_status").fetchall())
    assert set(status.values()) == {"No"}
    # the rolled-back applications disappear from the history views (they join the fact table)
    assert db.execute("SELECT COUNT(*) FROM analytics.vw_pbi_customer_history").fetchone()[0] == 100
    assert cli.refresh_features("pytest") and \
        set(dict(db.execute("SELECT feature_set, is_current FROM ai.vw_feature_build_status").fetchall()).values()) == {"Yes"}
