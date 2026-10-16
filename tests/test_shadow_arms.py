"""
@file test_shadow_arms.py
@brief Tests for the pre-registered shadow bracket arms (src/analysis/shadow_arms.py).
"""

from datetime import date, timedelta

import pytest

from src.database.models import Database
from src.analysis import shadow_arms as sa

A, B, C = [a.name for a in sa.ARMS]
START = date(2026, 6, 1)  # a Monday


@pytest.fixture
def db(tmp_path):
    d = Database(str(tmp_path / "t.db"))
    d.initialize()
    yield d
    d.close()


def _weekdays(n, start=START):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _seed_bars(db, ticker, closes, overrides=None, start=START):
    """closes: list of closes on consecutive weekdays; overrides: {index: dict(open,high,low,close)}"""
    overrides = overrides or {}
    bars = []
    for i, (d, c) in enumerate(zip(_weekdays(len(closes), start), closes)):
        b = dict(ticker=ticker, date=d.isoformat(), open=c, high=c * 1.001, low=c * 0.999,
                 close=c, volume=1)
        b.update(overrides.get(i, {}))
        bars.append(b)
    db.insert_price_bars(bars)
    return bars


def _seed_signal(db, ticker, day, conviction=50, stype='velocity_spike', clock='18:38:00'):
    db.connect().execute(
        "INSERT INTO signals (ticker, signal_type, conviction_score, price_at_signal, created_at) "
        "VALUES (?, ?, ?, 1.0, ?)", (ticker, stype, conviction, day.isoformat() + ' ' + clock))
    db.connect().commit()


def _rows(db, **where):
    sql = "SELECT * FROM shadow_arm_outcomes"
    if where:
        sql += " WHERE " + " AND ".join("%s = ?" % k for k in where)
    cur = db.connect().execute(sql, tuple(where.values()))
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _one(db, arm, ticker='XYZ'):
    rows = _rows(db, arm=arm, ticker=ticker)
    assert len(rows) == 1, rows
    return rows[0]


def _flat(n, px=100.0):
    return [px] * n


# ---------------------------------------------------------------- replay ----

def test_stop_levels_differ_by_arm(db):
    closes = _flat(40)
    # day 1 trades down to 84: through A's stop (90) and B's stop (85), not C's (80)
    _seed_bars(db, 'XYZ', closes, {1: dict(open=99, high=100, low=84, close=95)})
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    a, b, c = _one(db, A), _one(db, B), _one(db, C)
    assert (a['status'], a['exit_reason']) == ('closed', 'stop_loss')
    assert a['return_pct'] == pytest.approx(-10.0)
    assert (b['status'], b['exit_reason']) == ('closed', 'stop_loss')
    assert b['return_pct'] == pytest.approx(-15.0)
    assert c['status'] == 'closed' and c['exit_reason'] == 'time_limit'


def test_target_levels_differ_by_arm(db):
    _seed_bars(db, 'XYZ', _flat(40), {1: dict(open=101, high=125, low=100, close=110)})
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    assert _one(db, A)['exit_reason'] == 'take_profit'
    assert _one(db, A)['return_pct'] == pytest.approx(20.0)
    assert _one(db, B)['return_pct'] == pytest.approx(20.0)
    assert _one(db, C)['exit_reason'] != 'take_profit'      # +30% target not reached


def test_entry_is_anchor_bar_close_not_price_at_signal(db):
    # price_at_signal is 1.0 in _seed_signal; a baseline taken from it would give absurd returns
    # anchor bar opens at 40 and closes at 50: entry must be the CLOSE (the outcomes.py basis)
    _seed_bars(db, 'XYZ', _flat(40, 50.0), {0: dict(open=40.0, high=51.0, low=39.0, close=50.0)})
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    row = _one(db, A)
    assert row['entry_price'] == 50.0
    assert row['return_pct'] == pytest.approx(0.0)


def test_open_until_matured_then_resolves_without_duplicating_rows(db):
    _seed_bars(db, 'XYZ', _flat(5))
    _seed_bars(db, 'SPY', _flat(5, 400.0))
    _seed_signal(db, 'XYZ', START)
    counts = sa.sync_shadow_arms(db, 40)
    assert counts['open'] == 3 and counts['resolved'] == 0
    assert {r['status'] for r in _rows(db)} == {'open'}
    _seed_bars(db, 'XYZ', _flat(40))
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    sa.sync_shadow_arms(db, 40)
    rows = _rows(db)
    assert len(rows) == 3
    assert {r['status'] for r in rows} == {'closed'}


def test_closed_rows_are_final(db):
    _seed_bars(db, 'XYZ', _flat(40))
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    before = _rows(db)
    counts = sa.sync_shadow_arms(db, 40)
    assert counts == {'new': 0, 'resolved': 0, 'open': 0, 'excluded_split': 0, 'no_bars': 0}
    assert _rows(db) == before


def test_split_window_is_excluded_not_scored(db):
    closes = _flat(40)
    closes[3:] = [45.0] * (len(closes) - 3)      # 100 -> 45 overnight: split-like
    _seed_bars(db, 'XYZ', closes)
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    assert {r['status'] for r in _rows(db)} == {'excluded_split'}
    assert all(r['return_pct'] is None for r in _rows(db))


def test_duplicate_ticker_day_counts_once_and_low_conviction_is_skipped(db):
    _seed_bars(db, 'XYZ', _flat(40))
    _seed_bars(db, 'LOW', _flat(40))
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START, conviction=50)
    _seed_signal(db, 'XYZ', START, conviction=70, stype='insider_cluster', clock='21:05:00')
    _seed_signal(db, 'LOW', START, conviction=30)
    sa.sync_shadow_arms(db, 40)
    assert len(_rows(db, ticker='XYZ')) == 3
    assert _rows(db, ticker='LOW') == []


