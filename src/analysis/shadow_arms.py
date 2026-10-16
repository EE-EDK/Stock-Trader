"""
@file shadow_arms.py
@brief Parallel bracket test: replay every qualifying signal under several
       pre-registered stop/target/hold arms and score them against SPY and cash.
@details Paper trading is slot-limited and sizes by conviction, so it cannot
         compare exit settings cleanly. The exit outcome of a signal depends only
         on price_bars, so each signal can be replayed under every arm with no
         slot cap and no sizing: one equal-weight outcome per (arm, signal).

         Conventions (match src/analysis/outcomes.py):
           * Entry is the close of the first bar on/after the signal day, never
             price_at_signal (unadjusted live price vs adjusted bars fabricates
             returns). The exit walk is src/trading/engine.walk_bars, the same
             function paper trading uses, so fills are modelled identically.
           * A window that crosses a split-like discontinuity is excluded.
           * Duplicate (ticker, day) signals count once.

         Evaluation rules (fixed 2026-10-03, BEFORE any arm had matured data):
           * Only MATURED signals are compared: signal day + the longest hold <= the
             last benchmark bar. Maturity is decided by the calendar, never by the
             outcome (conditioning on "already closed" would select big early
             movers and bias every arm). Every arm must have closed a matured
             signal; matured signals that did not (missing bars, split exclusion)
             are counted in the report, not hidden.
           * The unit of evidence is the signal DATE: trades are averaged within
             a date first, because same-day signals share market direction.
           * An arm PASSES only with >= MIN_INDEPENDENT_DATES dates AND both
             (a) date-mean excess over SPY minus COST_ALLOWANCE_PCT and
             (b) date-mean return over T-bills minus COST_ALLOWANCE_PCT
             have t-statistic >= T_STAT_MIN.
           * ARMS is frozen. Adding or retuning an arm means a NEW arm name
             (the old rows keep their parameters); an arm chosen after looking
             at results does not inherit the evidence of the arms it was chosen from.
@warning Research measurement only. Not trading advice. Fills assume the engine's
         bar model (gap fills at the open, intrabar stop before target, zero
         slippage, zero fees, zero tax); real small-cap fills will be worse.
@version 1.0.0
@date 2026-10-03
@see docs/memory/LEDGER.md (pre-registration entry)
"""

import argparse
import logging
import math
import sqlite3
import sys
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from src.analysis.outcomes import _split_boundary
from src.trading.engine import walk_bars

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Arm:
    """@brief One pre-registered exit configuration."""
    name: str
    stop_pct: float      # negative, e.g. -10
    target_pct: float    # positive, e.g. 20
    hold_days: int       # calendar days


# FROZEN. Control mirrors config.yaml paper_trading (-10 / +20 / 30) at registration.
ARMS: Tuple[Arm, ...] = (
    Arm('A_control_-10_20_30', -10.0, 20.0, 30),
    Arm('B_-15_20_30', -15.0, 20.0, 30),
    Arm('C_-20_30_30', -20.0, 30.0, 30),
)
CONTROL = ARMS[0].name

BENCHMARK = 'SPY'
# Pre-registered pass bar (see module docstring).
MIN_INDEPENDENT_DATES = 20
T_STAT_MIN = 2.0
COST_ALLOWANCE_PCT = 1.0        # points per trade: slippage + fees allowance (assumption)
TBILL_ANNUAL_PCT = 4.17         # 3-month constant maturity, Fed H.15, 2026-10-01
BENCHMARK_MAX_STALE_DAYS = 4    # a benchmark close older than this is "no benchmark"
MAX_ANCHOR_GAP_DAYS = 5         # first bar this far after the signal day = stale data

DDL = """
CREATE TABLE IF NOT EXISTS shadow_arm_outcomes (
    arm TEXT NOT NULL,
    signal_id INTEGER NOT NULL,
    ticker TEXT NOT NULL,
    signal_type TEXT,
    conviction INTEGER,
    signal_date TEXT NOT NULL,
    stop_pct REAL NOT NULL,
    target_pct REAL NOT NULL,
    hold_days INTEGER NOT NULL,
    status TEXT NOT NULL,            -- 'open' | 'closed' | 'excluded_split'
    entry_price REAL,
    exit_date TEXT,
    exit_price REAL,
    exit_reason TEXT,
    days_held INTEGER,
    return_pct REAL,
    spy_return_pct REAL,
    excess_pct REAL,
    updated_at TEXT,
    PRIMARY KEY (arm, signal_id)
)
"""


class ShadowArmError(RuntimeError):
    """@brief Named failure for the shadow-arm test; the message carries the remedy."""


