# Investment methodology

## Scoring (0–100, transparent breakdown on every stock page)
Trend quality 25 (EMA20/50 stack, price vs EMA/SMA, ADX) · Momentum 20 (RSI14 zones, MACD histogram/signal) · Relative strength 20 (20d vs Nifty 50 and Nifty 500) · Volume confirmation 15 (volume ratio vs 20d) · Risk/volatility quality 10 (ATR % of price, Bollinger width) · Fundamental quality 10 (neutral 5/10 with explicit note when the provider supplies no fundamentals — never invented). Correlated indicators are not double-counted beyond these components; ADX only adjusts trend within its 25 cap.

Classification: 85–100 Excellent, 75–84 Strong, 65–74 Watchlist, 50–64 Weak, <50 Reject. **A high score alone never creates a BUY.**

## Strategies (deterministic, configurable in Capital Settings → Strategy config)
- **BREAKOUT:** close > prior resistance (swing-based, +0.5% buffer), EMA20>EMA50 and price>EMA50, RSI in configured range (default 50–75), volume ratio ≥1.3, gap ≤3%, R:R ≥1.5, stop distance ≤8%, score ≥65, non-bearish regime preferred.
- **PULLBACK:** established uptrend, price within 2% of EMA20/EMA50, RSI recovering (rising, 40–65), bullish candle, volume ≥0.9×, R:R ≥1.5, score ≥65.

Statuses: `BUY_CANDIDATE` (all conditions met on latest verified bar), `WAIT_FOR_ENTRY` (structure forming — explicitly not buyable; server rejects proposals), `HOLD`, `SELL_CANDIDATE` (position + exit alert), `AVOID`, `INSUFFICIENT_DATA` (<60 bars; SMA200 normally needs 200).

## Entry / stop / target
Stop = ATR-based (default 2×ATR14) respecting swing support, floored at 0.7×ATR to avoid noise stops; target = entry + 2R. Trades whose stop distance exceeds the configured max are rejected.

## Position sizing (Decimal)
Risk budget = equity × risk% (default 0.5%). Qty = floor(risk budget / risk-per-share), then min-capped by available cash, max position % (default 10%), sector limit (25%), and portfolio exposure (80%), including cost+slippage buffers. If qty = 0 the trade is rejected with the full calculation shown — expensive stocks on a ₹10,000 paper balance often correctly reject.

## Exits
Stop-loss (hard, CRITICAL), trailing stop (EMA20/ATR after 1R, never moves down), 2R target with partial profit at 1R, EMA20 two-close breakdown (HIGH), EMA50 two-close breakdown (CRITICAL “SELL NOW — review”), gap-down, ATR proximity, time-exit review at 10–15 sessions with <0.5R progress, and max-holding expiry. Critical alerts require a verified rule on the latest provider bar; AI never triggers them; nothing auto-executes.

## Backtesting honesty
Signal at close t using bars[0..t] only → entry at next open → exits on subsequent bars. Costs 0.10% + slippage 0.05% per side (configurable). Benchmark buy-and-hold comparison, walk-forward split reported separately (second half untouched by any fitting — this tool performs no parameter fitting). Known biases are stated in every result: demo universe is present-day curated (survivorship bias), no dividends/taxes/intraday path, sparse samples are unreliable. Never quote a return without its trade count and limitations.
