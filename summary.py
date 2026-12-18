"""Public allowlist. Never print raw bars, endpoint details or filing inputs."""

import json
import re
from pathlib import Path


def render(report):
    print("# Nifty 500 research", report["as_of"])
    print(report["basis"])
    print("\nCoverage", report["coverage"])
    print("\nMCP", report["mcp"])
    print("\nUnavailable downloads or invalid inputs", report["issues"])
    print("\nEqual-weight risk", report["risk"])
    print("\nPasses", len(report["ranked"]))
    print(
        "\nSymbol | 20-session return | RSI | Lagged SMA return | Buy and hold | Backtest sessions"
    )
    print("---|---:|---:|---:|---:|---:")
    for symbol in report["ranked"]:
        if not re.fullmatch(r"[A-Z0-9&._-]+", symbol):
            continue
        item = report["securities"][symbol]
        t = item["technical"]
        b = item["backtest"]
        comparison = (
            f"{b['period_return']:.2%} | {b['buy_hold']:.2%} | {b['sessions']}"
            if b
            else "— | — | —"
        )
        print(f"{symbol} | {t['momentum20']:.2%} | {t['rsi14']:.1f} | {comparison}")


if __name__ == "__main__":
    files = sorted(Path("reports").glob("*.json"))
    if files:
        render(json.loads(files[-1].read_text()))
    else:
        print("No report produced. Check job status.")
