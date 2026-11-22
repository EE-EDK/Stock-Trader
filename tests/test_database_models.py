"""
@file test_database_models.py
@brief Test suite for enhanced database analytics query methods
"""

import pytest
import sqlite3
from datetime import datetime, timedelta
from src.database.models import Database


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database"""
    db_path = tmp_path / "test_sentiment.db"
    db = Database(str(db_path))
    db.initialize()
    yield db
    db.close()


@pytest.fixture
def sample_velocity_data(test_db):
    """Insert sample velocity data for testing"""
    conn = test_db.connect()
    cursor = conn.cursor()

    # Insert sample velocity data
    for i in range(15):
        cursor.execute("""
            INSERT INTO velocity
            (ticker, mention_velocity_24h, sentiment_velocity, composite_score, calculated_at)
            VALUES (?, ?, ?, ?, datetime('now', '-' || ? || ' hours'))
        """, (f'TEST{i}', 10.0 + i, 0.5 + i*0.1, 50.0 + i*5, i))

    conn.commit()
    return test_db


@pytest.fixture
def sample_insider_data(test_db):
    """Insert sample insider trades data for testing"""
    conn = test_db.connect()
    cursor = conn.cursor()

    # Insert sample insider trades
    for i in range(20):
        trade_type = 'Purchase' if i % 2 == 0 else 'Sale'
        cursor.execute("""
            INSERT INTO insiders
            (ticker, insider_name, trade_type, value, trade_date, collected_at)
            VALUES (?, ?, ?, ?, date('now', '-' || ? || ' days'), datetime('now'))
        """, (f'TICK{i}', f'Insider {i}', trade_type, 100000 + i*10000, i))

    conn.commit()
    return test_db


@pytest.fixture
def sample_social_data(test_db):
    """Insert sample social media data for testing"""
    conn = test_db.connect()
    cursor = conn.cursor()

    # Insert sample social mentions
    for i in range(15):
        cursor.execute("""
            INSERT INTO mentions
            (ticker, mentions, upvotes, rank, collected_at)
            VALUES (?, ?, ?, ?, datetime('now', '-' || ? || ' hours'))
        """, (f'SOC{i}', 100 + i*10, 50 + i*5, i, i))

    conn.commit()
    return test_db


@pytest.fixture
def sample_signal_data(test_db):
    """Insert sample signals and paper trades for testing"""
    conn = test_db.connect()
    cursor = conn.cursor()

    # Insert sample signals
    signal_types = ['velocity_spike', 'insider_buy', 'technical_breakout']
    for i in range(30):
        signal_type = signal_types[i % len(signal_types)]
        cursor.execute("""
            INSERT INTO signals
            (ticker, signal_type, conviction_score, notes, created_at)
            VALUES (?, ?, ?, ?, datetime('now', '-' || ? || ' days'))
        """, (f'SIG{i}', signal_type, 60.0 + i*1.5, 'Test signal', i % 90))

        # Add paper trades for some signals
        if i % 3 == 0:
            pnl = (i % 2) * 200 - 100  # Alternating wins/losses
            cursor.execute("""
                INSERT INTO paper_trades
                (ticker, entry_price, exit_price, shares, profit_loss, entry_date, exit_date, conviction, signal_types, position_size)
                VALUES (?, ?, ?, ?, ?, datetime('now', '-' || ? || ' days'), datetime('now', '-' || ? || ' days'), ?, ?, ?)
            """, (f'SIG{i}', 100.0, 100.0 + pnl/10, 10, pnl, i % 90, (i % 90) - 1, 60.0 + i*1.5, '["' + signal_type + '"]', 1000.0))

    conn.commit()
    return test_db


class TestVelocityQueries:
    """Test velocity-related analytics queries"""

    def test_get_top_velocity_gainers(self, sample_velocity_data):
        """Test retrieving top velocity gainers"""
        results = sample_velocity_data.get_top_velocity_gainers(limit=5, hours=24)

        assert len(results) <= 5
        assert all('ticker' in r for r in results)
        assert all('composite_score' in r for r in results)

        # Verify results are sorted by composite_score descending
        if len(results) > 1:
            scores = [r['composite_score'] for r in results]
            assert scores == sorted(scores, reverse=True)

    def test_get_top_velocity_gainers_empty(self, test_db):
        """Test velocity gainers with empty database"""
        results = test_db.get_top_velocity_gainers(limit=10, hours=24)
        assert results == []


class TestInsiderTradesQueries:
    """Test insider trading analytics queries"""

    def test_get_recent_insider_trades_detailed(self, sample_insider_data):
        """Test retrieving recent insider trades"""
        results = sample_insider_data.get_recent_insider_trades_detailed(days=30, limit=10)

        assert len(results) <= 10
        assert all('ticker' in r for r in results)
        assert all('trade_type' in r for r in results)
        assert all('value' in r for r in results)

    def test_get_insider_buy_sell_ratio(self, sample_insider_data):
        """Test calculating buy/sell ratio"""
        ratio = sample_insider_data.get_insider_buy_sell_ratio(days=30)

        assert 'buy' in ratio
        assert 'sell' in ratio
        assert ratio['buy'] + ratio['sell'] > 0

    def test_get_insider_buy_sell_ratio_empty(self, test_db):
        """Test buy/sell ratio with empty database"""
        ratio = test_db.get_insider_buy_sell_ratio(days=30)
        assert ratio == {'buy': 0, 'sell': 0}


class TestSocialQueries:
    """Test social media analytics queries"""

    def test_get_top_social_mentions(self, sample_social_data):
        """Test retrieving top social mentions"""
        results = sample_social_data.get_top_social_mentions(limit=5, hours=24)

        assert len(results) <= 5
        assert all('ticker' in r for r in results)
        assert all('mention_count' in r for r in results)
        assert all('viral_score' in r for r in results)

    def test_get_emerging_tickers(self, sample_social_data):
        """Test identifying emerging tickers"""
        results = sample_social_data.get_emerging_tickers(hours=24, min_mentions=5)

        assert isinstance(results, list)
        assert all('ticker' in r for r in results)

    def test_get_emerging_tickers_empty(self, test_db):
        """Test emerging tickers with empty database"""
        results = test_db.get_emerging_tickers(hours=24, min_mentions=5)
        assert results == []


class TestSentimentQueries:
    """Test sentiment analytics queries"""

    def test_get_sentiment_shifts(self, test_db):
        """Test detecting sentiment shifts"""
        # This test requires sentiment data which isn't in the current schema
        # Will pass with empty results for now
        results = test_db.get_sentiment_shifts(min_change=0.3, days=7)
        assert isinstance(results, list)


class TestSignalPerformanceQueries:
    """Test signal performance analytics queries"""

    def test_get_signal_performance_by_type(self, sample_signal_data):
        """Test aggregating signal performance by type"""
        results = sample_signal_data.get_signal_performance_by_type()

        assert len(results) > 0
        assert all('signal_type' in r for r in results)
        assert all('signal_count' in r for r in results)
        assert all('avg_conviction' in r for r in results)

        # Verify win rate calculation
        for perf in results:
            if perf['trades_executed'] > 0:
                assert 0 <= perf['win_rate'] <= 100

    def test_get_paper_trading_equity_curve(self, sample_signal_data):
        """Test equity curve calculation"""
        results = sample_signal_data.get_paper_trading_equity_curve(days=90)

        assert isinstance(results, list)
        assert all('date' in r for r in results)
        assert all('cumulative_pnl' in r for r in results)

    def test_get_signal_performance_empty(self, test_db):
        """Test signal performance with no data"""
        results = test_db.get_signal_performance_by_type()
        assert results == []


class TestMacroIndicatorQueries:
    """Test macro indicator analytics queries"""

    def test_get_macro_indicator_history(self, test_db):
        """Test retrieving macro indicator history"""
        # Insert sample macro data
        conn = test_db.connect()
        cursor = conn.cursor()

        for i in range(30):
            cursor.execute("""
                INSERT INTO macro_indicators
                (indicator_name, series_id, value, observation_date, collected_at)
                VALUES (?, ?, ?, date('now', '-' || ? || ' days'), datetime('now'))
            """, ('VIX', 'VIXCLS', 20.0 + i*0.5, i))

        conn.commit()

        results = test_db.get_macro_indicator_history('VIX', days=30)

        assert len(results) <= 30
        assert all('date' in r for r in results)
        assert all('value' in r for r in results)

    def test_get_macro_indicator_history_empty(self, test_db):
        """Test macro indicator with no data"""
        results = test_db.get_macro_indicator_history('NONEXISTENT', days=30)
        assert results == []


class TestQueryEdgeCases:
    """Test edge cases and error handling"""

    def test_queries_with_zero_limit(self, sample_velocity_data):
        """Test queries with limit=0"""
        results = sample_velocity_data.get_top_velocity_gainers(limit=0, hours=24)
        assert results == []

    def test_queries_with_large_limit(self, sample_velocity_data):
        """Test queries with very large limit"""
        results = sample_velocity_data.get_top_velocity_gainers(limit=1000, hours=24)
        assert len(results) <= 15  # Only 15 records inserted in fixture

    def test_queries_with_zero_timeframe(self, sample_velocity_data):
        """Test queries with 0 hours/days"""
        results = sample_velocity_data.get_top_velocity_gainers(limit=10, hours=0)
        # Should return empty or very recent data
        assert isinstance(results, list)


def test_insert_signals_returns_ids(tmp_path):
    from datetime import datetime
    from src.database.models import Database
    from src.signals.generator import Signal
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    now = datetime(2026, 8, 19, 21, 30)
    sigs = [Signal(ticker='AAA', signal_type='insider_cluster', conviction_score=50,
                   price_at_signal=10.0, triggers=['insider_cluster'], notes='n', created_at=now)]
    ids = db.insert_signals(sigs)
    assert set(ids.keys()) == {'AAA'} and isinstance(ids['AAA'], int)
    db.close()


def test_signal_edge_by_type(tmp_path):
    from src.database.models import Database
    from src.database.queries import DatabaseQueries
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    conn = db.connect()
    rows = [('A', 'insider_cluster', 5.0, 2.0), ('B', 'insider_cluster', -1.0, -3.0),
            ('C', 'velocity_spike', 8.0, 12.0)]
    for i, (t, st, f10, f30) in enumerate(rows):
        conn.execute("INSERT INTO signals (ticker, signal_type, conviction_score, created_at, "
                     "fwd_return_10d, fwd_return_30d) VALUES (?, ?, 50, ?, ?, ?)",
                     (t, st, '2026-06-0%d 12:00:00' % (i + 1), f10, f30))
    conn.commit()
    edge = DatabaseQueries(conn).get_signal_edge_by_type()
    ic = next(r for r in edge if r['signal_type'] == 'insider_cluster')
    assert ic['n'] == 2 and ic['avg_fwd_10d'] == 2.0 and ic['hit_rate_10d'] == 50.0
    db.close()


def test_get_latest_bar_closes_returns_most_recent_close_per_ticker(tmp_path):
    """New method backing the main.py price fallback for insider-only
    tickers (the `prices`/Finnhub table doesn't cover them, price_bars does)."""
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    db.insert_price_bars([
        {'ticker': 'GO', 'date': '2026-08-30', 'close': 20.10},
        {'ticker': 'GO', 'date': '2026-08-31', 'close': 21.50},
        {'ticker': 'ZZZ', 'date': '2026-08-31', 'close': 5.00},
    ])
    closes = db.get_latest_bar_closes(['GO', 'ZZZ', 'NOPE'])
    assert closes == {'GO': 21.50, 'ZZZ': 5.00}
    db.close()


def test_get_latest_bar_closes_with_no_tickers_arg_covers_everything(tmp_path):
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    db.insert_price_bars([{'ticker': 'A', 'date': '2026-08-31', 'close': 1.0}])
    assert db.get_latest_bar_closes() == {'A': 1.0}
    db.close()


def test_get_latest_bar_closes_empty_ticker_list_returns_empty(tmp_path):
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    assert db.get_latest_bar_closes([]) == {}
    db.close()


def test_insider_count_column_round_trips_through_insert_insiders(tmp_path):
    """Ledger #21 fix: the 'Ins' column captured by the collector must
    survive the insert into the insiders table."""
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    db.insert_insiders([{
        'ticker': 'GO', 'insider_name': '', 'insider_title': '',
        'trade_type': 'P', 'trade_date': '2026-09-01', 'filing_date': '2026-09-01',
        'shares': 100, 'price': 21.0, 'value': 403900,
        'ownership_change_pct': 26.0, 'is_cluster_buy': True,
        'insider_count': 2,
    }])
    conn = db.connect()
    row = conn.execute("SELECT insider_count, ownership_change_pct FROM insiders "
                       "WHERE ticker='GO'").fetchone()
    assert row[0] == 2
    assert row[1] == 26.0   # sane percent, not a raw share count
    db.close()


def test_insider_count_defaults_to_null_for_legacy_style_rows(tmp_path):
    """A row that omits insider_count (as every row did before 2026-09-02)
    must insert cleanly as NULL, not error."""
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    db.insert_insiders([{
        'ticker': 'OLD', 'insider_name': 'A', 'insider_title': 'CEO',
        'trade_type': 'P', 'trade_date': '2026-01-01', 'filing_date': '2026-01-01',
        'shares': 100, 'price': 10.0, 'value': 100000,
    }])
    conn = db.connect()
    row = conn.execute("SELECT insider_count FROM insiders WHERE ticker='OLD'").fetchone()
    assert row[0] is None
    db.close()


def test_reconcile_stale_pipeline_runs_heals_old_running_row(tmp_path):
    """A run killed externally (observed cause: Windows Task Scheduler's
    ExecutionTimeLimit) never reaches finish_pipeline_run()'s finally block,
    so it is left at status='running' forever. reconcile_stale_pipeline_runs()
    is the self-healing check called at the start of the next run."""
    from datetime import datetime, timedelta
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    old_started = (datetime.now() - timedelta(hours=2)).isoformat()
    conn = db.connect()
    conn.execute("INSERT INTO pipeline_runs (started_at, status) VALUES (?, 'running')",
                 (old_started,))
    conn.commit()

    healed = db.reconcile_stale_pipeline_runs(stale_seconds=1800)

    assert healed == 1
    row = conn.execute(
        "SELECT status, finished_at, notes FROM pipeline_runs WHERE started_at = ?",
        (old_started,)).fetchone()
    assert row[0] == 'interrupted'
    assert row[1] is not None
    assert 'ExecutionTimeLimit' in row[2] or 'interrupted' in row[2]
    db.close()


def test_reconcile_stale_pipeline_runs_leaves_recent_running_row_alone(tmp_path):
    """A run that is genuinely still in progress (started seconds ago) must
    not be touched -- only rows older than stale_seconds are stale."""
    from datetime import datetime
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    conn = db.connect()
    conn.execute("INSERT INTO pipeline_runs (started_at, status) VALUES (?, 'running')",
                 (datetime.now().isoformat(),))
    conn.commit()

    healed = db.reconcile_stale_pipeline_runs(stale_seconds=1800)

    assert healed == 0
    row = conn.execute("SELECT status FROM pipeline_runs").fetchone()
    assert row[0] == 'running'
    db.close()


def test_reconcile_stale_pipeline_runs_ignores_already_finished_rows(tmp_path):
    """A row already marked 'ok' or 'error' (finish_pipeline_run ran fine)
    must never be reclassified, no matter how old."""
    from datetime import datetime, timedelta
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    old_started = (datetime.now() - timedelta(days=1)).isoformat()
    conn = db.connect()
    conn.execute(
        "INSERT INTO pipeline_runs (started_at, finished_at, status, notes) "
        "VALUES (?, ?, 'ok', 'signals=5')",
        (old_started, old_started))
    conn.commit()

    healed = db.reconcile_stale_pipeline_runs(stale_seconds=1800)

    assert healed == 0
    row = conn.execute("SELECT status, notes FROM pipeline_runs").fetchone()
    assert row[0] == 'ok'
    assert row[1] == 'signals=5'
    db.close()


def _trade_date_inside_lookback(days_ago: int = 3) -> str:
    """A date still inside the 14-day cluster window and the 30-day query.

    The BORR rows below keep the 2026-10-14 rollup's counts and codes.
    Pinning that calendar day drops the row once wall-clock now passes
    the lookback, which is what turned these tests red on 2026-11-22.
    """
    from datetime import datetime, timedelta
    return (datetime.now() - timedelta(days=days_ago)).date().isoformat()


def test_get_recent_insiders_round_trips_grain_channel_and_count(tmp_path):
    """Ledger #51: get_recent_insiders()'s SELECT never fetched row_grain,
    acquisition_code, acquisition_channel, or insider_count, so every row
    reaching evaluate_cluster() was missing them -- not NULL as stored in
    the table, but absent from the dict entirely -- which silently forced
    the legacy pre-2026-09-02 fallback path for every call regardless of
    how recent the row actually was. This proves the full round trip:
    insert_insiders() -> get_recent_insiders() preserves all four."""
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    trade_date = _trade_date_inside_lookback()
    db.insert_insiders([{
        'ticker': 'BORR', 'insider_name': '', 'insider_title': '',
        'trade_type': 'P', 'trade_date': trade_date, 'filing_date': trade_date,
        'shares': 12370500, 'price': 4.43, 'value': 54845308.0,
        'ownership_change_pct': 42.0, 'is_cluster_buy': True,
        'row_grain': 'rollup', 'acquisition_code': 'P - Purchase',
        'acquisition_channel': 'open_market', 'insider_count': 22,
    }])

    result = db.get_recent_insiders(days=30)

    assert 'BORR' in result
    row = result['BORR'][0]
    assert row['row_grain'] == 'rollup'
    assert row['acquisition_code'] == 'P - Purchase'
    assert row['acquisition_channel'] == 'open_market'
    assert row['insider_count'] == 22
    db.close()


def test_get_recent_insiders_legacy_row_missing_metadata_returns_none_not_keyerror(tmp_path):
    """A row inserted without the newer columns (as every row did before
    2026-08-23/09-02) must come back with those keys present and None,
    never missing -- evaluate_cluster()'s .get() calls depend on the key
    existing even when the value doesn't."""
    from src.database.models import Database
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    db.insert_insiders([{
        'ticker': 'OLD', 'insider_name': 'A', 'insider_title': 'CEO',
        'trade_type': 'P', 'trade_date': '2026-01-01', 'filing_date': '2026-01-01',
        'shares': 100, 'price': 10.0, 'value': 100000,
    }])

    result = db.get_recent_insiders(days=365)

    row = result['OLD'][0]
    assert row['insider_count'] is None
    # row_grain/acquisition_channel have insert-time defaults (classify_grain
    # of a falsy is_cluster_buy, and CHANNEL_UNVERIFIED) -- they are never
    # NULL in practice. acquisition_code and insider_count have no such
    # default and must come back None, not missing.
    assert row['row_grain'] == 'form4'
    assert row['acquisition_channel'] == 'unverified'
    assert row['acquisition_code'] is None
    db.close()


def test_get_recent_insiders_output_lets_evaluate_cluster_see_real_buyer_count(tmp_path):
    """End-to-end regression for ledger #51. Before the fix, this exact
    scenario (a real 22-buyer rollup, BORR; the filing day was 2026-10-14)
    fed through get_recent_insiders() into evaluate_cluster() and came out
    with buyer_count floored at min_insiders (2) and buyer_count_exact=False,
    because insider_count never survived the SELECT. With the fix, the
    real count must come through. The stored trade_date stays inside the
    14-day lookback so the row is not dropped once that filing day ages out."""
    from src.database.models import Database
    from src.analysis.insider_grain import evaluate_cluster
    db = Database(str(tmp_path / "t.db"))
    db.initialize()
    trade_date = _trade_date_inside_lookback()
    db.insert_insiders([{
        'ticker': 'BORR', 'insider_name': '', 'insider_title': '',
        'trade_type': 'P', 'trade_date': trade_date, 'filing_date': trade_date,
        'shares': 12370500, 'price': 4.43, 'value': 54845308.0,
        'ownership_change_pct': 42.0, 'is_cluster_buy': True,
        'row_grain': 'rollup', 'acquisition_code': 'P - Purchase',
        'acquisition_channel': 'open_market', 'insider_count': 22,
    }])

    recent = db.get_recent_insiders(days=30)
    verdict = evaluate_cluster(recent['BORR'],
                                {'insider_cluster': {'min_insiders': 2,
                                                      'lookback_days': 14,
                                                      'min_value_total': 100000}})

    assert verdict.fires is True
    assert verdict.buyer_count == 22
    assert verdict.buyer_count_exact is True
    db.close()
