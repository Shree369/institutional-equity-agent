"""Research calculations. Prices in INR, returns and rates as fractions."""

from math import isfinite, sqrt
from statistics import mean, stdev


def fundamentals(f):
    return dict(
        net_margin=f["profit"] / f["sales"],
        roe=f["profit"] / f["equity"],
        debt_equity=f["debt"] / f["equity"],
        fcff=f["ebit"] * (1 - f["tax"]) + f["da"] - f["capex"] - f["delta_wc"],
    )


def forensic(f):
    accrual = (f["profit"] - f["cfo"]) / f["assets"]
    flags = []
    if accrual > 0.1:
        flags.append("high_accruals")
    if f["profit"] > 0 and f["cfo"] < 0:
        flags.append("negative_operating_cash_with_profit")
    if f["receivables"] / f["prior_receivables"] - f["sales"] / f["prior_sales"] > 0.15:
        flags.append("receivables_outpace_sales")
    return dict(accrual_ratio=accrual, review=flags)


def dcf(fcff, net_debt, shares, growth=0.06, wacc=0.12, terminal=0.04):
    if not (fcff > 0 and shares > 0 and wacc > terminal >= 0 and growth > -1):
        raise ValueError("invalid DCF inputs")
    flows = [fcff * ((1 + growth) / (1 + wacc)) ** t for t in range(1, 6)]
    return (
        sum(flows) + flows[-1] * (1 + terminal) / (wacc - terminal) - net_debt
    ) / shares


def filing(row):
    f = {
        k: float(row[k])
        for k in "sales prior_sales profit equity debt cash ebit tax da capex delta_wc cfo assets receivables prior_receivables shares".split()
    }
    if (
        not all(map(isfinite, f.values()))
        or min(
            f[k]
            for k in "sales prior_sales equity assets prior_receivables shares".split()
        )
        <= 0
        or not 0 <= f["tax"] <= 1
        or min(f[k] for k in "cash debt da capex receivables".split()) < 0
    ):
        raise ValueError("invalid statement")
    ratios = fundamentals(f)
    values = (
        {
            str(w): dcf(ratios["fcff"], f["debt"] - f["cash"], f["shares"], wacc=w)
            for w in (0.10, 0.12, 0.14)
        }
        if ratios["fcff"] > 0
        else None
    )
    return dict(
        **ratios,
        **forensic(f),
        dcf_inr_by_wacc=values,
        source=row["source"],
        published=row["published"]
    )


def technical(p):
    if len(p) < 21:
        return None
    changes = [b - a for a, b in zip(p[-15:], p[-14:])]
    total = sum(map(abs, changes))
    return dict(
        sma20=mean(p[-20:]),
        momentum20=p[-1] / p[-21] - 1,
        rsi14=100 * sum(max(x, 0) for x in changes) / total if total else 50,
    )


def stats(r):
    if len(r) < 2:
        raise ValueError("insufficient returns")
    wealth = peak = 1
    draw = 0
    for x in r:
        wealth *= 1 + x
        peak = max(peak, wealth)
        draw = min(draw, wealth / peak - 1)
    return dict(
        period_return=wealth - 1,
        max_drawdown=draw,
        annual_volatility=stdev(r) * sqrt(252),
        historical_var95=max(0, -sorted(r)[int(0.05 * len(r))]),
        sessions=len(r),
    )


def risk(prices, weights):
    if (
        not weights
        or any(not isfinite(x) or x <= 0 for x in weights.values())
        or abs(sum(weights.values()) - 1) > 1e-8
    ):
        raise ValueError("invalid weights")
    dates = sorted(set.intersection(*(set(prices[s]) for s in weights)))
    returns = [
        sum(w * (prices[s][b] / prices[s][a] - 1) for s, w in weights.items())
        for a, b in zip(dates, dates[1:])
    ]
    result = stats(returns)
    result.update(
        start=dates[0],
        end=dates[-1],
        max_weight=max(weights.values()),
        limit_breaches=[
            k
            for k, v in dict(
                max_weight=0.1, annual_volatility=0.25, max_drawdown=0.15
            ).items()
            if abs(result.get(k, max(weights.values()))) > v
        ],
    )
    return result


def backtest(p, cost=0.001):
    # Yesterday's close generates today's closing order, effective next interval.
    if len(p) < 23:
        return None
    held = 0
    returns = []
    trades = 0
    for i in range(20, len(p) - 1):
        target = int(p[i - 1] > mean(p[i - 20 : i]))
        turnover = abs(target - held)
        returns.append((1 - cost * turnover) * (1 + target * (p[i + 1] / p[i] - 1)) - 1)
        trades += turnover
        held = target
    return dict(**stats(returns), trades=trades, buy_hold=p[-1] / p[20] - 1)