# --------------------------------------------------------------------------- #
# Statistics helpers
# --------------------------------------------------------------------------- #

def date_level(values_by_date: Dict[str, List[float]]) -> Tuple[Optional[float], Optional[float], int]:
    """
    @brief Mean and standard error across DATE means.
    @param values_by_date date -> trade values observed on that date
    @return (mean, standard_error, n_dates); mean is None for no dates and the
            standard error is None for fewer than two dates
    """
    means = [sum(v) / len(v) for v in values_by_date.values() if v]
    n = len(means)
    if n == 0:
        return None, None, 0
    mean = sum(means) / n
    if n < 2:
        return mean, None, n
    var = sum((m - mean) ** 2 for m in means) / (n - 1)
    return mean, math.sqrt(var / n), n


def t_stat(mean: Optional[float], se: Optional[float], hurdle: float = 0.0) -> Optional[float]:
    """@brief (mean - hurdle) / se, or None when either is undefined or se is zero."""
    if mean is None or se is None or se == 0:
        return None
    return (mean - hurdle) / se


def verdict(n_dates: int, t_excess: Optional[float], t_cash: Optional[float]) -> str:
    """
    @brief Apply the pre-registered pass bar.
    @return 'INSUFFICIENT (n/N dates)', 'UNDEFINED (zero variance)', 'PASS' or 'FAIL'
    """
    if n_dates < MIN_INDEPENDENT_DATES:
        return 'INSUFFICIENT (%d/%d dates)' % (n_dates, MIN_INDEPENDENT_DATES)
    if t_excess is None or t_cash is None:
        return 'UNDEFINED (zero variance)'
    if t_excess >= T_STAT_MIN and t_cash >= T_STAT_MIN:
        return 'PASS'
    return 'FAIL'


# --------------------------------------------------------------------------- #
# Table + replay
# --------------------------------------------------------------------------- #

def ensure_table(conn: sqlite3.Connection) -> None:
    """@brief Create shadow_arm_outcomes if missing."""
    conn.execute(DDL)
    conn.commit()


def _check_arm_params(conn: sqlite3.Connection) -> None:
    """
    @brief Refuse to mix rows recorded under different parameters for one arm name.
    @throws ShadowArmError when stored parameters differ from ARMS
    """
    for arm in ARMS:
        rows = conn.execute(
            "SELECT DISTINCT stop_pct, target_pct, hold_days FROM shadow_arm_outcomes WHERE arm = ?",
            (arm.name,)).fetchall()
        for row in rows:
            if tuple(row) != (arm.stop_pct, arm.target_pct, arm.hold_days):
                raise ShadowArmError(
                    "Arm %s was recorded with stop/target/hold %s but ARMS now says %s. "
                    "Arms are pre-registered: give the retuned arm a NEW name and leave the "
                    "old rows alone." % (arm.name, tuple(row),
                                         (arm.stop_pct, arm.target_pct, arm.hold_days)))


def _benchmark_series(conn: sqlite3.Connection) -> Tuple[List[str], List[float]]:
    """
    @brief Ascending (dates, closes) for the benchmark.
    @throws ShadowArmError when the benchmark has no bars
    """
    rows = conn.execute(
        "SELECT substr(date, 1, 10), close FROM price_bars "
        "WHERE ticker = ? AND close IS NOT NULL ORDER BY date ASC", (BENCHMARK,)).fetchall()
    if not rows:
        raise ShadowArmError(
            "No %s bars in price_bars, so excess-over-benchmark cannot be computed. "
            "Backfill %s bars (Step 1c) before running shadow arms." % (BENCHMARK, BENCHMARK))
    return [r[0] for r in rows], [r[1] for r in rows]


def _bench_close(dates: Sequence[str], closes: Sequence[float], day: str) -> Optional[float]:
    """@brief Last benchmark close on/before day, or None if absent or stale."""
    i = bisect_right(dates, day[:10]) - 1
    if i < 0:
        return None
    gap = (datetime.strptime(day[:10], '%Y-%m-%d') - datetime.strptime(dates[i], '%Y-%m-%d')).days
    return closes[i] if gap <= BENCHMARK_MAX_STALE_DAYS else None


def _days(a: str, b: str) -> int:
    return (datetime.strptime(b[:10], '%Y-%m-%d') - datetime.strptime(a[:10], '%Y-%m-%d')).days


