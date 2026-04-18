#!/usr/bin/env python3
"""
Technical Analysis CLI
Usage:
    python ta.py GOOG
    python ta.py GOOG AAPL MSFT
    python ta.py --chart GOOG
    python ta.py --watchlist
"""

import sys
import argparse
from datetime import date
import pandas as pd
import numpy as np
import yfinance as yf


# ─── Indicators ───────────────────────────────────────────────────────────────

def compute_rsi(close: pd.Series, period: int = 14) -> float:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=period - 1, min_periods=period).mean()
    avg_loss = loss.ewm(com=period - 1, min_periods=period).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return round(float(rsi.iloc[-1]), 2)


def compute_macd(close: pd.Series, fast=12, slow=26, signal=9) -> dict:
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return {
        "macd": round(float(macd_line.iloc[-1]), 4),
        "signal": round(float(signal_line.iloc[-1]), 4),
        "histogram": round(float(histogram.iloc[-1]), 4),
        "bullish": float(macd_line.iloc[-1]) > float(signal_line.iloc[-1]),
    }


def compute_bollinger(close: pd.Series, period=20, std_dev=2) -> dict:
    sma = close.rolling(period).mean()
    std = close.rolling(period).std()
    upper = sma + std_dev * std
    lower = sma - std_dev * std
    price = float(close.iloc[-1])
    up = float(upper.iloc[-1])
    lo = float(lower.iloc[-1])
    mid = float(sma.iloc[-1])
    pct_b = (price - lo) / (up - lo) if (up - lo) != 0 else 0.5
    return {
        "upper": round(up, 2),
        "middle": round(mid, 2),
        "lower": round(lo, 2),
        "pct_b": round(pct_b, 3),
        "bearish": price >= up * 0.97,  # within 3% of upper band
    }


def compute_ema(close: pd.Series) -> dict:
    return {
        "ema20": round(float(close.ewm(span=20, adjust=False).mean().iloc[-1]), 2),
        "ema50": round(float(close.ewm(span=50, adjust=False).mean().iloc[-1]), 2),
        "ema200": round(float(close.ewm(span=200, adjust=False).mean().iloc[-1]), 2),
    }


def compute_atr(high: pd.Series, low: pd.Series, close: pd.Series, period=14) -> float:
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr = tr.ewm(com=period - 1, min_periods=period).mean()
    return round(float(atr.iloc[-1]), 4)


def compute_volume_trend(volume: pd.Series) -> dict:
    avg_20 = float(volume.rolling(20).mean().iloc[-1])
    current = float(volume.iloc[-1])
    ratio = current / avg_20 if avg_20 else 1.0
    return {
        "current": int(current),
        "avg_20": int(avg_20),
        "ratio": round(ratio, 2),
        "high": ratio > 1.5,
    }


# ─── Signal Scoring ───────────────────────────────────────────────────────────

def score_signals(price: float, rsi: float, macd: dict, bb: dict, ema: dict, atr: float) -> dict:
    signals = []

    # RSI
    if rsi < 30:
        signals.append(("RSI", "STRONG BUY", f"{rsi} — oversold"))
    elif rsi < 45:
        signals.append(("RSI", "BUY", f"{rsi} — leaning bullish"))
    elif rsi > 70:
        signals.append(("RSI", "STRONG SELL", f"{rsi} — overbought"))
    elif rsi > 55:
        signals.append(("RSI", "SELL", f"{rsi} — leaning bearish"))
    else:
        signals.append(("RSI", "NEUTRAL", f"{rsi}"))

    # MACD
    if macd["bullish"] and macd["histogram"] > 0:
        signals.append(("MACD", "BUY", f"MACD {macd['macd']:+.2f} | Hist {macd['histogram']:+.2f} — bullish cross"))
    elif not macd["bullish"] and macd["histogram"] < 0:
        signals.append(("MACD", "SELL", f"MACD {macd['macd']:+.2f} | Hist {macd['histogram']:+.2f} — bearish cross"))
    else:
        signals.append(("MACD", "NEUTRAL", f"MACD {macd['macd']:+.2f} | Hist {macd['histogram']:+.2f}"))

    # Bollinger
    if bb["bearish"]:
        signals.append(("Bollinger", "SELL", f"Price near upper band ${bb['upper']:.2f} — overbought zone"))
    elif bb["pct_b"] < 0.1:
        signals.append(("Bollinger", "BUY", f"Price near lower band ${bb['lower']:.2f} — oversold zone"))
    else:
        signals.append(("Bollinger", "NEUTRAL", f"%B {bb['pct_b']:.2f} | Mid ${bb['middle']:.2f}"))

    # EMA alignment
    price_above_200 = price > ema["ema200"]
    ema20_above_50 = ema["ema20"] > ema["ema50"]
    if price_above_200 and ema20_above_50:
        signals.append(("EMA", "BUY", f"20>${bb['middle']:.0f} aligned | price > EMA200 ${ema['ema200']:.2f}"))
    elif not price_above_200:
        signals.append(("EMA", "SELL", f"Price below EMA200 ${ema['ema200']:.2f} — long-term bearish"))
    else:
        signals.append(("EMA", "NEUTRAL", f"EMA20 ${ema['ema20']:.2f} | EMA50 ${ema['ema50']:.2f} | EMA200 ${ema['ema200']:.2f}"))

    # Overall
    buys = sum(1 for _, s, _ in signals if "BUY" in s)
    sells = sum(1 for _, s, _ in signals if "SELL" in s)
    if buys >= 3:
        overall = "BULLISH"
    elif sells >= 3:
        overall = "BEARISH"
    elif buys > sells:
        overall = "LEANING BULLISH"
    elif sells > buys:
        overall = "LEANING BEARISH"
    else:
        overall = "NEUTRAL"

    return {"signals": signals, "overall": overall, "buys": buys, "sells": sells}


