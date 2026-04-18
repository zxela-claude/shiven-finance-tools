#!/usr/bin/env python3
"""
Watchlist screener — scans a list of tickers and ranks by signal strength.
Identifies the best potential entries for the next trading session.

Usage:
    python screener.py                    # uses watchlist.json
    python screener.py GOOG AAPL NVDA    # custom list
    python screener.py --monday           # Monday opening prep report
"""

import sys
import json
import os
import argparse
from datetime import date, datetime

# reuse the ta module
sys.path.insert(0, os.path.dirname(__file__))
from ta import analyse, load_watchlist, BOLD, RESET, DIM, OVERALL_COLORS, SIGNAL_COLORS, color


def rank_entries(results: list[dict]) -> list[dict]:
    """Score each ticker for entry quality. Higher = better setup."""
    scored = []
    for d in results:
        s = d["scoring"]
        rsi = d["rsi"]
        bb = d["bb"]
        atr_pct = d["atr"] / d["price"] * 100
        vol = d["vol"]

        entry_score = 0

        # Momentum (MACD bullish cross)
        if d["macd"]["bullish"] and d["macd"]["histogram"] > 0:
            entry_score += 2

        # RSI in sweet spot (40-60 = trending, not exhausted)
        if 40 <= rsi <= 60:
            entry_score += 2
        elif 30 <= rsi < 40:
            entry_score += 3  # oversold recovery
        elif rsi > 70:
            entry_score -= 2  # overbought

        # Not at Bollinger upper (not overextended)
        if not bb["bearish"]:
            entry_score += 1
        if bb["pct_b"] < 0.3:
            entry_score += 1  # near lower band = potential bounce

        # Volume confirmation
        if vol["high"]:
            entry_score += 1

        # Price above EMA200 (long-term trend filter)
        if d["price"] > d["ema"]["ema200"]:
            entry_score += 1

        # Reasonable volatility (not too wild)
        if 1.5 <= atr_pct <= 4.0:
            entry_score += 1

        scored.append({**d, "entry_score": entry_score})

    return sorted(scored, key=lambda x: x["entry_score"], reverse=True)


def print_screener_report(results: list[dict], title: str = "Screener Report"):
    today = date.today().strftime("%a %b %d, %Y")
    print(f"\n  {BOLD}{title}{RESET}  —  {color(today, DIM)}")
    print(color(f"  {'─'*65}", DIM))

    ranked = rank_entries(results)

    # Top setups
    top = [r for r in ranked if r["entry_score"] >= 4]
    avoid = [r for r in ranked if r["entry_score"] <= 1]
    watch = [r for r in ranked if 2 <= r["entry_score"] <= 3]

    if top:
        print(f"\n  {color('▲ BEST SETUPS', BOLD)}")
        for d in top:
            s = d["scoring"]
            sig_color = OVERALL_COLORS.get(s["overall"], "")
            atr_pct = d["atr"] / d["price"] * 100
            support = max(d["ema"]["ema20"], d["bb"]["middle"])
            stop = round(support - d["atr"] * 1.5, 2)
            target = round(d["price"] + d["atr"] * 3, 2)
            overall_str = s['overall'][:16].ljust(16)
            print(
                f"  {BOLD}{d['ticker']:<6}{RESET}  ${d['price']:>8.2f}  "
                f"RSI {d['rsi']:>5.1f}  {color(overall_str, sig_color)}  "
                f"Score {d['entry_score']}/10"
            )
            print(
                f"  {'':6}  Entry near ${support:.2f}  |  Stop ${stop}  |  Target ${target}  |  ATR {atr_pct:.1f}%"
            )
            print()

    if watch:
        print(f"  {color('◆ WATCH / WAIT', BOLD)}")
        for d in watch:
            s = d["scoring"]
            sig_color = OVERALL_COLORS.get(s["overall"], "")
            overall_str = s['overall'][:16].ljust(16)
            print(
                f"  {d['ticker']:<6}  ${d['price']:>8.2f}  RSI {d['rsi']:>5.1f}  "
                f"{color(overall_str, sig_color)}  Score {d['entry_score']}/10"
            )
        print()

    if avoid:
        print(f"  {color('▼ AVOID / OVERBOUGHT', DIM)}")
        for d in avoid:
            s = d["scoring"]
            label = f"{d['ticker']}  ${d['price']:.2f}  RSI {d['rsi']}"
            print(f"  {color(label, DIM)}")
        print()

    # Full table
    print(color(f"  {'─'*65}", DIM))
    header = f"  {'TICKER':<7} {'PRICE':>8} {'RSI':>6} {'MACD':>6} {'BB%':>5} {'SCORE':>6}  SIGNAL"
    print(color(header, BOLD))
    print(color(f"  {'─'*65}", DIM))
    for d in ranked:
        s = d["scoring"]
        sig_color = OVERALL_COLORS.get(s["overall"], "")
        macd_str = f"{'+' if d['macd']['bullish'] else '-'}{abs(d['macd']['histogram']):.2f}"
        print(
            f"  {d['ticker']:<7} ${d['price']:>7.2f} {d['rsi']:>6.1f} {macd_str:>6} "
            f"{d['bb']['pct_b']:>5.2f} {d['entry_score']:>6}  "
            f"{color(s['overall'][:18], sig_color)}"
        )
    print()


def main():
    parser = argparse.ArgumentParser(description="Watchlist screener & entry ranker")
    parser.add_argument("tickers", nargs="*", help="Tickers to screen (default: watchlist.json)")
    parser.add_argument("--monday", action="store_true", help="Format as Monday opening prep report")
    args = parser.parse_args()

    tickers = [t.upper() for t in args.tickers] if args.tickers else load_watchlist()
    title = "Monday Opening Prep" if args.monday else "Screener Report"

    print(f"\n  Fetching data for {len(tickers)} tickers...", end="", flush=True)
    results = []
    for ticker in tickers:
        data = analyse(ticker)
        if data:
            results.append(data)
        print(".", end="", flush=True)
    print()

    if not results:
        print("  No data retrieved.")
        return

    print_screener_report(results, title)


if __name__ == "__main__":
    main()