def _evaluate(bars: List[tuple], arm: Arm, bdates: Sequence[str],
              bcloses: Sequence[float]) -> Optional[dict]:
    """
    @brief Replay one signal under one arm.
    @param bars Ascending (date, open, high, low, close) from the anchor bar on
    @return dict of outcome columns, or None when the anchor bar is unusable
    """
    anchor_date, _, _, _, anchor_close = bars[0]
    if not anchor_close or anchor_close <= 0:
        return None
    closes = [(b[0], b[4]) for b in bars]
    wb = [dict(date=b[0], open=b[1], high=b[2], low=b[3], close=b[4]) for b in bars]
    ev = walk_bars(anchor_date[:10], anchor_close,
                   anchor_close * (1 + arm.stop_pct / 100.0),
                   anchor_close * (1 + arm.target_pct / 100.0), arm.hold_days, wb)
    if ev is None:
        if _split_boundary(closes, len(closes) - 1):
            return {'status': 'excluded_split', 'entry_price': anchor_close}
        return {'status': 'open', 'entry_price': anchor_close}
    idx = next(i for i, b in enumerate(bars) if b[0][:10] == ev.date[:10])
    if _split_boundary(closes, idx):
        return {'status': 'excluded_split', 'entry_price': anchor_close}
    ret = (ev.price / anchor_close - 1.0) * 100.0
    b0 = _bench_close(bdates, bcloses, anchor_date)
    b1 = _bench_close(bdates, bcloses, ev.date)
    spy_ret = (b1 / b0 - 1.0) * 100.0 if b0 and b1 else None
    return {'status': 'closed', 'entry_price': anchor_close, 'exit_date': ev.date[:10],
            'exit_price': ev.price, 'exit_reason': ev.reason, 'days_held': ev.days_held,
            'return_pct': ret, 'spy_return_pct': spy_ret,
            'excess_pct': (ret - spy_ret) if spy_ret is not None else None}


def sync_shadow_arms(db, min_conviction: float = 40) -> Dict[str, int]:
    """
    @brief Record/refresh every arm's outcome for every qualifying signal.
    @param db Database instance (connect() returns the sqlite3 connection)
    @param min_conviction Same floor signals are stored at (thresholds.minimum_conviction)
    @return Counts: new, resolved, open, excluded_split, no_bars
    @details Idempotent. 'closed' and 'excluded_split' rows are final; 'open' rows
             are re-walked every run. Safe to call before today's bars exist.
    @throws ShadowArmError on parameter drift or missing benchmark bars
    """
    conn = db.connect()
    ensure_table(conn)
    _check_arm_params(conn)
    bdates, bcloses = _benchmark_series(conn)

    final = {(a, s) for a, s in conn.execute(
        "SELECT arm, signal_id FROM shadow_arm_outcomes WHERE status != 'open'")}
    existing = {(a, s) for a, s in conn.execute("SELECT arm, signal_id FROM shadow_arm_outcomes")}
    signals = conn.execute(
        "SELECT MIN(id), ticker, substr(created_at, 1, 10) AS day, signal_type, conviction_score "
        "FROM signals WHERE conviction_score >= ? GROUP BY ticker, day", (min_conviction,)).fetchall()

    counts = {'new': 0, 'resolved': 0, 'open': 0, 'excluded_split': 0, 'no_bars': 0}
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    for sid, ticker, day, stype, conv in signals:
        todo = [a for a in ARMS if (a.name, sid) not in final]
        if not todo:
            continue
        bars = conn.execute(
            "SELECT date, open, high, low, close FROM price_bars "
            "WHERE ticker = ? AND date >= ? AND close IS NOT NULL ORDER BY date ASC",
            (ticker, day)).fetchall()
        if not bars or _days(day, bars[0][0]) > MAX_ANCHOR_GAP_DAYS:
            counts['no_bars'] += 1
            continue
        for arm in todo:
            out = _evaluate(bars, arm, bdates, bcloses)
            if out is None:
                counts['no_bars'] += 1
                continue
            row = dict(arm=arm.name, signal_id=sid, ticker=ticker, signal_type=stype,
                       conviction=conv, signal_date=day, stop_pct=arm.stop_pct,
                       target_pct=arm.target_pct, hold_days=arm.hold_days, updated_at=now)
            row.update(out)
            cols = ['arm', 'signal_id', 'ticker', 'signal_type', 'conviction', 'signal_date',
                    'stop_pct', 'target_pct', 'hold_days', 'status', 'entry_price', 'exit_date',
                    'exit_price', 'exit_reason', 'days_held', 'return_pct', 'spy_return_pct',
                    'excess_pct', 'updated_at']
            conn.execute("INSERT OR REPLACE INTO shadow_arm_outcomes (%s) VALUES (%s)" % (
                ','.join(cols), ','.join('?' * len(cols))), [row.get(c) for c in cols])
            if (arm.name, sid) not in existing:
                counts['new'] += 1
            counts['resolved' if out['status'] == 'closed' else out['status']] += 1
    conn.commit()
    return counts


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #

