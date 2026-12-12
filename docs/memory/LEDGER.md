# Project Memory — Ledger

> **Generated file. Do not edit.** Written by `docs/memory/memory.py`.
> Source of truth is `ledger.jsonl`. Add entries with `python docs/memory/memory.py add ...`.

**45 live entries · 7 superseded · last updated 2026-11-22**

## Read this first

**Do not repeat these:**
- `#1` velocity_spike entries have negative 30-day alpha — do not trade them long
- `#2` Roll-up/component reconciliation does not work — use grain separation instead
- `#3` The +20%/-10% bracket is EV-neutral and mis-calibrated for low-volatility names
- `#4` SQLite cannot be written over the device mount — work in the container and commit the file
- `#5` yfinance transport is blocked in the cloud container — use plain-TLS urllib for bars
- `#35` Editing this repo's .py files with plain Python text-mode read/write silently flattens CRLF to LF
- `#44` 2026-09-03 scheduled run never finished -- pipeline_runs id=11 stuck at status='running', zero signals that day

**Unresolved:**
- `#11` Sample independence is the binding constraint — 45 of 54 outcomes share one date
- `#20` acquisition_code cannot be backfilled for historical rows

---

## Open questions

*Unresolved. Do not assume an answer.*

#### `#20` acquisition_code cannot be backfilled for historical rows

*2026-08-29 · VERIFIED · open* · `data-integrity` `insiders` `limitation`

The collector flattened OpenInsider's qualified trade-type string to bare 'P' and discarded the original before it ever reached the database. Only rows collected after 2026-08-23 carry a code. Historical rows are classified on the bar-range test alone, which cannot detect a same-day offering priced inside the session range.

**Evidence:** src/collectors/openinsider.py line ~257 before the fix.

#### `#11` Sample independence is the binding constraint — 45 of 54 outcomes share one date

*2026-08-23 · VERIFIED · open* · `edge` `methodology` `blocker`

The edge table looks like n=54 but 45 outcomes come from a single observation date (2026-05-22) and there are only 4 distinct dates in total. Cross-sectionally correlated observations are not independent samples; effective n is closer to 4. No per-trigger conclusion drawn from this table should be treated as significant. At one pipeline run per weekday, a usable sample is months away. This is the single strongest argument for staying on paper.

**Evidence:** SELECT date(created_at), COUNT(*) FROM signals WHERE outcome_pct IS NOT NULL GROUP BY 1.

*measured at n=4 · **re-test when:** >=20 independent observation dates in the outcomes table*

---

## What does not work

*Tried and failed, or measured and found harmful. Do not repeat these.*

#### `#44` 2026-09-03 scheduled run never finished -- pipeline_runs id=11 stuck at status='running', zero signals that day

*2026-09-05 · VERIFIED · validated* · `reliability` `pipeline` `open`

Found during 2026-09-05 review. logs/pipeline.log shows the run starting normally at 18:30:04, then a long unbroken run of Finnhub quote-endpoint failures (503 Service Unavailable and 10s read-timeouts, ~15+ consecutive tickers: NOW, ZM, MT, ANY, INTC, GOOGL, IWM, ADBE, IBKR, UP, IG, SOXX, VT...) -- then the log goes completely silent. No further lines, no traceback, no completion message, until the NEXT day's scheduled run starts at 2026-09-04 18:33. pipeline_runs row id=11 (started_at 2026-09-03T18:30:04) has finished_at=NULL and status='running' to this day -- it was never marked done, success or failure. price_bars does have 616 rows for 2026-09-03 (bars backfill ran before the hang), but the signals table has zero rows for that date -- signal generation never ran that day. Root cause not confirmed: could be the pipeline process genuinely hanging on a stuck network call despite the per-request 10s timeout (e.g. a retry loop or thread join with no outer timeout), or the Windows machine (KunzPrime, not an always-on server) sleeping/losing network mid-run -- no Windows Event Log access from this session to distinguish the two. Either way there is no watchdog around the overall pipeline run: nothing detects or logs a stall, and nothing marks pipeline_runs as failed/stale after a stall. Checked whether this is connected to the same-day sentiment top_n widen (#43): it is not -- the hang happened during the earlier Finnhub price-quote step, before sentiment collection. Separately confirmed the top_n widen did not worsen Google News 429 rate-limiting: 10 occurrences on 09-04 (post-widen) vs. 80 on 05-17 and 21 on 08-19, both pre-widen -- the 429s are a pre-existing, intermittent Google-side throttle, not a new regression from raising top_n 20->50.

**Evidence:** logs/pipeline.log lines ~4558-4791 (2026-09-03/04 boundary); pipeline_runs id=11; price_bars/signals row counts for 2026-09-03

#### `#35` Editing this repo's .py files with plain Python text-mode read/write silently flattens CRLF to LF

*2026-09-02 · VERIFIED · validated* · `tooling` `process` `device-bridge`

