"""
@file queries.py
@brief Database query helper functions
@details Provides convenient functions for retrieving data from the database
"""

import sqlite3
from typing import List, Dict, Any, Tuple
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class DatabaseQueries:
    """
    @class DatabaseQueries
    @brief Helper class for database queries
    @details Provides methods to retrieve data for analysis and signal generation
    """

    def __init__(self, conn: sqlite3.Connection):
        """
        @brief Initialize with database connection
        @param conn SQLite connection object
        """
        self.conn = conn

    def get_tracked_tickers(self, days: int = 7) -> List[str]:
        """
        @brief Get list of tickers that have been tracked recently
        @param days Number of days to look back
        @return List of unique ticker symbols
        """
        cutoff = datetime.now() - timedelta(days=days)
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT DISTINCT ticker FROM mentions
            WHERE collected_at >= ?
            ORDER BY ticker
        """, (cutoff,))

        return [row[0] for row in cursor.fetchall()]

    def get_mention_history(self, ticker: str, days: int = 7) -> List[Tuple[datetime, int]]:
        """
        @brief Get mention count history for a ticker
        @param ticker Stock ticker symbol
        @param days Number of days to retrieve
        @return List of (timestamp, mention_count) tuples
        """
        cutoff = datetime.now() - timedelta(days=days)
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT collected_at, mentions
            FROM mentions
            WHERE ticker = ? AND collected_at >= ?
            ORDER BY collected_at ASC
        """, (ticker, cutoff))

        rows = cursor.fetchall()
        return [(datetime.fromisoformat(row[0]), row[1]) for row in rows]

    def get_latest_mentions(self, ticker: str) -> Dict[str, Any]:
        """
        @brief Get most recent mention data for a ticker
        @param ticker Stock ticker symbol
        @return Dictionary with mention data or empty dict if not found
        """
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT ticker, mentions, upvotes, rank, mentions_24h_ago, collected_at
            FROM mentions
            WHERE ticker = ?
            ORDER BY collected_at DESC
            LIMIT 1
        """, (ticker,))

        row = cursor.fetchone()
        if row:
            return {
                'ticker': row[0],
                'mentions': row[1],
                'upvotes': row[2],
                'rank': row[3],
                'mentions_24h_ago': row[4],
                'collected_at': row[5]
            }
        return {}

    def get_recent_insiders(self, days: int = 14) -> Dict[str, List[Dict[str, Any]]]:
        """
        @brief Get recent insider trades grouped by ticker
        @param days Number of days to look back
        @return Dictionary mapping ticker to list of insider trade dicts
        """
        cutoff = datetime.now() - timedelta(days=days)
        cursor = self.conn.cursor()

        # row_grain/acquisition_code/acquisition_channel/insider_count were
        # added to the insiders table 2026-08-23/09-02 (see src/analysis/
        # insider_grain.py) but this SELECT never picked them up, so every
        # row evaluate_cluster() saw was missing them -- not NULL as stored,
        # but absent from the dict entirely, silently forcing the legacy
        # pre-2026-09-02 fallback path (buyer count floored at min_insiders,
        # channel-based off-market-fill exclusion inert) for every call,
        # regardless of how recent the row actually is. Fixed 2026-10-16;
        # see docs/memory/ledger.jsonl #51.
        cursor.execute("""
            SELECT ticker, insider_name, insider_title, trade_type, trade_date,
                   shares, price, value, ownership_change_pct, is_cluster_buy,
                   row_grain, acquisition_code, acquisition_channel, insider_count
            FROM insiders
            WHERE trade_date >= ?
            ORDER BY trade_date DESC
        """, (cutoff,))

        # Group by ticker
        result: Dict[str, List[Dict[str, Any]]] = {}
        for row in cursor.fetchall():
            ticker = row[0]
            if ticker not in result:
                result[ticker] = []

            result[ticker].append({
                'insider_name': row[1],
                'insider_title': row[2],
                'trade_type': row[3],
                'trade_date': datetime.fromisoformat(row[4]) if row[4] else None,
                'shares': row[5],
                'price': row[6],
                'value': row[7],
                'ownership_change_pct': row[8],
                'is_cluster_buy': bool(row[9]),
                'row_grain': row[10],
                'acquisition_code': row[11],
                'acquisition_channel': row[12],
                'insider_count': row[13],
            })

        return result

    def get_latest_prices(self) -> Dict[str, Dict[str, Any]]:
        """
        @brief Get most recent price data for all tracked tickers
        @return Dictionary mapping ticker to latest price data
        """
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT p1.ticker, p1.price, p1.change_pct, p1.news_sentiment,
                   p1.bullish_pct, p1.bearish_pct, p1.collected_at,
                   p1.high, p1.low, p1.open, p1.prev_close
            FROM prices p1
            INNER JOIN (
                SELECT ticker, MAX(collected_at) as max_time
                FROM prices
                GROUP BY ticker
            ) p2 ON p1.ticker = p2.ticker AND p1.collected_at = p2.max_time
        """)

        result = {}
        for row in cursor.fetchall():
            result[row[0]] = {
                'price': row[1],
                'change_pct': row[2],
                'news_sentiment': row[3],
                'bullish_pct': row[4],
                'bearish_pct': row[5],
                'collected_at': row[6],
                'high': row[7],
                'low': row[8],
                'open': row[9],
                'prev_close': row[10]
            }

        return result

    def get_price_history(self, ticker: str, days: int = 7) -> List[Dict[str, Any]]:
        """
        @brief Get price history for a ticker
        @param ticker Stock ticker symbol
        @param days Number of days to retrieve
        @return List of price data dictionaries
        """
        cutoff = datetime.now() - timedelta(days=days)
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT collected_at, price, change_pct, news_sentiment,
                   bullish_pct, bearish_pct, high, low, open, prev_close
            FROM prices
            WHERE ticker = ? AND collected_at >= ?
            ORDER BY collected_at ASC
        """, (ticker, cutoff))

        result = []
        for row in cursor.fetchall():
            result.append({
                'collected_at': datetime.fromisoformat(row[0]),
                'price': row[1],
                'change_pct': row[2],
                'news_sentiment': row[3],
                'bullish_pct': row[4],
                'bearish_pct': row[5],
                'high': row[6],
                'low': row[7],
                'open': row[8],
                'prev_close': row[9]
            })

        return result

    def get_sentiment_history(self, ticker: str, days: int = 7) -> List[float]:
        """
        @brief Get sentiment score history for velocity calculations
        @param ticker Stock ticker symbol
        @param days Number of days to retrieve
        @return List of sentiment scores in chronological order
        """
        cutoff = datetime.now() - timedelta(days=days)
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT news_sentiment
            FROM prices
            WHERE ticker = ? AND collected_at >= ? AND news_sentiment IS NOT NULL
            ORDER BY collected_at ASC
        """, (ticker, cutoff))

        return [row[0] for row in cursor.fetchall()]

    def get_top_velocity_tickers(self, limit: int = 50) -> List[str]:
        """
        @brief Get tickers with highest recent velocity scores
        @param limit Maximum number of tickers to return
        @return List of ticker symbols ordered by composite score
        """
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT v1.ticker
            FROM velocity v1
            INNER JOIN (
                SELECT ticker, MAX(calculated_at) as max_time
                FROM velocity
                GROUP BY ticker
            ) v2 ON v1.ticker = v2.ticker AND v1.calculated_at = v2.max_time
            ORDER BY v1.composite_score DESC
            LIMIT ?
        """, (limit,))

        return [row[0] for row in cursor.fetchall()]

    def get_signal_history(self, ticker: str = None, days: int = 30) -> List[Dict[str, Any]]:
        """
        @brief Get historical signals for tracking outcomes
        @param ticker Optional ticker to filter by
        @param days Number of days to look back
        @return List of signal dictionaries
        """
        cutoff = datetime.now() - timedelta(days=days)
        cursor = self.conn.cursor()

        if ticker:
            cursor.execute("""
                SELECT ticker, signal_type, conviction_score, price_at_signal,
                       triggers, notes, created_at, outcome_price, outcome_pct
                FROM signals
                WHERE ticker = ? AND created_at >= ?
                ORDER BY created_at DESC
            """, (ticker, cutoff))
        else:
            cursor.execute("""
                SELECT ticker, signal_type, conviction_score, price_at_signal,
                       triggers, notes, created_at, outcome_price, outcome_pct
                FROM signals
                WHERE created_at >= ?
                ORDER BY created_at DESC
            """, (cutoff,))

        result = []
        for row in cursor.fetchall():
            result.append({
                'ticker': row[0],
                'signal_type': row[1],
                'conviction_score': row[2],
                'price_at_signal': row[3],
                'triggers': row[4].split(',') if row[4] else [],
                'notes': row[5],
                'created_at': datetime.fromisoformat(row[6]),
                'outcome_price': row[7],
                'outcome_pct': row[8]
            })

        return result

    def get_signal_edge_by_type(self) -> List[Dict[str, Any]]:
        """
        @brief Per-trigger-type edge: average forward returns and 10d hit rate.
        @return Rows ordered by sample size, only signals with a 10d outcome.
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT signal_type,
                   COUNT(*)                                        AS n,
                   ROUND(AVG(fwd_return_5d), 2)                    AS avg_fwd_5d,
                   ROUND(AVG(fwd_return_10d), 2)                   AS avg_fwd_10d,
                   ROUND(AVG(fwd_return_30d), 2)                   AS avg_fwd_30d,
                   ROUND(AVG(CASE WHEN fwd_return_10d > 0 THEN 100.0 ELSE 0.0 END), 1)
                                                                   AS hit_rate_10d
            FROM signals
            WHERE fwd_return_10d IS NOT NULL
            GROUP BY signal_type
            ORDER BY n DESC
        """)
        return [{'signal_type': r[0], 'n': r[1], 'avg_fwd_5d': r[2],
                 'avg_fwd_10d': r[3], 'avg_fwd_30d': r[4], 'hit_rate_10d': r[5]}
                for r in cursor.fetchall()]