# ─── Fetch & Analyse ──────────────────────────────────────────────────────────

def analyse(ticker: str) -> dict | None:
    t = yf.Ticker(ticker)
    hist = t.history(period="1y")
    if hist.empty or len(hist) < 50:
        print(f"  [!] No data for {ticker}")
        return None

    close = hist["Close"]
    high = hist["High"]
    low = hist["Low"]
    volume = hist["Volume"]
    price = float(close.iloc[-1])

    rsi = compute_rsi(close)
    macd = compute_macd(close)
    bb = compute_bollinger(close)
    ema = compute_ema(close)
    atr = compute_atr(high, low, close)
    vol = compute_volume_trend(volume)
    scoring = score_signals(price, rsi, macd, bb, ema, atr)

    # 52-week range
    high_52 = float(high.max())
    low_52 = float(low.min())
    pct_from_high = (price - high_52) / high_52 * 100

    return {
        "ticker": ticker.upper(),
        "price": price,
        "rsi": rsi,
        "macd": macd,
        "bb": bb,
        "ema": ema,
        "atr": atr,
        "vol": vol,
        "scoring": scoring,
        "high_52": high_52,
        "low_52": low_52,
        "pct_from_high": pct_from_high,
    }


# ─── Formatting ───────────────────────────────────────────────────────────────

SIGNAL_COLORS = {
    "STRONG BUY": "\033[92m",   # bright green
    "BUY": "\033[32m",           # green
    "NEUTRAL": "\033[37m",       # white
    "SELL": "\033[31m",          # red
    "STRONG SELL": "\033[91m",   # bright red
}
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"

OVERALL_COLORS = {
    "BULLISH": "\033[92m",
    "LEANING BULLISH": "\033[32m",
    "NEUTRAL": "\033[37m",
    "LEANING BEARISH": "\033[31m",
    "BEARISH": "\033[91m",
}


def color(text: str, code: str) -> str:
    return f"{code}{text}{RESET}"


def print_report(data: dict):
    t = data["ticker"]
    p = data["price"]
    s = data["scoring"]
    v = data["vol"]
    overall_color = OVERALL_COLORS.get(s["overall"], "")

    print()
    print(color(f"{'─'*60}", DIM))
    print(f"  {BOLD}{t}{RESET}   ${p:.2f}   {color(s['overall'], overall_color + BOLD)}")
    print(f"  52w: ${data['low_52']:.2f} – ${data['high_52']:.2f}  ({data['pct_from_high']:+.1f}% from high)")
    print(f"  ATR: ${data['atr']:.2f} ({data['atr']/p*100:.1f}%)   "
          f"Vol: {v['current']/1e6:.1f}M  ({v['ratio']:.1f}x avg{'  ⚡ high volume' if v['high'] else ''})")
    print()

    for indicator, signal, note in s["signals"]:
        sig_color = SIGNAL_COLORS.get(signal, "")
        print(f"  {indicator:<12} {color(f'{signal:<12}', sig_color)}  {color(note, DIM)}")

    entry = suggest_entry(data)
    if entry:
        print()
        print(f"  {color('→ ' + entry, DIM)}")

    print()


def suggest_entry(data: dict) -> str:
    s = data["scoring"]
    ema = data["ema"]
    bb = data["bb"]
    price = data["price"]

    if "BULLISH" in s["overall"]:
        support = max(ema["ema20"], bb["middle"])
        stop = round(support - data["atr"] * 1.5, 2)
        target = round(price + data["atr"] * 3, 2)
        return f"Watch for pullback to ${support:.2f} support. Stop ${stop} | Target ${target}"
    elif "BEARISH" in s["overall"]:
        return f"Avoid entry. Wait for RSI < 40 or EMA reclaim before considering long."
    return ""