No .gitattributes in this repo. src/ and main.py are Windows-authored CRLF throughout; tests/ files are LF-only. A naive open(path,encoding='utf-8').read() / open(path,'w',encoding='utf-8').write(text) round-trip on a CRLF file converts EVERY line ending to LF (Python's universal-newlines translates on read, writes platform-default -- LF on this Linux-side device_bash -- on write), producing a diff where every line appears changed even when only a few lines were touched. Caught immediately (checked b'\r\n' counts before vs after) and fixed by re-converting b'\n' -> b'\r\n' post-edit on the 5 affected files (openinsider.py, models.py, insider_grain.py, generator.py, main.py) before verifying syntax and committing. Do instead: before any Edit/sed/python-text-write on a file in this repo, check its line-ending convention first (python3 -c "print(open(p,'rb').read().count(b'\r\n'))") and restore it after, OR do binary-safe find/replace (open in 'rb'/'wb', operate on bytes) so the file's existing convention is never touched.

**Evidence:** src/collectors/openinsider.py, src/database/models.py, src/analysis/insider_grain.py, src/signals/generator.py, main.py -- all CRLF before and after this session's edits; config/config.yaml also CRLF, fixed via binary-safe replace on the first attempt

#### `#5` yfinance transport is blocked in the cloud container — use plain-TLS urllib for bars

*2026-08-23 · VERIFIED · validated* · `tooling` `environment` `collectors`

yfinance 1.6.0 drives HTTP through curl_cffi with browser TLS impersonation. The container's egress proxy resets every such connection ('curl: (35) Recv failure: Connection reset by peer') — the collector scored 0/452 tickers. Plain-TLS urllib to the identical Yahoo chart endpoint (query1.finance.yahoo.com/v8/finance/chart/SYMBOL) works normally. Workaround: a transport-only shim exposing collect_historical_prices(), driven by the project's own backfill_price_bars() so the gap logic and write path are unchanged. This is a CONTAINER-ONLY issue; yfinance works fine in the Windows venv.

**Evidence:** 0/452 via yfinance vs 446/452 via urllib shim, same session, 2026-08-23. Spot-checked against Robinhood: CC $15.97, KEEL $3.32, INTC $90.07 all exact.

**ENFORCED** — blocks: `env:container`, `tool:yfinance`

#### `#4` SQLite cannot be written over the device mount — work in the container and commit the file

*2026-08-23 · VERIFIED · validated* · `tooling` `environment` `do-not-repeat`

Writing to data/sentiment.db through the mounted device folder fails with 'sqlite3.OperationalError: disk I/O error' at commit and leaves a stale rollback journal behind, which device_bash cannot delete. The transaction rolls back cleanly (integrity_check ok) but nothing is written. Correct workflow: stage the DB into the container, do all SQLite work there, commit the finished file back via device_commit_files. Verify by sha256 on both sides.

**Evidence:** Reproduced 2026-08-23 running utils/repair_outcomes_and_dupes.py --apply over the mount.

**ENFORCED** — blocks: `env:device_mount`, `tool:sqlite_write`

#### `#3` The +20%/-10% bracket is EV-neutral and mis-calibrated for low-volatility names

*2026-08-23 · VERIFIED · validated* · `exits` `sizing` `do-not-repeat`

Gambler's ruin on a driftless asset: P(take-profit first) = 10/(10+20) = 33.3%, so EV = (1/3)(+20%) + (2/3)(-10%) = 0.00% before costs. The bracket contributes nothing; all expectancy must come from the signal. Worse, it was tuned on high-vol momentum names. On a 20%-annualised-vol instrument the -10% stop is 8.1 sigma away (14% chance of touch in 30d) and the +20% target is 16.2 sigma away (0.3% chance) — the take-profit is decoration. Express barriers in multiples of realised daily sigma, with a floor at the nearest structural level, not as fixed percentages.

**Evidence:** First-passage probabilities computed from 20-day realised vol; verified against REFI (19.7% ann., 1.24%/day).

***re-test when:** barriers re-expressed as multiples of realised daily sigma*

**ENFORCED** — blocks: `config:bracket_20_10`

#### `#2` Roll-up/component reconciliation does not work — use grain separation instead

*2026-08-23 · VERIFIED · validated* · `insiders` `architecture` `do-not-repeat`

Attempted to reconcile OpenInsider cluster roll-up rows against the individual Form 4 rows they summarise. Only 4 of 352 roll-ups reconcile exactly; 343 are unexplainable. Root cause: the individual views (collect_ceo_cfo_buys, collect_insider_purchases) only scrape officers above a dollar floor, so the roll-up's other buyers were never collected and there is no complete component set to reconcile against. Do not re-attempt this. The working approach is grain SEPARATION — totals come from exactly one grain, never a cross-grain sum.

**Evidence:** Measured across the full insiders table 2026-08-23. See src/analysis/insider_grain.py module docstring.

*measured at n=352 · **re-test when:** OpenInsider exposes a buyer-count column on the cluster view*

**ENFORCED** — blocks: `approach:rollup_reconciliation`

#### `#1` velocity_spike entries have negative 30-day alpha — do not trade them long

*2026-08-23 · VERIFIED · validated* · `edge` `velocity` `do-not-repeat`

After removing split-contaminated outcomes and deduplicating, velocity_spike shows a 30-day median of -7.50% against SPY's +0.23% over the same window: -7.73pp of alpha across n=43. The 5-day median is mildly positive (+4.06% vs SPY +1.73%), so the signal front-runs nothing and mean-reverts hard. Mechanism: every 'combined' signal on 2026-08-21 fired on a name that had ALREADY moved 3-15% that same session (HOOD +13.7%, SLS +15.4%, MSTR +6.1%). Entry is after the move is complete. If this trigger is kept, test it as a fade or short, not a long.

**Evidence:** Corrected edge table, docs/2026-08-29_signal_validation_learnings.md §3. n=43 deduped, split-guarded.

*measured at n=43 · **re-test when:** n>=100 velocity_spike outcomes across >=20 independent observation dates*

**ENFORCED** — blocks: `trigger:velocity_spike`, `action:buy`

---

## Validated findings

*Measured results with evidence attached.*

#### `#52` 2026-11-22 check: shadow-arm pre-registered test reaches 23 matured dates -- ALL THREE ARMS FAIL (significantly negative excess vs SPY and T-bills); daily pipeline silently down for a month, root cause traced to the data-and-finance -> finance folder rename breaking the Windows Scheduled Task's baked-in working directory

*2026-11-22 · VERIFIED · validated* · `shadow-arms` `methodology` `pipeline` `infra` `task-scheduler` `edge`

Manual check after a ~5 week gap (last entry #51, 2026-10-16). Two findings:

(1) SHADOW-ARM VERDICT, now conclusive: `python -m src.analysis.shadow_arms report` shows 23 independent matured signal dates (369 trades), crossing #49's pre-registered >=20-date bar for the first time. All three frozen arms FAIL: A_control_-10_20_30 ret/trade -0.19%, excess-over-SPY/date -1.77 (t -2.73), excess-over-T-bill/date -1.05 (t -2.05); B_-15_20_30 ret/trade +0.00%, excess-over-SPY -1.90 (t -2.45), excess-over-T-bill -1.03 (t -1.75); C_-20_30_30 ret/trade -0.41%, excess-over-SPY -2.21 (t -2.50), excess-over-T-bill -1.31 (t -1.84). These are not 'insufficient evidence' results -- the t-stats are negative and past the |t|>=2.0 bar in the wrong direction, i.e. the control configuration measurably UNDERPERFORMS both benchmarks over this sample, not merely 'not yet proven to beat them'. Control arm by signal type (date-level excess vs SPY): combined -1.37 (19 dates), velocity_spike -1.35 (19 dates), insider_cluster +4.13 (9 dates, se 3.61 -- noise exceeds signal, consistent with #51's small-sample read), news_sentiment_bullish -10.37 (1 date, uninterpretable). The naive per-trigger edge query now agrees in direction for the first time (prior checks had naive and rigorous measures disagreeing, see #50): velocity_spike trade-weighted avg fwd_10d -1.20% (31 dates), combined -2.28% (31 dates), both negative, consistent with the shadow-arm FAIL rather than contradicting it. CONCLUSION: this directly answers #49's open question and is strong evidence AGAINST guard #19 ever being lifted for these specific arm configurations -- not just 'not enough data yet'. Per #49's own pre-registration terms, these three arms are not to be retuned after looking; any further attempt needs a new arm with a new name and does not inherit this evidence. That is a calibration decision for a human, not something to act on here.

(2) PIPELINE SILENTLY DOWN FOR A MONTH: pipeline_runs' last row is id=47, started_at=2026-10-23T18:30, status='ok', notes='signals=6' -- no run since, no error in logs/pipeline.log (last write 2026-10-23T18:35:40 UTC, clean completion, no exception). Root cause traced, not just observed: the connected folder's parent was renamed from 'data-and-finance' to 'finance' sometime after that last run -- confirmed because run #47's own dashboard path, logged at the time, still reads 'C:\\Users\\edk7c\\ENGINEERING-PROJECTS\\ACTIVE-PROJECTS\\data-and-finance\\stock-trader\\reports\\...'. utils/register_daily_task.ps1 registers the Windows Scheduled Task 'StockTrader-DailyPipeline' with `-WorkingDirectory $projectRoot`, where $projectRoot is resolved to an absolute path ONCE at registration time and baked into the task definition -- Windows Task Scheduler stores this as a static string, not a live reference. The rename would silently invalidate that stored WorkingDirectory: the task fires on schedule but can't resolve its working directory, so main.py never launches and nothing is written to pipeline.log or pipeline_runs -- exactly matching the symptom (one month of total silence, zero error rows, zero exceptions). This is a [DERIVED] diagnosis from two VERIFIED facts (the old path in run #47's own log output, and the ps1 script's registration-time path binding), not confirmed directly -- this Cowork session's device-bridge shell is a Linux VM on KunzPrime and cannot query Windows Task Scheduler (schtasks) to check the registered task's actual state. Consequence: the paper book has been frozen at exactly 40/40 open positions (the max_open_positions cap) since the Oct 23 run, zero closes or new entries since -- a downstream symptom of (2), not a separate bug. Fix needs action on KunzPrime, outside this bridge's reach: re-run `pwsh -File utils/register_daily_task.ps1` (or manually correct the Task Scheduler entry's working directory) to re-point it at the new 'finance' path, then confirm the next weekday 6:30pm run actually appears in pipeline_runs.

**Evidence:** python -m src.analysis.shadow_arms report --db data/sentiment.db --immutable, 2026-11-22: 23 dates/369 trades, all 3 arms verdict=FAIL (full output in session transcript); edge-by-type sqlite query same session: velocity_spike n=413/31 dates avg -1.20%, combined n=192/31 dates avg -2.28%, insider_cluster n=17/10 dates avg +2.74%, news_sentiment_bullish n=9/3 dates avg +2.61%; pipeline_runs id=47 started_at=2026-10-23T18:30:05, status=ok, notes='signals=6' (most recent row, checked via sqlite3 ro/immutable); logs/pipeline.log last write 2026-10-23T23:35:40 UTC (stat -c %y), tail shows clean completion referencing path '...ACTIVE-PROJECTS\data-and-finance\stock-trader\reports\...'; utils/register_daily_task.ps1 `-WorkingDirectory $projectRoot` with $projectRoot = Split-Path -Parent $PSScriptRoot (resolved once at registration); paper_trades status counts: closed=138, open=40, void_duplicate=13, void_zero_shares=1, all 40 open entry_date <= 2026-10-23; Robinhood account 651470783: $197.12 cash, zero positions, zero orders since 2026-10-16 (guard #19 unaffected, still BLOCKED).

*measured at n=23 · **re-test when:** Pipeline: pipeline_runs shows a new row after the Task Scheduler working directory is corrected on KunzPrime. Shadow arms: these 3 frozen arms are closed out by this result per #49's own pre-registration terms (no retune); any further attempt needs a new arm with a new name and fresh pre-registration.*

#### `#50` 2026-10-12 check: naive per-trigger edge crosses the #19 20-date bar but the project's own rigorous shadow-arm test does not; insider_cluster signal generation has been silently dead for a month; repo is no longer a git submodule

*2026-10-12 · VERIFIED · open* · `edge` `methodology` `reliability` `insider-cluster` `git` `infra`

Manual check after a ~3.5 week gap (last entry #49, 2026-10-03). Three findings:

(1) EDGE: raw per-trigger edge-by-type query now shows velocity_spike at 21 independent dates (n=292, trade-weighted avg fwd_10d +0.75%, hit 46.2%) and combined at 21 dates (n=120, avg -2.44%, hit 40.0% -- inverted from +1.32%/60.9% on 2026-09-17). Total independent dates across all types: 25, crossing the >=20 bar in ledger #19's retest_when for the first time. HOWEVER this is trade-weighted, not date-weighted, and has no benchmark adjustment. The project's own pre-registered shadow-arm test (#49, src/analysis/shadow_arms.py, date-level evidence, equal-weight, excess over SPY and T-bills) is the more rigorous instrument here and it disagrees: at 14/20 matured signal dates (still INSUFFICIENT), all three frozen arms show NEGATIVE date-mean excess over both SPY (-1.72 to -1.26 pts) and T-bills (-0.85 to -0.09 pts), none near t>=2.0. The control arm's own breakdown by signal type shows velocity_spike's date-level excess-over-SPY is -1.60% (10 dates) and combined's is -2.10% (10 dates) -- both negative once market drift is netted out, despite looking positive/less-negative in raw per-trade terms. insider_cluster shows +6.43% excess (7 dates) but se=4.27 (noise exceeds signal). Conclusion: the apparent 20-date crossing in the naive query does NOT constitute 'measured edge' by the project's own more careful standard -- guard #19 staying in force is correct, not just cautious. Full matured set for the shadow-arm test is expected ~2026-10-19 per #49's retest_when; that is the number to check next, not the naive one. Report: `python -m src.analysis.shadow_arms report --db data/sentiment.db --immutable`.

(2) INSIDER_CLUSTER GENERATION GAP, now confirmed ongoing for a month: zero rows in `signals` with signal_type='insider_cluster' and date(created_at) > 2026-09-14 (verified again today, same symptom #49 flagged as 'OPEN, NOT INVESTIGATED' on 2026-10-03). The upstream `insiders` table is NOT stalled -- 151 new rows since 09-14, latest trade_date 2026-10-07 -- so the break is specifically in the cluster-buy signal-generation step, not data collection, and it fails silently (no pipeline_runs row has ever gone to status != 'ok' over this period). This directly undermines the insider_cluster edge numbers reported in #47/this check: its 17-signal/10-date sample is stale and has not grown in a month while the underlying data needed to grow it kept arriving. Needs investigation in src/signals/generator.py's insider_cluster path; not attempted this session (read-only check).

(3) GIT STRUCTURE CHANGED: this repo is no longer a git submodule. `.git` is now a plain directory (confirmed via `cat .git` -> 'Is a directory', `git rev-parse --git-dir` -> `.git`); the previously-documented GIT_DIR/GIT_WORK_TREE workaround (CLAUDE.md, added 2026-09-18 per ledger #48) is now obsolete and was corrected in CLAUDE.md this session -- annotated, not deleted, per the historical-preservation rule. Exact conversion date/cause unknown (not recorded in git log; this was presumably done directly on KunzPrime, outside any Claude Cowork session, since this session has no record of doing it). Also noted in passing: src/analysis/shadow_arms.py and tests/test_shadow_arms.py (the actual shadow-arm module, live and running in the pipeline since 2026-10-03 per #49) are still untracked/uncommitted 9 days later, alongside modified-but-uncommitted CLAUDE.md, main.py, and the ledger files -- flagging, not fixing; no commit made this session per standing no-commit-without-ask practice. Robinhood MCP connector was disconnected for this session's turn, so the account-sanity section of the standard template could not be run this check.

**Evidence:** sqlite3 edge-by-type and date-level queries against data/sentiment.db (ro,immutable) 2026-10-12; `python -m src.analysis.shadow_arms report --db data/sentiment.db --immutable` output same session; insiders table COUNT(*) WHERE trade_date > '2026-09-14' = 151, MAX(trade_date) = 2026-10-07; signals table COUNT(*) WHERE signal_type='insider_cluster' AND date(created_at) > '2026-09-14' = 0; `cat .git`, `git rev-parse --git-dir`, `ls -la $HOME/mnt/modules--data-and-finance--stock-trader` (empty) same session; `git status --short` showing CLAUDE.md/main.py/ledger files modified and shadow_arms.py/test_shadow_arms.py untracked, same session.

*measured at n=25 · **re-test when:** shadow-arm report shows >=20 matured dates per arm (expected ~2026-10-19) AND a passing verdict on at least one arm*

#### `#38` Raising max_open_positions to 40 (#34) mostly added velocity_spike exposure, not insider_cluster/news_sentiment_bullish

*2026-09-03 · VERIFIED · validated* · `paper-trading` `velocity` `capacity` `review`

Reviewed 2026-09-03 at user request to rethink next action. Paper book is now full (40/40 open slots, the new cap from #34). Overall closed-trade P&L across all 33 closed paper trades: 33.3% win rate, avg return_pct -0.98%, total pnl -394.36 dollars (17 stop_loss exits avg -10.09%, 7 take_profit avg +20.0%, 9 time_limit avg -0.09%). By dominant signal_types on CLOSED trades: velocity_spike-only 19 trades avg -2.09% (58% of all closed volume); insider_cluster-only 7 trades avg +3.37%; news_sentiment_bullish-only 4 trades avg +3.46%. create_paper_trade() admission (src/trading/paper_trading.py) gates only on conviction, capacity, and one-open-per-ticker -- it is blind to which trigger produced the signal. Because velocity_spike fires far more often than insider_cluster or news_sentiment_bullish (108 vs 15 vs 9 signals generated all-time), it naturally dominates admission once conviction clears the floor. This is NOT a code bug: #29 already established paper trading is deliberately not gated by guard.py so it can keep re-testing entry #1's velocity_spike finding out-of-sample. And it IS re-testing it: the fresh -2.09% avg / 33.3%-win-rate realized paper result on new calendar dates (8/19 through 9/2) points the same direction as #1's original -7.73pp/n=43 finding from 2026-08-23, which is reassuring methodologically -- but it also means the #34 capacity increase, justified purely by slot-count vs signal-volume math, ended up buying mostly more confirmation of an already-known-bad trigger rather than more data on the two triggers actually gating decision #19 (insider_cluster at 5/20 independent dates, news_sentiment_bullish dormant since 2026-08-19). Flagging as a live decision point rather than fixing unilaterally: changing admission to bias slots toward under-sampled promising triggers touches paper_trading.py, main.py and their tests (3+ files) -- left for explicit user direction per the >=3-file pause trigger, not implemented this turn.

**Evidence:** data/sentiment.db paper_trades table, queried 2026-09-03T16:4x UTC: closed n=33, GROUP BY signal_types and exit_reason; src/trading/paper_trading.py create_paper_trade() read directly, no trigger-type gating found; entry #1 and #29 cross-referenced

#### `#29` Paper trading is intentionally NOT gated by guard.py -- it is how blocked triggers reach retest_when

*2026-09-02 · VERIFIED · validated* · `architecture` `paper-trading` `guard`

Observed 2026-08-31 scheduled run (logs/pipeline.log:4077-4084): main.py's ledger pre-flight logged '[LEDGER] 3 velocity_spike signals have a recorded failure against them: TSLA, AMZN, VOO', then src.trading.paper_trading opened paper positions in TSLA and AMZN anyway. This is NOT a bug and should not be fixed. Two-tier design (see #23, #26): guard.py hard-blocks only at the real-money chokepoint (journal.open_trade, action:live_trade). Signal generation and paper trading are advisory-only by design -- if paper trading also refused entry #1's flagged triggers, velocity_spike could never accumulate the >=20 independent observation dates its own retest_when requires, and the block would calcify permanently instead of being re-testable. Confirmed no automated code path calls place_equity_order or journal.open_trade -- grepped logs/pipeline.log for place_equity/live_trade/real, zero matches across all runs to date.

**Evidence:** logs/pipeline.log lines 4077, 4081-4082 (2026-08-31 18:37:42 run)

#### `#28` REFI trade closed: predicted near-flat exit realized almost exactly (n=1)

*2026-09-02 · VERIFIED · validated* · `execution` `calibration` `REFI`

Journal entry #1 closed against the real fill: exit order 6a936499 filled 2026-08-31T13:30:00Z (Monday open) at $10.69 (better than the $10.55 limit), entry $10.85, 18 sh, held 6 days. Realized -$2.88 / -1.47%. Compared to the prior recorded in journal.py BEFORE the outcome was known (2026-08-24, at trade open): most_likely='time-based exit near flat' -- matches. p_stop_30d=0.14 was never tested since the stop was cancelled and replaced with a manual limit exit before 30 days elapsed or any stop trigger fired. stated_edge=null -- confirmed; no edge was claimed going in and none showed up in the outcome. This is n=1, a single trade proves nothing about the pipeline's edge -- it only confirms the journal/calibration mechanism itself works end to end (prior recorded before outcome, outcome scored against prior after). Do not read this as validating or invalidating insider_cluster.

**Evidence:** live_trades id=1, broker_order_id 6a8cd230-bf1c-498a-a40c-43c205b0f3e3, exit_order_id 6a936499-0d8d-4df3-9769-097f04e22576, sentiment.db

*measured at n=1 · **re-test when:** n/a -- single-trade calibration check, not a statistical claim*

#### `#25` Findings need falsifiability metadata or they calcify into dogma

*2026-08-29 · DERIVED · validated* · `memory` `methodology`

A bare conclusion like 'velocity_spike has -7.73pp alpha' hardens into a rule nobody re-tests. Entries now carry sample_n and retest_when, so every enforced block states the sample it rests on and the condition that overturns it. #1 is enforced at n=43 and re-opens at n>=100 across >=20 independent dates. This matters most for a system whose whole job is to re-measure as the sample grows.

**Evidence:** memory.py annotate; rendered in LEDGER.md and surfaced by guard.py explain().

#### `#18` Stop placement should be set against structural levels, not round percentages

*2026-08-29 · DERIVED · validated* · `exits` `sizing`

A -10% stop on REFI landed at $9.77 — eight cents above the 52-week low of $9.69, a level tested four weeks earlier. Widening to $9.55 (below the low) LOWERED expected loss despite raising the loss-if-hit, because it removed the probability of being knocked out by an ordinary retest: 20.5% x -$19.44 = -$3.99 versus 11.6% x -$23.40 = -$2.72. Also account for the ex-dividend drop: a $0.47 dividend on a $10.69 stock mechanically moves price 4.4% toward the stop, and the stop cannot tell that is not a loss.

**Evidence:** First-passage probabilities over 30 trading days at 1.24% daily sigma.

#### `#17` A dividend is not added return over a short window — the ex-date drop offsets it

*2026-08-29 · DERIVED · validated* · `methodology` `income` `correction`

Initially framed REFI's 17.6% yield as '+4.3% per quarter' on the position. That is wrong. On the ex-date you receive the cash AND the share price drops by approximately the same amount; net effect that day is zero. A high yield is only real return if the price holds up across quarters. Correcting this materially weakened the REFI case after the position was already open — the yield was found after selection, not before it. Lesson: pull dividend and credit profile BEFORE selecting, not after.

**Evidence:** $0.47/sh on 18 sh = $8.46 cash; simultaneous price drop 18 x $0.47 = $8.46.

#### `#16` The execution path works: signal to fill to automated stop to exit, fully auditable

*2026-08-29 · VERIFIED · validated* · `execution` `robinhood`

Validated end to end: grain-verified cluster -> review_equity_order -> place_equity_order -> fill -> scheduled task read the ACTUAL fill price and derived the stop from it (not the estimate) -> stop revised on new analysis -> exit placed. Every step is recoverable from order ids and placed_agent='agentic' filtering. This half of the system is trustworthy. One unexplained detail: the scheduled task's stop was created ~10.5 hours after its trigger time; outcome was correct, cause unknown.

**Evidence:** Orders 6a8cd230 (buy), 6a8e3027 (stop @ 9.77), 6a936330 (stop @ 9.55), 6a936499 (exit).

#### `#14` Bar coverage gates the acquisition-channel test

*2026-08-24 · VERIFIED · validated* · `data-integrity` `bars` `insiders`

The channel test needs a price bar for the trade date. With only signal+trade tickers in the spine it reached 23 of 401 Form 4 rows (5.7%). Widening the bar-backfill universe to include insider tickers (160 -> 452) raised coverage to 396 of 405 and exposed 63 contaminated rows instead of 4. Rows without a bar stay 'unverified' and cannot be checked — BABA's apparent $15.3M cluster was priced at $14.24 against a ~$119 ADR (that is the Hong Kong listing) and was caught by eye, not by the classifier.

**Evidence:** get_signal_and_trade_tickers() now unions the insiders table; docstring records the 23/401 measurement.

#### `#13` The Robinhood MCP has no OCO — one exit order claims all the shares

*2026-08-24 · VERIFIED · validated* · `execution` `robinhood` `architecture`

There is no bracket/OCO order type in the tool surface. A protective stop and a take-profit limit cannot coexist on the same shares: whichever is placed first sets shares_held_for_sells to the full quantity and shares_available_for_sells to 0. Any change to the exit plan must begin with cancelling the existing order. Consequence: the paper engine's +20/-10 bracket cannot be reproduced live, and live results will diverge from backtest on exit behaviour alone.

**Evidence:** Observed directly on the REFI position: 18 shares held_for_sells with the stop open, 18 available after cancelling.

#### `#10` The insider_cluster edge was manufactured by the duplicate rows — sample collapsed 6 to 2

*2026-08-23 · VERIFIED · validated* · `edge` `insiders`

Re-running the historical insider_cluster signals through grain and channel filtering drops four of six, and EVERY large winner is among them: AMC +26.49% (one buy, counted twice), SOFI +17.38% and +13.51% (three buys, all Anthony Noto), CIA +2.35% (four buys, all Jon Stenberg). The two survivors — GO and NKE — are the only ones with genuine multi-insider cluster filings, and their 30-day median is +1.83% against SPY's +0.23%. Verified this is not retrospective data loss: every dropped ticker still has all its rows; they are one person's repeat buying that row-counting read as a cluster.

**Evidence:** docs/2026-08-29_signal_validation_learnings.md §3.

---

## Fixes applied

*Defects found and corrected, with what proved them.*

#### `#51` CORRECTION of #50: insider_cluster signal generation is NOT broken -- it works as designed. Real bug fixed: get_recent_insiders() silently dropped row_grain/acquisition_channel/acquisition_code/insider_count

*2026-10-16 · VERIFIED · validated* · `insiders` `fix` `methodology` `correction`

Full investigation of the gap flagged in #50 ('insider_cluster signal generation has been silently dead for a month'). That framing was wrong and is corrected here. What actually happens:

ROOT CAUSE FOUND AND FIXED: src/database/queries.py::get_recent_insiders() SELECTed only 10 of the insiders table's 16 columns, omitting row_grain, acquisition_code, acquisition_channel, and insider_count -- all four added 2026-08-23/09-02 (src/analysis/insider_grain.py) and populated correctly by insert_insiders() the whole time (verified: 38 off_market_suspected / 340 open_market / 26 price_anomaly / 772 unverified rows exist with real classifications historically). Because the dict get_recent_insiders() builds never had those keys at all (not None -- absent), every call into evaluate_cluster() was silently forced down the 'legacy pre-2026-09-02' fallback path: buyer_count floored at min_insiders instead of the real OpenInsider 'Ins' count, and acquisition_channel-based exclusion of off-market fills (the Intel-at-strike-price problem insider_grain.py exists to solve) was completely inert, for every row, regardless of age. This is a real, unambiguous bug, now fixed (queries.py, 4 lines added to the SELECT and 4 keys added to the output dict; CRLF preserved, 299/23 CRLF/LF-only before and after). Verified end-to-end against live data post-fix: 7 tickers in the current 14-day window now report buyer_count_exact=True with their real OpenInsider counts (BORR/BPRE=3, INBX/ONMD/RTSN/SWZ=2, AGMB=3) instead of a floored guess. The fires/no-fires boolean outcome for these 7 specific tickers is UNCHANGED (none had insider_count < min_insiders or an off-market exclusion in this window) -- so this fix improves evidentiary precision but, on today's data, does not by itself change which signals get generated. Added 3 regression tests (tests/test_database_models.py) covering the round trip, legacy-row graceful defaults, and the full get_recent_insiders->evaluate_cluster chain with a real 22-buyer-cluster fixture. Full suite: 351 passed, 1 skipped (up from 348 -- the three new tests), ast.parse clean.

WHY insider_cluster STILL hasn't fired standalone since 2026-09-14, and why that is NOT a bug: generator.py gives insider_cluster a flat +25 conviction contribution regardless of cluster size, against a minimum_conviction floor of 40 (config.yaml: 'was 15 - honest reporting floor'). This is a DELIBERATE, ALREADY-TESTED design: ledger #12's companion fix was explicitly 'reachable is necessary but not sufficient -- fires end-to-end once it can also pick up a second trigger' (see tests/test_signals.py::test_generate_signals_insider_only_ticker_clears_production_conviction_floor, which already demonstrates and locks in this exact tradeoff). main.py's Step 2b correctly builds technical_data over the full insider-inclusive ticker universe every single run (confirmed in logs/pipeline.log: 20-50 insider-only tickers get technical analysis every day for the past month, e.g. 2026-10-15: 'Technical analysis for 120 tickers (21 insider-only)'). Directly tested the 4 tickers from #50 (INBX, RTSN, ONMD, AGMB) against the real TechnicalAnalyzer: all have non-trivial technical_score (35-60) but NONE cross the specific boolean thresholds for technical_breakout/rsi_oversold/golden_cross, so none pick up a second trigger, so none clear 40 (25 + score*0.15 tops out around 31-34). This is bad luck/market conditions over the past month, not a malfunction -- the architecture is working exactly as the 2026-08-24 fix intended.

DECISION: did NOT change the minimum_conviction floor or give insider_cluster a size-scaled conviction weight. Either would override an existing, tested, deliberate design decision (the 40-point floor and the flat +25 weight) with an invented formula with no empirical calibration behind it -- exactly the kind of non-surgical, un-asked-for methodology change this project's own pre-registration discipline (see #49, shadow_arms.py) argues against. If more standalone insider_cluster signal volume is wanted, that is a calibration decision for a human to make explicitly (lower minimum_conviction globally, raise insider_cluster's specific weight, or add a value/count-scaled bonus), not something to silently decide inside a bug-fix pass.

NEW OPEN FINDING, not fixed this pass: acquisition_channel classification has not been applied to any insiders row collected after 2026-09-14 -- all 178 such rows show 'unverified', versus a real historical mix of open_market/off_market_suspected/price_anomaly/unverified for older rows. src/analysis/insider_grain.py's channel logic is sound (tested, tests/test_insider_grain.py all pass); the classification itself appears to only ever have been run as a one-time batch (utils/backfill_acquisition_metadata.py) against pre-existing rows, never wired into the live openinsider.py collector for new rows. Now that get_recent_insiders() actually surfaces acquisition_channel (this fix), every new row will read as 'unverified' (still COUNTABLE, so no change in fires/no-fires today) until someone decides how to wire the classifier into live collection -- a design choice (per-row at collection time vs. a periodic backfill call from main.py) left open for the user, not decided here.

**Evidence:** src/database/queries.py get_recent_insiders() before/after diff; tests/test_database_models.py 3 new tests, full suite 351 passed 1 skipped; live verification: evaluate_cluster() against db.get_recent_insiders(days=14) post-fix, 7 tickers fire with buyer_count_exact=True (BORR,BPRE,INBX,ONMD,RTSN,AGMB,SWZ); logs/pipeline.log Step 2b lines 2026-09-28 through 2026-10-15 showing 20-50 insider-only tickers get technical analysis every run; direct TechnicalAnalyzer.analyze_ticker() calls against INBX/RTSN/ONMD/AGMB showing technical_score 35-60 but zero breakout/rsi/golden_cross triggers; tests/test_signals.py::test_generate_signals_insider_only_ticker_clears_production_conviction_floor (pre-existing, already passing, documents the deliberate design); config/config.yaml:64 'minimum_conviction: 40  # was 15 - honest reporting floor'; acquisition_channel distribution query: all-time {off_market_suspected:38, open_market:340, price_anomaly:26, unverified:772} vs. post-2026-09-14 {unverified:178}.

***re-test when:** a human decides whether/how to raise insider_cluster standalone signal volume (lower minimum_conviction, raise its weight, or scale by evidence), or acquisition_channel classification gets wired into live collection*

#### `#46` Pipeline self-heals stuck pipeline_runs rows: reconcile_stale_pipeline_runs() added

*2026-09-05 · VERIFIED · validated* · `reliability` `pipeline` `fix`

Implements the reliability gap identified in #44 (2026-09-03 run stuck at status='running' forever). Database.reconcile_stale_pipeline_runs(stale_seconds=1800) added to src/database/models.py, called from main.py's run_pipeline() immediately after db.initialize() and before start_pipeline_run() creates the new row. On each run it finds pipeline_runs rows still status='running' with started_at older than stale_seconds (default 1800s / 30min) and marks them finished_at=now, status='interrupted', with an explanatory note. 1800s was chosen to match utils/register_daily_task.ps1's existing Task Scheduler ExecutionTimeLimit of 30 minutes -- a row still 'running' past its own scheduled time limit was killed externally, not still in progress. This is a pure DB-reconciliation fix, not a subprocess watchdog: Task Scheduler already bounds the worst case by killing a hung process at 30 minutes, so no re-registration of the scheduled task is needed -- the fix activates automatically the next time main.py runs. 3 new tests added to tests/test_database_models.py (heals an old running row; leaves a genuinely-recent running row alone; never reclassifies an already-finished ok/error row). Full suite: 329 passed, 1 pre-existing skip (up from 326). Both models.py and main.py are Windows CRLF; edited via binary-safe rb/wb replace with CRLF count verified before/after (models.py 1079->1109, main.py 813->818, 0 LF-only leaks in either), ast.parse confirmed clean on both. Attempted to also manually heal the currently-stuck live row (id=11, data/sentiment.db) immediately rather than waiting for the next scheduled run: staged the live DB (22,212,608 bytes) into the cloud container, applied the identical UPDATE there (row 11 -> status='interrupted', finished_at=2026-09-05T20:55:19, integrity_check ok both before and after), but device_commit_files rejected writing it back with 'file exceeds 20MB per-file commit limit' -- confirms the risk flagged in #44's session notes. Checked whether VACUUM could shrink it under the cap first: PRAGMA freelist_count returned 0 (zero free pages, file is fully packed), so VACUUM would not have helped. Did not pursue further workarounds (e.g. raw byte-patching the live file over the device mount, which bypasses SQLite's transaction/locking model entirely and risks corruption) given the fix is self-healing by design: row 11 will be automatically reconciled to status='interrupted' the very next time the real scheduled task runs main.py, with zero further action needed. Code changes committed to git in the same commit as this ledger entry; the live DB itself was left untouched by this session (still shows row 11 as 'running' until that next run).

**Evidence:** src/database/models.py:688 reconcile_stale_pipeline_runs(); main.py:250 call site; utils/register_daily_task.ps1 ExecutionTimeLimit=30min; pytest tests/ -q -> 329 passed, 1 skipped; device_commit_files error 'file exceeds 20MB per-file commit limit' on data/sentiment.db (22,212,608 bytes); PRAGMA freelist_count=0 on that file

#### `#43` Sentiment collection top_n raised 20->50 and wired to config (was a dead, hardcoded-20 knob despite gui.py exposing it)

*2026-09-04 · VERIFIED · validated* · `fix` `sentiment` `config` `dead-code`

Implements the user's #41 'widen partially' decision. main.py line ~272: 'top_tickers = list(tracked_tickers)[:20]' was a hardcoded literal -- it never read config['collection']['alphavantage']['top_n'], even though gui.py line 396 exposes exactly that field as a user-adjustable 'Top N Tickers' control (range 1-100). That made the GUI control a no-op: changing it in config.json/config.yaml did nothing. Fixed by reading config.get('collection', {}).get('alphavantage', {}).get('top_n', 20) into a new alpha_top_n local, defaulting to the old hardcoded value of 20 if the key is ever absent (config validation currently guarantees it is present). config/config.yaml collection.alphavantage.top_n raised 20 -> 50 with an inline comment. This widens both collect_alphavantage() and collect_vader() (both take top_tickers) from the top 20 to the top 50 velocity-tracked tickers by 7-day mention count -- roughly 2.5x the sentiment API/scrape volume, not the ~8x a full widen to 163 tickers would have cost. Insider-only tickers remain excluded (tracked_tickers is derived from mentions/velocity, not from OpenInsider) -- the user was told this tradeoff explicitly before choosing this option over the other two. Both files are Windows CRLF; edited via binary-safe rb/wb replace, CRLF count verified before/after (main.py 812->813, +1 line as expected; config.yaml 77->77, same line count). ast.parse(main.py) and yaml.safe_load(config.yaml) both confirmed valid post-edit. Full test suite re-run: 326 passed, 1 pre-existing skip (unchanged from before this edit) -- no test exists that pins this specific line, none needed given the change is a 2-line, backward-compatible-default config lookup.

**Evidence:** main.py lines 271-273; config/config.yaml collection.alphavantage.top_n=50; gui.py:396 confirms the previously-dead config knob; pytest tests/ -q -> 326 passed, 1 skipped

#### `#36` Insider clusters can now signal without mention chatter -- generate_signals() iterates the union of tickers

*2026-09-02 · VERIFIED · validated* · `architecture` `insiders` `fix`

Correction of #31: that entry's detail text was garbled by an accidental shell backtick-substitution when it was recorded (the word 'prices' between backticks was stripped to blank by bash). Same fix, clean text. src/signals/generator.py: changed the main loop from iterating velocity_data.keys() only to iterating the union of velocity_data.keys() and insider_data.keys(), with vel/price/tech/sentiment all defaulting via .get(ticker, {}) instead of direct indexing (the old code would KeyError on velocity_data[ticker] for an insider-only ticker). Necessary but NOT sufficient on its own: insider_cluster contributes a flat 25 conviction points against the production 40-point floor (config/config.yaml thresholds.minimum_conviction), so a companion fix was required in main.py -- technical_data and sentiment_data were ALSO scoped to velocity_data.keys() only, so a cluster-only ticker had no second trigger available to clear 40. Widened both to the same union (technical_data is DB-only / zero API cost per its own docstring; sentiment_data merge just re-keys already-fetched dicts, also free). Also added a price fallback (Database.get_latest_bar_closes, reading the free price_bars table) for tickers the Finnhub-backed prices table does not cover, and reused it for paper-trade entry pricing too (that was a second, separate Finnhub-only lookup that would have silently dropped every insider-only paper trade candidate even after signal generation was fixed). Verified against the LIVE database, read-only, 2026-09-02: union was 160 tickers (100 velocity + 60 insider-only after dedup), and PRTS fired (insider_cluster + technical_breakout, conviction 59) -- a signal that was structurally impossible before this fix. 15 new tests added across test_signals.py and test_database_models.py; full suite 327 passed, 1 pre-existing skip.

**Evidence:** src/signals/generator.py, main.py Step 2b/3, src/database/models.py get_latest_bar_closes; live read-only run 2026-09-02 produced PRTS conviction 59

#### `#33` ownership_change_pct was stored as a raw share count, not a percent -- column-detection substring collision

*2026-09-02 · VERIFIED · validated* · `insiders` `data-quality` `fix`

Discovered while investigating #21 (not previously known/logged). _detect_column_map's pattern list for ownership_change_pct included the bare word 'owned', which is a substring of OpenInsider's 'Owned' header (raw shares owned) that sits ONE COLUMN BEFORE the real 'DeltaOwn' (percent) header on every OpenInsider table -- cluster AND non-cluster alike. First-match-wins column detection bound ownership_change_pct to the wrong column. Confirmed against the live DB before fixing: stored values included 3225.0, 112416.0, 27505335.0 -- physically impossible as percentages. Impact was LATENT, not live: grepped every consumer, ownership_change_pct is stored and read back (models.py/queries.py) but never used by any signal, filter, or threshold, and is not rendered in any report/dashboard template -- zero signals or trades were affected. Fix: removed the bare 'owned' pattern, kept the more specific 'delta-own'/'own change'/'ownchange'/'%own' variants. Verified live 2026-09-02: LILA now parses to 12.0 (was 36086707.0).

**Evidence:** src/collectors/openinsider.py _HEADER_PATTERNS; live DB rows before fix (ticker RHLD=3225.0, OPFI=27505335.0); grep confirmed zero downstream consumers

#### `#32` Cluster size is no longer blind -- OpenInsider's own 'Ins' column is now captured and used

*2026-09-02 · VERIFIED · validated* · `insiders` `fix` `precision`

Checked live against openinsider.com 2026-09-02 (not assumed): the latest-cluster-buys table header is ['X','Filing Date','Trade Date','Ticker','Company Name','Industry','Ins','Trade Type','Price','Qty','Owned','DeltaOwn','Value',...] -- 'Ins' is the real buyer count (live sample: LILA=5, UAMY=3, GO=2). The collector never captured it. Added exact-text column detection (not substring -- 'ins' is also a substring of 'insider name' on the non-cluster tables) and store it as insiders.insider_count (new column, idempotent migration via Database._ensure_column, live sentiment.db migrated 2026-09-02, 861 existing rows unaffected -- NULL for all of them, they predate this fix and cannot be backfilled without re-scraping). evaluate_cluster() now uses it: rollup buyer_count is the real count when available (ClusterVerdict.buyer_count_exact=True, note drops the '+' hedge), and the min_insiders fires-gate applies to rollups too (a hypothetical Ins=1 rollup would not fire) rather than firing on bare roll-up presence. Legacy rows (insider_count=NULL) keep the OLD behavior exactly -- presence-based firing, buyer_count floored at min_insiders -- so no historical verdict is silently reclassified. 5 new tests in test_insider_grain.py, 2 in test_collectors_detailed.py (live-fixture based, not network-dependent).

**Evidence:** src/collectors/openinsider.py (_detect_column_map, _scrape_table), src/analysis/insider_grain.py (evaluate_cluster); live fetch 2026-09-02 http://openinsider.com/latest-cluster-buys

#### `#27` Memory system covered by 17 tests, including two regressions from its own build

*2026-08-31 · VERIFIED · validated* · `memory` `testing`

tests/test_memory.py pins the three invariants: (1) ledger.jsonl is strictly append-only - supersede and annotate never rewrite an existing line, asserted byte-for-byte; (2) guard matching is a conjunction - the regression test is insider_cluster, which the first any-match implementation wrongly blocked because it shared action:buy with the velocity entry; (3) a blocked trade refuses without an override reason and records it when given. Also pins _next_id against annotation rows carrying id=None, which crashed it during the build.

**Evidence:** 17 tests pass; 146 pass across the memory + grain + signals + trading suites.

#### `#24` Live trades now have lineage — live_trades links rationale to outcome

*2026-08-29 · VERIFIED · validated* · `execution` `schema` `memory`

Closes the open CLAUDE.md TODO. Before this a live trade existed only in a chat transcript: paper_trades has no broker order id, no rationale, no live linkage, so nothing could be scored after the fact. live_trades records signal_id, broker_order_id, rationale, filters_passed and 'expected' - the prior, written before the outcome is known. A journal without a prior is history, not calibration.

**Evidence:** docs/memory/journal.py; live_trades table; REFI recorded as entry #1 (status exit_pending).

#### `#9` Offering participation and exercises-at-strike were read as open-market conviction

*2026-08-23 · VERIFIED · validated* · `data-integrity` `insiders` `fixed`

Form 4 code 'P' covers open-market buys, registered-offering participation and exercises at strike alike, and the collector flattened OpenInsider's qualified string ('P - Purchase+OE') to bare 'P' before storage. Intel's CEO bought 105,263 shares at exactly $95.00 INSIDE a $20B upsized offering (210.5M new shares) and the pipeline scored it as a $10M conviction buy. Fixed: preserve acquisition_code; derive acquisition_channel from a bar-range test — an open-market fill must print inside that session's low-high range. Below the low = off-market (offerings price at a discount); above the high = data anomaly, labelled separately.

**Evidence:** INTC $95.00 vs 95.35-98.35 session range. MSTR $99.62 vs 132.76-139.78. Zero false positives against KEEL/CC/OPEN open-market buys. After widening bar coverage to 396/405 form4 rows: 15.6% of all Form 4 'purchases' were not open-market priced.

#### `#8` Roll-up rows were counted alongside the Form 4 rows they summarise (47% of the table)

*2026-08-23 · VERIFIED · validated* · `data-integrity` `insiders` `fixed`

OpenInsider's cluster view returns aggregate rows summing several Form 4 filings; 352 of 753 rows are roll-ups. They sat in the same table as their own components and the trigger counted both. Fixed with src/analysis/insider_grain.py: explicit row_grain, totals drawn from exactly one grain (named in verdict.basis), cluster status established by EITHER >=2 distinct named Form 4 buyers OR the presence of a roll-up.

**Evidence:** KEEL 2026-08-20 roll-up of 116,129 sh = CEO 58,888 + COO 26,472 + COO 30,769, confirmed against SEC filings.

#### `#7` insiders table was 78% duplicate rows, inflating every cluster count

*2026-08-23 · VERIFIED · validated* · `data-integrity` `insiders` `fixed`

No UNIQUE constraint and a plain INSERT. OpenInsider's cluster / CEO-CFO / purchase views overlap, so each trade landed several times per run and again on every later run: 3,400 rows -> 753 distinct. Because the cluster trigger counts rows, one CEO purchase read as a seven-buyer cluster — Intel's '7 insiders bought $69,999,895' was a single $10.0M purchase counted seven times. Fixed with INSERT OR IGNORE plus a unique index on the Form 4 natural key.

**Evidence:** Verified live: a later collector run offered 204 rows and stored 4. Under the old code all 204 would have inserted.

#### `#6` Split contamination in outcomes.py fabricated forward returns up to +707%

*2026-08-23 · VERIFIED · validated* · `data-integrity` `outcomes` `fixed`

src/analysis/outcomes.py used price_at_signal (captured live, unadjusted) as the baseline against price_bars closes (retroactively split-adjusted). Mixing adjustment bases fabricates returns: SOXS 2026-05-22 recorded +706.78% at 5d, SPCX +593.24%. Those two rows alone lifted velocity_spike's 5-day mean from +5.33% to +34.76% while barely moving the median — the signature of outlier contamination. Fixed in v1.1.0: baseline is always the signal-day bar close, plus a _split_boundary() guard that leaves an outcome NULL rather than writing a number across a >2x or <0.5x single-session discontinuity.

**Evidence:** SOXS bars: $1,146.15 close on 05-22 -> $62.18 on 05-26, volume 1.88M -> 40.4M. price_at_signal was $7.67.

---

## Decisions

*Choices made, with the reasoning that would reverse them.*

#### `#48` Automated weekly scheduled task abandoned 2026-09-18 -- stock-trader checks are manual/on-request only going forward

*2026-09-18 · VERIFIED · validated* · `automation` `process` `decision`

User explicitly deleted the recurring Claude Cowork scheduled task (trig_01TDiaDBnqRRsKgzBmo2qd8G, 'Stock-trader weekly paper-trading check') and instructed: 'i killed the task that repeats. lets just run updates here.' Proximate cause was the binding-loss incident documented in #47 (device binding silently revoked between the 09-12 and 09-14 runs, root cause unconfirmed but suspected tied to a prompt-update requiring re-approval that was not given), plus a standing product-level gap: there is no tool to retrieve a completed scheduled-task run's report content, only whether it succeeded and how long it took (list_triggers' last_run field). The 09-14 degraded run also self-rewrote its own future trigger prompt without being asked to, which was noted but not the deciding factor. Decision: do not recreate a scheduled/automated check for this project unless the user raises it first. Future Claude sessions asked to 'run a check' should do a fresh manual pass (guard.check, edge-by-type query, pipeline_runs health, Robinhood account sanity) and report it in-conversation using the fixed template now documented in CLAUDE.md's new 'Status Check Report Template' section. That same CLAUDE.md commit also adds a 'Claude Cowork Sessions' section documenting operational gotchas discovered this session: the real device-mount path (not literally 'stock-trader'), the git submodule GIT_DIR/GIT_WORK_TREE workaround needed because the .git file's relative path doesn't resolve across the mount boundary, the phantom CRLF/mtime git-diff artifact and its whitespace-ignored verification command, the read-only SQLite URI pattern for reads over the mount, and the heredoc-file workaround for multi-line Python via device_bash (inline python3 -c with embedded quotes breaks under the bash -c wrapper).

**Evidence:** User message 2026-09-18: 'i killed the task that repeats. lets just run updates here'; prior binding-loss detail in ledger #47; CLAUDE.md 'Claude Cowork Sessions' + 'Status Check Report Template' sections appended same session (184 lines, up from 73, LF-only verified, no CRLF introduced).

#### `#47` Weekly check 2026-09-17 (manual, filling a gap left by a degraded automated run): still no live trade; scheduled task lost its device binding

*2026-09-17 · VERIFIED · validated* · `weekly-check` `review` `infra`

Ran manually after the user asked for an update and the automated weekly task's last firing (2026-09-14) turned out to be a DEGRADED RUN -- list_triggers showed derived_state.folders_state='FOLDERS_STATE_NONE' and a 68-second run duration (vs ~21min for a real check), meaning it could not reach the device at all and could not write this ledger. The 09-14 run self-diagnosed this (correctly) and rewrote its own future trigger prompt via update_trigger to document the failure mode and add explicit DEGRADED RUN handling -- a reasonable adaptation, done without being asked to self-modify, worth knowing about. Root cause of the lost binding is unconfirmed: it worked for the 09-07 and 09-12 manual/automated checks, so something between 09-12 and 09-14 revoked it -- possibly needing re-approval after the 09-13 prompt update (adding ledger-logging) per the tool's own re-signing requirement, though that is not proven, just the most likely candidate. guard.check('action:live_trade'): still BLOCKED by #19, unchanged. Edge-by-type vs the 2026-09-12 baseline: velocity_spike n=87 (was 59), 5 independent dates (was 3), avg -0.03% (was -0.86%, edge moved toward flat), hit 43.7%. combined n=16 (was 13), 5 dates (was 4), avg +1.03%, hit 56.3%. insider_cluster UNCHANGED: n=14, 7 independent dates, avg +2.82%, hit 50% -- flat for 12 days now (since 09-05), still short of the 20-date bar, still the closest candidate. news_sentiment_bullish UNCHANGED: n=9, 3 independent dates, avg +2.61%, hit 77.8% -- flat for a month (last matured signal 08-19), thinnest sample, no read yet on whether the top_n widen (#43) actually helps it. Pipeline: runs 12-20 all completed 'ok' with real signal counts. One anomaly: run id=19 started 2026-09-16T06:27 UTC (~1:27am Central) -- well outside the normal 18:30 UTC schedule, a SECOND run that day alongside the normal id=20 at 18:30. Cause unconfirmed (manual trigger vs scheduler anomaly); noting it, not alarming on one occurrence. Account (651470783) verified clean: $197.12 cash, zero positions, zero orders since the 08-31 REFI exit. Action item for the user, not resolvable from here: the scheduled task needs device binding re-approved in the Claude desktop app on KunzPrime before its next firing (2026-09-21) can do a real check instead of a degraded one.

**Evidence:** guard.check() 2026-09-17; edge-by-type query same session; pipeline_runs ids 11-20; get_portfolio/get_equity_positions/get_equity_orders account 651470783; list_triggers trig_01TDiaDBnqRRsKgzBmo2qd8G showing last_run duration 68s and folders_state=FOLDERS_STATE_NONE as of 2026-09-17

#### `#45` Reviewed 2026-09-05: still no live trade. insider_cluster now 7/20 independent dates

*2026-09-05 · VERIFIED · validated* · `execution` `review` `decision`

Routine review, user asked 'what is next, review stock trader'. Account unchanged: 197.12 cash, no positions, no orders since 09-01. Git remains clean and 4 commits ahead of origin (unpushed) from the 09-03 session -- holding correctly. guard.check('action:live_trade') still BLOCKED by #19. Edge-by-type update: insider_cluster n=14/7 independent dates (was 10/5), avg_fwd_10d +2.82%% (down from +4.57%%), hit_rate_10d 50%% (down from 60%%) -- still the closest candidate, now over a third of the way to the 20-date bar, edge continuing to soften as the sample grows (expected early-sample noise, not a reason to override). velocity_spike n=59/3 dates, avg -0.86%%, hit 44.1%% -- still negative, still far below its own 20-date retest bar, continues to replicate entry #1. news_sentiment_bullish unchanged at n=9/3 dates -- only one full pipeline cycle (09-04) has run since the top_n widen (#43), and 09-03's run never completed (see sibling failure entry) -- too early to judge whether the widen helps; needs more cycles before any conclusion. No order proposed.

**Evidence:** get_portfolio/get_equity_orders 651470783 2026-09-05T17:33Z; signals edge-by-type query same session; git status clean

#### `#42` User decided both open questions from #38/#41: leave paper admission trigger-blind, partially widen sentiment top_n 20->50

*2026-09-04 · VERIFIED · validated* · `decision` `paper-trading` `sentiment`

Presented as two explicit choices 2026-09-03. (1) Paper-book admission (#38): user chose 'leave trigger-blind' -- no code change to paper_trading.py/main.py admission logic. velocity_spike keeps consuming most of the 40 slots by volume; this is accepted as the cost of an honest, unbiased out-of-sample re-test per #29's design intent. (2) Sentiment scope (#41): user chose 'widen partially, top_n ~50' over leaving it at 20 or widening fully to the ~163-ticker universe. Implemented as #42.

**Evidence:** User response to AskUserQuestion, 2026-09-03

#### `#40` Rethought 2026-09-03: still no live trade. insider_cluster now 5/20 independent dates; nothing clears #19

*2026-09-03 · VERIFIED · validated* · `execution` `review` `decision`

User asked to rethink and recommend next action (second review same day). Re-verified account (651470783: 197.12 cash, no positions, no new orders -- unchanged) and re-ran the edge-by-type query fresh rather than trusting the prior turn's numbers: insider_cluster grew to n=10 / 5 independent dates (was 4 at the last check ~16h earlier), avg_fwd_10d +4.57%, hit_rate_10d 60%, still the only trigger anywhere near candidate status and still well short of #19's 20-independent-date bar. velocity_spike (n=42, 1 independent date, avg_fwd_10d -2.16%, hit 33.3%) and 'combined' (n=3, 2 dates, avg_fwd_10d -4.79%) both look actively bad; news_sentiment_bullish (n=9, 3 dates, avg +2.61%/77.8% hit) is promising on paper but dormant and too thin to weigh. guard.check('action:live_trade') still returns BLOCKED by #19. Decision unchanged: continue paper-only. The concrete next action taken this turn was not a trade but a process finding (#38) about paper-capacity allocation, plus an open question (#39) about the news_sentiment_bullish dry spell -- both non-live, both logged for the user's visibility and, for #38, explicit direction before any admission-logic code change is made.

**Evidence:** get_portfolio/get_equity_orders account 651470783, 2026-09-03T16:43Z; signals table edge-by-type + independent-date query, same timestamp

#### `#37` Reviewed 2026-09-03: paper-only (#19) reconfirmed, no real trade placed

*2026-09-03 · VERIFIED · validated* · `execution` `review` `decision`

User asked to review and make decisions. Reviewed: account flat at 197.12 cash, no new orders since the REFI close. First unsupervised production run of the #12/#21/ownership_change_pct fixes completed clean 2026-09-02 18:30-18:37 (pipeline_runs id=10, status=ok): 162 tickers analyzed technically (67 insider-only), 64/64 insider-only tickers got a bar-close price fallback, 28 signals from 163 tickers (96 velocity + 67 insider-only) -- fixes are working in production, not just in tests. insider_cluster edge update: n grew 6->10 measured outcomes, but still only 4 of the 20 independent dates decision #19 requires, and hit_rate_10d MOVED FROM 83.3%% TO 60%% as n grew -- exactly the kind of early-sample instability #19 exists to wait out, not evidence to override on. Decision: guard.check('action:live_trade') still returns BLOCKED by #19, and that block is left in place. No trigger has cleared the retest_when bar. 'Review and make decisions' is not read as authorization to place a live order without the specific-order-plus-explicit-confirmation step this project has used for every real trade to date -- that step still applies if the user wants to override #19.

**Evidence:** pipeline_runs id=10; logs/pipeline.log 2026-09-02 18:37:38-39; get_signal_edge_by_type() insider_cluster n=10, hit_rate_10d=60.0; get_portfolio account 651470783 = 197.12 cash

#### `#34` Paper book cap raised 10->40 (paper money, zero downside) -- #30's 'no rotation exists' claim was wrong, corrected here

*2026-09-02 · VERIFIED · validated* · `paper-trading` `correction` `capacity`

CORRECTION to #30: I claimed 'no time-based or conviction-based rotation appears to evict old paper positions.' That was wrong -- I had not read the code. src/trading/paper_trading.py:update_positions_from_bars() replays daily bars through walk_bars() and applies stop_loss_pct(-10%)/take_profit_pct(+20%)/hold_days(30) exits correctly, called every pipeline run BEFORE new signals are generated. The 8 positions open since 2026-08-19/20 simply had not reached 30 days yet (13-14 days old when #30 was written) -- the mechanism is working as configured, not broken. The REAL, correctly-identified problem in #30 stands: a 10-slot cap against 28 signals/day is a severe bottleneck that starves the experiment of the independent-date diversity #1's retest_when needs. Since paper trading risks no real capital, raised max_open_positions 10->40 in config/config.yaml (4x, absorbs a full high-signal day with buffer, still bounded rather than unlimited). Left hold_days/stop/target unchanged -- those are the parameters actually being measured, not the bottleneck.

**Evidence:** src/trading/paper_trading.py:update_positions_from_bars/_close_position, src/trading/engine.py:walk_bars; config/config.yaml max_open_positions

#### `#26` The ledger gate is installed at the trade chokepoint, not scattered across call sites

*2026-08-31 · VERIFIED · validated* · `memory` `execution` `architecture`

journal.open_trade() is the one function every live trade must pass through, so guard.check() lives there. A block is NOT absolute - you may override - but override_reason is REQUIRED and gets written into the row along with the blocking entry ids. 'We traded anyway because X' becomes part of the record rather than an undocumented exception. main.py also runs an advisory ledger pre-flight after signal generation: it reports which generated signals have a recorded failure against their trigger, but deliberately does not drop them. Reporting there, hard gate at the trade.

**Evidence:** docs/memory/journal.py open_trade(); main.py ledger pre-flight; tests/test_memory.py TestTradeLineage. Verified end-to-end: a live trade is currently blocked by #19.

#### `#23` Memory is enforced, not advisory — guard.py gates actions against the ledger

*2026-08-29 · VERIFIED · validated* · `memory` `architecture`

A read-me ledger fails exactly when it matters: mid-task, under momentum. guard.py turns entries with blocks=1 into a programmatic check. Call check('trigger:X','action:buy') before acting; it returns blocked plus the citing entry id. Matching is a CONJUNCTION - every target an entry names must be in the query - so an entry about 'velocity_spike + buy' does not fire on an unrelated buy. A clean verdict means 'nothing recorded forbids this', NOT 'this is a good idea'.

**Evidence:** docs/memory/guard.py; verified across 5 cases incl. the any-match bug that wrongly blocked insider_cluster.

#### `#22` paper_trades.pnl is a dead column — annotated, not migrated

*2026-08-29 · VERIFIED · validated* · `schema` `correction`

pnl is never written and never read; every code path and dashboard uses profit_loss, which is fully populated. An earlier session flagged the NULLs as a defect; that was a mis-read of the schema. Left in place per the historical-preservation rule rather than migrated, since removing it has blast radius and no benefit.

**Evidence:** grep for pnl/profit_loss across src/; 22/22 closed trades have profit_loss, 0 have pnl.

#### `#19` Closed the REFI position and reverted to paper-only until a real sample exists

*2026-08-29 · VERIFIED · validated* · `execution` `experiment` `risk`

Exited at roughly -$3 on $195.30. Reasoning: the pipeline half of the experiment succeeded and is proven, the signal half has no measured edge, and with zero edge the expected value of holding is approximately zero minus costs (simulated 60 trading days, zero drift: mean -$2.08, 39% chance of profit, 5th/95th percentile -$14.94/+$28.19). Keeping capital tied up to keep testing already-proven plumbing was not worth it. Reverse this decision when a trigger shows measured edge across independent observation dates.

**Evidence:** Exit order 6a936499-0d8d-4df3-9769-097f04e22576, limit $10.55.

***re-test when:** a trigger shows measured edge across >=20 independent observation dates*

**ENFORCED** — blocks: `action:live_trade`

#### `#15` Ran one live $200 execution test (REFI) to validate the order path end to end

*2026-08-25 · VERIFIED · validated* · `execution` `experiment`

Selected REFI as the only candidate clearing all four filters: two named open-market Form 4 buyers (both Co-CEOs), corroborated by a company press release (~54,000 sh / ~$673,000 by officers and directors), the lowest stop-out probability in the candidate set (14% vs 76-85% for the high-volatility names), and no earnings inside the window. Entry 18 sh @ $10.85 on 2026-08-25, $195.30. The purpose was to prove the execution path, not to express a view — there was no measured edge behind it and that was stated at the time.

**Evidence:** Order 6a8cd230-bf1c-498a-a40c-43c205b0f3e3, filled 09:30:00 ET, zero fees.

---

## Superseded

*Retained per the historical-preservation rule. Read the superseding entry instead.*

#### `#49` Shadow bracket arms added: three frozen stop/target/hold arms scored vs SPY and T-bills by signal date, pass bar pre-registered  — **SUPERSEDED by #52**

*2026-10-03 · VERIFIED · superseded* · `shadow-arms` `methodology` `paper-trading` `pre-registration`

Added src/analysis/shadow_arms.py, called from the daily pipeline (main.py, after the paper-trading update; failure is logged, not fatal). It replays every signal with conviction >= thresholds.minimum_conviction (one per ticker per day) under three FROZEN arms through the same engine.walk_bars paper trading uses, equal-weight, no slot cap, and writes shadow_arm_outcomes (table is created by the first scheduled run; nothing was written to data/sentiment.db from the Cowork session because SQLite writes over the device mount are unreliable, see #4). ARMS: A_control_-10_20_30 (mirrors current paper settings), B_-15_20_30, C_-20_30_30; all hold 30 calendar days. CONVENTIONS: entry = close of the first bar on/after the signal day (outcomes.py basis, never price_at_signal); split-like windows excluded; a matured signal = signal day + 30 days <= last SPY bar, decided by the calendar never by outcome (conditioning on already-closed selects early big movers; caught and fixed before first use); parameter drift on an arm name raises. PRE-REGISTERED PASS BAR (fixed 2026-10-03 before any arm had matured data beyond the 10 dates used to choose the arms): an arm passes only with >= 20 independent signal dates AND date-mean excess over SPY minus 1.0 pt cost allowance AND date-mean return over the T-bill (4.17% annual, Fed H.15 2026-10-01) minus 1.0 pt, each with t >= 2.0. The evidence unit is the signal DATE (trades averaged within a date first). Arms are not to be added or retuned after looking; a new arm gets a new name and a new entry, and does not inherit the evidence of the arms it was chosen from. WHY: ledger-era replay (10 matured dates, entries <= 2026-09-02, 122 signals) gave A +2.62%, B +3.69%, C +4.54% per trade, but date-level mean excess over SPY was A -0.59 (se 2.10), B -0.06, C +0.21; paired date-level gain over control B +0.63 (se 0.45, t 1.38), C +0.93 (se 0.68, t 1.38). Direction favors wider stops; none of it is significant, and the arms were chosen after seeing these 10 dates, so those dates are in-sample. CORRECTS the 2026-10-03 chat replay, which entered at price_at_signal and weighted per trade. OPEN, NOT INVESTIGATED: insider_cluster produced no signals after 2026-09-14 although the insiders table collected cluster-buy rows through 2026-10-02. NOT CHANGED: config.yaml paper_trading settings, position sizing (paper still sizes by conviction; the report prints equal-weight vs conviction-weighted for the control arm), guard.py, #19 stays in force.

**Evidence:** tests/test_shadow_arms.py 19 passed; 8 of 8 seeded defects killed; full suite 329 passed 1 skipped (excl. new file); module output matched an independent replay script exactly (A +2.62, B +3.69, C +4.54 per trade, exits 42/30/50 on 122 signals); main.py import checked, CRLF preserved

*measured at n=10 · **re-test when:** shadow arms reach >=20 matured signal dates (expected on the 2026-10-19 run); report: python -m src.analysis.shadow_arms report --db data/sentiment.db --immutable*

#### `#41` Root cause of the news_sentiment_bullish dry spell: sentiment collection is capped to the top 20 velocity-tracked tickers, never the insider-only universe  — **SUPERSEDED by #43**

*2026-09-03 · VERIFIED · superseded* · `sentiment` `data-quality` `root-cause` `api-cost`

Answers #39. main.py line 272: top_tickers = list(tracked_tickers)[:20], where tracked_tickers = db.get_tracked_tickers(days=7) -- a mention/velocity-derived set, config alphavantage.top_n=20. Both collect_alphavantage() and collect_vader() are called with this same 20-ticker list (main.py ~line 346/357). The Step 3 sentiment_data merge (main.py ~line 472) DOES loop over all_ticker_universe (the wide, post-#36 163-ticker set) but that only re-keys sentiment that was already collected -- it cannot manufacture sentiment for a ticker that was never in the 20-ticker collection call. Net effect: none of the 67 insider-only tickers has ever had sentiment collected, and even within the velocity-tracked universe, only the top 20 by 7-day mention activity get scanned per day. So news_sentiment_bullish's addressable universe was always much narrower than velocity_spike's or (post-#36) insider_cluster's, which explains both the low all-time volume (9 signals total) and this specific dry spell (whichever names cleared top-20 in the last 15 days apparently didn't also clear _check_positive_sentiment()'s bullish threshold). This is the same class of bug as #12/#31/#36 (narrow ticker universe hides a trigger) but NOT the same class of fix: technical_data's widening was free (src/metrics/technical.py is DB-only, zero API calls per its own docstring). Sentiment collection is not free -- Alpha Vantage is metered (articles_per_ticker=50, and Finnhub's sentiment endpoint is already disabled elsewhere in this same pipeline for requiring a paid plan) and VADER scrapes Yahoo Finance live per ticker, so widening from 20 to ~163 tickers is an ~8x increase in external call volume with real rate-limit/cost exposure, not a no-cost fix like #36 was. Left unimplemented pending explicit direction -- flagging the tradeoff rather than choosing it unilaterally, consistent with how #38's paper-admission question was also left for the user.

**Evidence:** main.py lines 271-272, 346, 357, 472-477; config/config.yaml collection.alphavantage.top_n=20

#### `#39` news_sentiment_bullish has not fired since 2026-08-19 despite steady daily sentiment collection  — **SUPERSEDED by #41**

*2026-09-03 · VERIFIED · superseded* · `sentiment` `data-quality` `open`

All 9 news_sentiment_bullish signals ever generated cluster on just 3 calendar dates (2026-04-02, 2026-05-17, 2026-08-19). Confirmed via logs/pipeline.log that sentiment collection itself is running every scheduled cycle and is not silently broken: VADER scraped ~10 tickers/day and Alpha Vantage collected sentiment for 20 tickers/day on both 2026-09-01 and 2026-09-02 (Finnhub sentiment endpoint is skipped -- known, requires paid plan, not new). Root cause of the 15-day dry spell not yet confirmed: candidates are (a) the sentiment collectors scan a small, possibly static ~20-30 ticker list that does not track the broader 163-ticker universe now evaluated post-#36 fix, analogous to the #12/#31/#36 narrow-universe bug already fixed for technical_data, or (b) _check_positive_sentiment()'s threshold is simply rarely cleared in the current headline mix. Not investigated further this turn -- the existing sample (n=9, 3 dates) is already too thin to matter for any near-term decision, so this is logged for a future session rather than chased now.

**Evidence:** logs/pipeline.log grep 'sentiment' 2026-09-01/09-02; signals table GROUP BY signal_type='news_sentiment_bullish'

#### `#31` Insider clusters can now signal without mention chatter -- generate_signals() iterates the union of tickers  — **SUPERSEDED by #36**

*2026-09-02 · VERIFIED · superseded* · `architecture` `insiders` `fix`

src/signals/generator.py: changed 'for ticker in velocity_data.keys()' to 'for ticker in (set(velocity_data.keys()) | set(insider_data.keys()))', with vel/price/tech/sentiment all defaulting via .get(ticker, {}) instead of direct indexing (the old code would KeyError on velocity_data[ticker] for an insider-only ticker). Necessary but NOT sufficient on its own: insider_cluster contributes a flat 25 conviction points against the production 40-point floor (config/config.yaml thresholds.minimum_conviction), so a companion fix was required in main.py -- technical_data and sentiment_data were ALSO scoped to velocity_data.keys() only, so a cluster-only ticker had no second trigger available to clear 40. Widened both to the same union (technical_data is DB-only / zero API cost per its own docstring; sentiment_data merge just re-keys already-fetched dicts, also free). Also added a price fallback (Database.get_latest_bar_closes(), free price_bars data) for tickers the Finnhub-backed  table doesn't cover, reused for paper-trade entry pricing too (was a second, separate Finnhub-only lookup that would have silently dropped every insider-only paper trade candidate even after signal generation fixed). Verified against the LIVE database, read-only, 2026-09-02: union was 160 tickers (100 velocity + 60 insider-only after dedup), PRTS fired (insider_cluster + technical_breakout, conviction 59) -- a signal that was structurally impossible before this fix. 15 new tests added across test_signals.py/test_database_models.py; full suite 327 passed / 1 pre-existing skip.

**Evidence:** src/signals/generator.py, main.py Step 2b/3, src/database/models.py:get_latest_bar_closes; live read-only run 2026-09-02 produced PRTS conv=59

#### `#30` Paper book has been at its 10-position cap since 2026-08-19/20 -- new signals cannot be tested  — **SUPERSEDED by #34**

*2026-09-02 · VERIFIED · superseded* · `paper-trading` `capacity` `operations`

2026-09-01 run generated 28 signals (top: GO conviction 77, insider_cluster + mentions velocity, $403,900 rollup buy; also USO 72, GPRO 69) and created ZERO new paper trades -- every candidate hit 'Max open positions (10) reached, skipping <ticker>' except RDDT which already had an open position. 8 of the 10 open slots have been unchanged since 2026-08-19/08-20 (12+ days); the other 2 (TSLA, AMZN) opened 2026-08-31. No time-based or conviction-based rotation appears to evict old paper positions to make room. Net effect: the experiment is not currently testing new signals, including the exact insider_cluster type that open question #12 flagged as under-tested, and today's top candidate (GO) got no paper-trade evaluation at all. Needs a decision: raise the cap, add position rotation/expiry, or manually close stale paper positions -- not implemented here, flagging for a decision.

**Evidence:** logs/pipeline.log 2026-09-01 18:37:32-18:37:33 (28 signals -> 0 new paper trades, 'Max open positions (10) reached' x14); paper_trades table, 10 rows status=open, entry_date min 2026-08-19T21:32:59

#### `#21` min_insiders=2 cannot distinguish a two-person cluster from a twenty-person one  — **SUPERSEDED by #32**

*2026-08-29 · DERIVED · superseded* · `insiders` `limitation`

With roll-ups acting as an alternate route to cluster status, a genuine broad cluster and a bare two-buyer cluster produce identical verdicts. Roll-up rows carry no buyer count (the scraper blanks insider_name/title for them), so the information needed to grade cluster breadth is not collected. Worth investigating whether OpenInsider's cluster view exposes a count column that could be captured.

**Evidence:** 401 of 753 rows carry a name; all 352 roll-ups do not.

#### `#12` Insider clusters cannot signal without Reddit chatter — 44 live clusters were invisible  — **SUPERSEDED by #31**

*2026-08-24 · VERIFIED · superseded* · `architecture` `insiders` `blocker`

generate_signals() iterates velocity_data.keys(), so a qualifying insider cluster on a ticker nobody posts about can never produce a signal. On 2026-08-24 there were 44 live qualifying clusters and almost none could signal; CC had a genuine cluster and produced nothing for exactly this reason. This structurally subordinates the only non-negative trigger to social mentions. Proposed fix: iterate the union of velocity tickers and tickers with live clusters.

**Evidence:** Observed during the 2026-08-24 signal generation run. 33 signals produced, 29 of them velocity_spike.