def _conviction_weight(conv: Optional[float]) -> float:
    """@brief Mirror of PaperTradingManager.calculate_position_size multiplier."""
    c = 0.0 if conv is None else max(0.0, float(conv))
    return 1.0 + (c - 50.0) / 50.0


def build_report(conn: sqlite3.Connection, tbill_pct: float = TBILL_ANNUAL_PCT,
                 cost_pct: float = COST_ALLOWANCE_PCT) -> dict:
    """
    @brief Score every arm on the common matured set against the pre-registered bar.
    @return dict with 'arms' (per-arm stats), 'common_trades', 'common_dates', 'status_counts'
    @throws ShadowArmError when no signal has closed in every arm (an empty test is a
            failure to report, never a quiet pass)
    """
    status = {(a, s): n for a, s, n in conn.execute(
        "SELECT arm, status, COUNT(*) FROM shadow_arm_outcomes GROUP BY arm, status")}
    rows = conn.execute(
        "SELECT arm, signal_id, signal_type, conviction, signal_date, status, return_pct, "
        "spy_return_pct, excess_pct, days_held, exit_reason FROM shadow_arm_outcomes").fetchall()
    if not rows:
        raise ShadowArmError("shadow_arm_outcomes is empty. Run sync_shadow_arms (the daily "
                             "pipeline does this) before reporting.")
    by_sig: Dict[int, Dict[str, tuple]] = defaultdict(dict)
    for r in rows:
        by_sig[r[1]][r[0]] = r
    names = [a.name for a in ARMS]
    bdates, _ = _benchmark_series(conn)
    max_hold = max(a.hold_days for a in ARMS)
    clock = datetime.strptime(bdates[-1], '%Y-%m-%d')
    cutoff = (clock - timedelta(days=max_hold)).strftime('%Y-%m-%d')
    matured = {sid: per for sid, per in by_sig.items()
               if all(n in per for n in names)
               and all(per[n][4] <= cutoff for n in names)}
    common = [sid for sid, per in matured.items()
              if all(per[n][5] == 'closed' and per[n][8] is not None for n in names)]
    unresolved = len(matured) - len(common)
    if not common:
        raise ShadowArmError("No matured signal yet (signal day <= %s, i.e. last %s bar %s minus "
                             "%d days), so there is nothing to compare." % (
                                 cutoff, BENCHMARK, bdates[-1], max_hold))

    arms_out = {}
    for name in names:
        ex_by_date, cash_by_date, ret_by_date = defaultdict(list), defaultdict(list), defaultdict(list)
        mix = defaultdict(int)
        holds, wsum, wret = [], 0.0, 0.0
        by_type = defaultdict(lambda: defaultdict(list))
        for sid in common:
            r = by_sig[sid][name]
            d, ret, ex, days = r[4], r[6], r[8], r[9]
            ex_by_date[d].append(ex)
            ret_by_date[d].append(ret)
            cash_by_date[d].append(ret - tbill_pct * days / 365.0)
            mix[r[10]] += 1
            holds.append(days)
            w = _conviction_weight(r[3])
            wsum += w
            wret += w * ret
            by_type[r[2]][d].append(ex)
        ex_m, ex_se, nd = date_level(ex_by_date)
        cash_m, cash_se, _ = date_level(cash_by_date)
        ret_m, _, _ = date_level(ret_by_date)
        t_ex = t_stat(ex_m, ex_se, cost_pct)
        t_cash = t_stat(cash_m, cash_se, cost_pct)
        arms_out[name] = {
            'n_trades': len(common), 'n_dates': nd,
            'mean_return_trade': sum(by_sig[s][name][6] for s in common) / len(common),
            'mean_return_conviction_weighted': wret / wsum,
            'date_mean_return': ret_m,
            'date_mean_excess': ex_m, 'excess_se': ex_se, 't_excess_after_cost': t_ex,
            'date_mean_vs_cash': cash_m, 'cash_se': cash_se, 't_cash_after_cost': t_cash,
            'avg_days_held': sum(holds) / len(holds), 'exit_mix': dict(mix),
            'verdict': verdict(nd, t_ex, t_cash),
            'by_type': {t: dict(zip(('mean', 'se', 'n_dates'), date_level(v)))
                        for t, v in by_type.items()},
        }
        if name != CONTROL:
            diff_by_date = defaultdict(list)
            for sid in common:
                diff_by_date[by_sig[sid][name][4]].append(by_sig[sid][name][6] - by_sig[sid][CONTROL][6])
            dm, dse, _ = date_level(diff_by_date)
            arms_out[name]['paired_vs_control'] = {'mean': dm, 'se': dse, 't': t_stat(dm, dse)}
    return {'arms': arms_out, 'common_trades': len(common),
            'common_dates': arms_out[CONTROL]['n_dates'],
            'maturity_cutoff': cutoff, 'matured_unresolved': unresolved,
            'status_counts': {'%s/%s' % k: v for k, v in status.items()},
            'tbill_pct': tbill_pct, 'cost_pct': cost_pct}