def print_watchlist_summary(results: list[dict]):
    print()
    print(color(f"  {'TICKER':<8} {'PRICE':>8} {'RSI':>6} {'SIGNAL':<18} {'ATR%':>5}", BOLD))
    print(color(f"  {'─'*55}", DIM))
    for d in sorted(results, key=lambda x: x["scoring"]["buys"], reverse=True):
        s = d["scoring"]
        sig_color = OVERALL_COLORS.get(s["overall"], "")
        atr_pct = d["atr"] / d["price"] * 100
        overall_str = s['overall'][:16].ljust(16)
        print(f"  {d['ticker']:<8} ${d['price']:>7.2f} {d['rsi']:>6.1f}  "
              f"{color(overall_str, sig_color)}  {atr_pct:>4.1f}%")
    print()


# ─── Chart ────────────────────────────────────────────────────────────────────

def plot_chart(ticker: str, save_path: str | None = None):
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates

    t = yf.Ticker(ticker)
    hist = t.history(period="6mo")
    if hist.empty:
        print(f"No data for {ticker}")
        return

    close = hist["Close"]
    dates = hist.index

    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    bb_upper = sma20 + 2 * std20
    bb_lower = sma20 - 2 * std20

    # RSI
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(com=13, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(com=13, min_periods=14).mean()
    rsi = 100 - (100 / (1 + gain / loss))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), height_ratios=[3, 1])
    fig.patch.set_facecolor("#0d1117")
    for ax in [ax1, ax2]:
        ax.set_facecolor("#161b22")
        ax.tick_params(colors="#8b949e")
        ax.spines[:].set_color("#30363d")

    ax1.plot(dates, close, color="#58a6ff", linewidth=1.5, label="Price")
    ax1.plot(dates, ema20, color="#f0883e", linewidth=1, linestyle="--", label="EMA20")
    ax1.plot(dates, ema50, color="#bc8cff", linewidth=1, linestyle="--", label="EMA50")
    ax1.fill_between(dates, bb_upper, bb_lower, alpha=0.08, color="#58a6ff")
    ax1.plot(dates, bb_upper, color="#58a6ff", linewidth=0.5, linestyle=":")
    ax1.plot(dates, bb_lower, color="#58a6ff", linewidth=0.5, linestyle=":")
    ax1.set_title(f"{ticker.upper()} — 6 Month TA", color="#f0f6fc", fontsize=13, pad=10)
    ax1.legend(facecolor="#161b22", labelcolor="#8b949e", fontsize=8)
    ax1.yaxis.label.set_color("#8b949e")

    ax2.plot(dates, rsi, color="#79c0ff", linewidth=1.2)
    ax2.axhline(70, color="#f85149", linewidth=0.8, linestyle="--", alpha=0.7)
    ax2.axhline(30, color="#3fb950", linewidth=0.8, linestyle="--", alpha=0.7)
    ax2.axhline(50, color="#484f58", linewidth=0.5)
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("RSI", color="#8b949e", fontsize=9)
    ax2.fill_between(dates, rsi, 50, where=rsi >= 50, alpha=0.15, color="#3fb950")
    ax2.fill_between(dates, rsi, 50, where=rsi < 50, alpha=0.15, color="#f85149")

    for ax in [ax1, ax2]:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
        ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha="right", fontsize=8)

    plt.tight_layout()
    out = save_path or f"{ticker.upper()}_ta.png"
    plt.savefig(out, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close()
    print(f"  Chart saved → {out}")
    return out


# ─── Watchlist ────────────────────────────────────────────────────────────────

DEFAULT_WATCHLIST = [
    "GOOG", "AAPL", "MSFT", "NVDA", "META",
    "AMZN", "TSLA", "AMD", "TSM", "NFLX",
]


def load_watchlist() -> list[str]:
    import os, json
    path = os.path.join(os.path.dirname(__file__), "watchlist.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return DEFAULT_WATCHLIST


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Technical Analysis CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ta.py GOOG
  python ta.py GOOG AAPL MSFT
  python ta.py --chart GOOG
  python ta.py --watchlist
  python ta.py --summary GOOG AAPL NVDA
        """,
    )
    parser.add_argument("tickers", nargs="*", help="Ticker(s) to analyse")
    parser.add_argument("--chart", metavar="TICKER", help="Generate price chart with indicators")
    parser.add_argument("--watchlist", action="store_true", help="Run TA on default/saved watchlist")
    parser.add_argument("--summary", action="store_true", help="Show compact summary table only")
    args = parser.parse_args()

    print(f"\n  {BOLD}Technical Analysis{RESET}  {color(str(date.today()), DIM)}")

    if args.chart:
        plot_chart(args.chart)
        return

    if args.watchlist:
        tickers = load_watchlist()
    elif args.tickers:
        tickers = [t.upper() for t in args.tickers]
    else:
        parser.print_help()
        return

    results = []
    for ticker in tickers:
        data = analyse(ticker)
        if data:
            results.append(data)
            if not args.summary and not args.watchlist:
                print_report(data)

    if args.summary or args.watchlist or len(tickers) > 1:
        print_watchlist_summary(results)


if __name__ == "__main__":
    main()
