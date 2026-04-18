# shiven-finance-tools

Standalone Python TA toolkit. No API keys required — uses `yfinance` (free).

## Install

```bash
pip install -r requirements.txt
```

## Usage

### Single ticker
```bash
python ta.py GOOG
```

### Multiple tickers — compact summary table
```bash
python ta.py GOOG AAPL NVDA MSFT --summary
```

### Full report for each ticker
```bash
python ta.py GOOG AAPL
```

### Chart (saves PNG)
```bash
python ta.py --chart GOOG
```
Generates a dark-mode chart with price, EMA20/50, Bollinger Bands, and RSI panel.

### Watchlist scan
```bash
python ta.py --watchlist
```
Runs TA on every ticker in `watchlist.json`.

### Screener — ranked entries
```bash
python screener.py                 # scan watchlist.json
python screener.py GOOG AAPL TSLA  # custom list
python screener.py --monday        # Monday opening prep report
```
Scores each ticker 0–10 for entry quality and ranks them: Best Setups → Watch → Avoid.

## Indicators

| Indicator | Period | Signal logic |
|-----------|--------|-------------|
| RSI | 14 | < 30 strong buy, > 70 strong sell |
| MACD | 12/26/9 | Histogram cross direction |
| Bollinger Bands | 20, 2σ | Price near upper = caution; near lower = bounce |
| EMA | 20/50/200 | Price above EMA200 = long-term bullish; EMA20>50 = short-term trend |
| ATR | 14 | Used for stop/target sizing (1.5×ATR stop, 3×ATR target) |
| Volume | 20-day avg | >1.5× average = high volume confirmation |

## Entry scoring (screener.py)

| Criteria | Points |
|----------|--------|
| MACD bullish cross | +2 |
| RSI 40–60 (not exhausted) | +2 |
| RSI 30–40 (oversold recovery) | +3 |
| RSI >70 (overbought) | −2 |
| Not near Bollinger upper | +1 |
| Near Bollinger lower (bounce setup) | +1 |
| High volume | +1 |
| Price above EMA200 | +1 |
| ATR 1.5–4% (reasonable vol) | +1 |

Score ≥ 4: Best Setup. Score 2–3: Watch. Score ≤ 1: Avoid.

## Customise your watchlist

Edit `watchlist.json`:
```json
["GOOG", "AAPL", "SHOP.TO", "NVDA"]
```

`.TO` suffix works for TSX tickers.

## Files

```
ta.py          — indicators, signal scoring, formatting, chart
screener.py    — watchlist scan, entry ranking, Monday prep report
watchlist.json — your default ticker list (edit freely)
requirements.txt
```