def test_signal_without_bars_is_counted_not_dropped_silently(db):
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'GHOST', START)
    counts = sa.sync_shadow_arms(db, 40)
    assert counts['no_bars'] == 1 and _rows(db) == []


# ----------------------------------------------------------------- guards ----

def test_missing_benchmark_fails_loudly(db):
    _seed_bars(db, 'XYZ', _flat(40))
    _seed_signal(db, 'XYZ', START)
    with pytest.raises(sa.ShadowArmError, match='SPY'):
        sa.sync_shadow_arms(db, 40)


def test_arm_parameter_drift_is_refused(db, monkeypatch):
    _seed_bars(db, 'XYZ', _flat(40))
    _seed_bars(db, 'SPY', _flat(40, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    drifted = (sa.Arm(A, -12.0, 20.0, 30),) + sa.ARMS[1:]
    monkeypatch.setattr(sa, 'ARMS', drifted)
    with pytest.raises(sa.ShadowArmError, match='NEW name'):
        sa.sync_shadow_arms(db, 40)


def test_stale_benchmark_gives_no_excess_instead_of_a_wrong_one(db):
    _seed_bars(db, 'XYZ', _flat(40))
    _seed_bars(db, 'SPY', _flat(10, 400.0))      # benchmark stops ~4 weeks before the exits
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    row = _one(db, C)
    assert row['status'] == 'closed' and row['excess_pct'] is None


# ------------------------------------------------------------- statistics ----

def test_date_level_averages_within_a_date_first():
    mean, se, n = sa.date_level({'d1': [1.0, 3.0], 'd2': [5.0]})
    assert (mean, n) == (3.5, 2)
    assert se == pytest.approx(1.5)
    assert sa.date_level({'d1': [1.0]})[1] is None
    assert sa.date_level({}) == (None, None, 0)


def test_t_stat_edges():
    assert sa.t_stat(3.0, 1.0, 1.0) == pytest.approx(2.0)
    assert sa.t_stat(3.0, 0.0) is None
    assert sa.t_stat(None, 1.0) is None


def test_verdict_applies_the_preregistered_bar():
    assert sa.verdict(19, 9.0, 9.0).startswith('INSUFFICIENT')
    assert sa.verdict(20, 2.0, 2.0) == 'PASS'
    assert sa.verdict(20, 1.99, 5.0) == 'FAIL'
    assert sa.verdict(20, 5.0, 1.99) == 'FAIL'
    assert sa.verdict(20, None, 5.0).startswith('UNDEFINED')


# ----------------------------------------------------------------- report ----

def test_report_on_empty_table_is_an_error_not_a_pass(db):
    sa.ensure_table(db.connect())
    with pytest.raises(sa.ShadowArmError, match='empty'):
        sa.build_report(db.connect())


def test_report_requires_matured_signals(db):
    _seed_bars(db, 'XYZ', _flat(10))
    _seed_bars(db, 'SPY', _flat(10, 400.0))
    _seed_signal(db, 'XYZ', START)
    sa.sync_shadow_arms(db, 40)
    with pytest.raises(sa.ShadowArmError, match='matured'):
        sa.build_report(db.connect())


def test_report_scores_matured_signals_by_date(db):
    n = 70
    days = _weekdays(n)
    for t in ('AAA', 'BBB'):
        _seed_bars(db, t, _flat(n))
    _seed_bars(db, 'SPY', _flat(n, 400.0))
    _seed_signal(db, 'AAA', days[0])
    _seed_signal(db, 'BBB', days[1])
    sa.sync_shadow_arms(db, 40)
    rep = sa.build_report(db.connect())
    assert rep['common_trades'] == 2 and rep['common_dates'] == 2
    ctl = rep['arms'][A]
    assert ctl['mean_return_trade'] == pytest.approx(0.0)
    assert ctl['verdict'].startswith('INSUFFICIENT')
    assert 'paired_vs_control' in rep['arms'][B] and 'paired_vs_control' not in ctl
    text = sa.format_report(rep)
    assert A in text and 'INSUFFICIENT' in text


def test_recent_early_closers_do_not_enter_the_matured_set(db):
    """Regression: conditioning on 'already closed' selects big early movers."""
    n = 70
    days = _weekdays(n)
    old = _flat(n)
    recent = _flat(n)
    recent[55:] = [150.0] * (n - 55)             # +50% the day after the recent signal
    _seed_bars(db, 'OLD', old)
    _seed_bars(db, 'NEW', recent, {56: dict(open=101, high=150, low=100, close=150)})
    _seed_bars(db, 'SPY', _flat(n, 400.0))
    _seed_signal(db, 'OLD', days[0])
    _seed_signal(db, 'NEW', days[55])            # < 30 calendar days before the last bar
    sa.sync_shadow_arms(db, 40)
    assert {r['status'] for r in _rows(db, ticker='NEW')} == {'closed'}   # it did close early
    rep = sa.build_report(db.connect())
    assert rep['common_trades'] == 1             # but is not scored until the calendar says so


def test_cli_returns_nonzero_when_nothing_to_report(tmp_path, capsys):
    path = str(tmp_path / "c.db")
    d = Database(path)
    d.initialize()
    sa.ensure_table(d.connect())
    d.close()
    assert sa.main(['report', '--db', path, '--immutable']) == 2
    assert 'SHADOW ARMS' in capsys.readouterr().err