def _f(x: Optional[float], fmt: str = '%+.2f') -> str:
    return 'n/a' if x is None else fmt % x


def format_report(rep: dict) -> str:
    """@brief Plain-text report of build_report() output."""
    out = []
    out.append("SHADOW BRACKET ARMS  (matured set: %d trades on %d signal dates; signals dated <= %s; "
               "%d matured signals unresolved and excluded)"
               % (rep['common_trades'], rep['common_dates'], rep['maturity_cutoff'],
                  rep['matured_unresolved']))
    out.append("Bar: >= %d dates AND date-mean excess-over-%s and date-mean return-over-T-bill "
               "(%.2f%% annual), each minus %.1f pt cost allowance, t >= %.1f."
               % (MIN_INDEPENDENT_DATES, BENCHMARK, rep['tbill_pct'], rep['cost_pct'], T_STAT_MIN))
    out.append("Evidence is the DATE, not the trade. Equal-weight. Arms frozen 2026-10-03.")
    out.append("")
    hdr = "%-22s %6s %6s %9s %9s %8s %9s %7s  %s" % (
        'arm', 'trades', 'dates', 'ret/trade', 'xs SPY/dt', 't(xs-c)', 'vs cash/dt', 't(cash-c)', 'verdict')
    out.append(hdr)
    for name, a in rep['arms'].items():
        out.append("%-22s %6d %6d %9s %9s %8s %9s %7s  %s" % (
            name, a['n_trades'], a['n_dates'], _f(a['mean_return_trade']),
            _f(a['date_mean_excess']), _f(a['t_excess_after_cost'], '%.2f'),
            _f(a['date_mean_vs_cash']), _f(a['t_cash_after_cost'], '%.2f'), a['verdict']))
    out.append("")
    for name, a in rep['arms'].items():
        mix = ', '.join('%s %d' % (k, v) for k, v in sorted(a['exit_mix'].items()))
        line = "%s: avg hold %.1fd; exits: %s" % (name, a['avg_days_held'], mix)
        if 'paired_vs_control' in a:
            p = a['paired_vs_control']
            line += "; vs control, date-level paired diff %s pts (se %s, t %s)" % (
                _f(p['mean']), _f(p['se'], '%.2f'), _f(p['t'], '%.2f'))
        out.append(line)
    c = rep['arms'][CONTROL]
    out.append("")
    out.append("Sizing check (control arm): equal-weight %+.2f%% per trade vs conviction-weighted %+.2f%%."
               % (c['mean_return_trade'], c['mean_return_conviction_weighted']))
    out.append("Control arm by signal type (date-level excess vs %s):" % BENCHMARK)
    for t, s in sorted(c['by_type'].items(), key=lambda kv: str(kv[0])):
        out.append("  %-24s dates %2d  mean %s  se %s" % (t, s['n_dates'], _f(s['mean']), _f(s['se'], '%.2f')))
    out.append("Rows by arm/status: " + ', '.join('%s=%d' % kv for kv in sorted(rep['status_counts'].items())))
    return '\n'.join(out)


def _open_readonly(path: str, immutable: bool) -> sqlite3.Connection:
    uri = Path(path).resolve().as_uri() + '?mode=ro' + ('&immutable=1' if immutable else '')
    return sqlite3.connect(uri, uri=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """@brief CLI: `python -m src.analysis.shadow_arms report [--db PATH] [--immutable]`."""
    p = argparse.ArgumentParser(description="Shadow bracket arms report (read-only)")
    p.add_argument('command', choices=['report'])
    p.add_argument('--db', default='data/sentiment.db')
    p.add_argument('--immutable', action='store_true',
                   help='lock-free read; use over a device mount or a copied file')
    args = p.parse_args(argv)
    conn = _open_readonly(args.db, args.immutable)
    try:
        print(format_report(build_report(conn)))
    except ShadowArmError as e:
        print("SHADOW ARMS: %s" % e, file=sys.stderr)
        return 2
    finally:
        conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
