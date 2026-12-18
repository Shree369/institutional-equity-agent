# Indian equity research

Read-only Python 3.12 research pipeline. Research prototype, unsuitable for investment decisions. No broker integrations, credentials, order submission or paid services.

## Run

From the repository root, use a clean Python 3.12 environment with system time zones. No pip dependencies.

```sh
python3 -m unittest -v
python3 agent.py --days 45
python3 summary.py
```

The CLI downloads the current [Nifty 500 CSV](https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv) and weekday [NSE daily archives](https://www.nseindia.com/all-reports) using the public file pattern in agent.py. Only use where source terms permit automated access and derived reporting. Public access alone does not establish institutional licensing or redistribution rights. No access-control workarounds. No raw files in Git.

The SQLite database market.sqlite stores verified EQ, BE and RR daily bars keyed by date, ticker and series. Each file is validated before atomic replacement. Source URLs and SHA-256 hashes accompany the observations. Historical days already present are reused. Use a clean directory for revised history. Increase --days for longer calendar windows. Reports overwrite reports/YYYY-MM-DD.json for the same IST date. Missing values stay null. Exit 1 indicates no universe, no current coverage or no technical coverage. Check issues and coverage even on success.

## Model assumptions

* Screen current symbol and series matches with complete coverage across accepted files. Rank closes above SMA20 with positive 20-session momentum by descending momentum. RSI uses simple 14-change sums, flat = 50.
* Each backtest starts in cash. A close above the trailing 20-close average triggers long exposure at the following close, otherwise cash. Charge 10 bp per position change, mark open holdings at the end. Compare with frictionless buy-and-hold over identical dates. Minimum 23 observations. Cash earns zero. No taxes, dividends, split adjustment, liquidity model or terminal liquidation.
* Risk uses daily rebalanced equal weights across complete current histories. Flag weights above 10%, annualized volatility above 25% (252 sessions), or drawdown beyond 15%. Historical 95% VaR uses the lower 5% daily return order statistic floored at zero loss. These example limits do not enforce trades. No account inputs required.
* Returns and ratios are fractions. Survivorship bias, missing sessions, corporate actions, ticker changes and short samples can materially distort every estimate. No historical membership, exchange calendar, walk-forward validation or adjusted total-return feed. Weekends including special sessions are skipped. Missing files may be holidays. Never interpret a short run as evidence of performance.

## Optional annual filings

No verified free automated statement feed is connected. For nonfinancial businesses only, normalize permitted public audited consolidated annual filings locally into private/filings.csv. Use the following header.

```csv
symbol,published,source,sales,prior_sales,profit,equity,debt,cash,ebit,tax,da,capex,delta_wc,cfo,assets,receivables,prior_receivables,shares
```

Use NSE ticker, ISO publication date, public HTTPS filing URL, absolute INR amounts, tax fraction, positive depreciation/amortization and capex, signed increase in operating working capital and actual diluted share count. Prior values refer to the preceding fiscal year. Latest valid publication through report date wins. Check freshness, share basis, nonpositive denominators and source accuracy manually. These inputs never enter historical signals.

Net margin, ROE on ending equity and debt/equity accompany review flags for accruals above 10% of assets, profitable negative operating cash flow and receivables growth exceeding sales growth by over 15 percentage points. Flags warrant investigation. Five-year FCFF DCF uses EBIT after tax plus depreciation less capex and working capital increase, 6% growth, 4% perpetual growth, 10/12/14% WACC and subtracts net debt. No valuation for nonpositive FCFF. Illustrative assumptions require issuer-specific review.

## Operations and blockers

* The workflow targets a standard public GitHub-hosted Linux runner at 14:17 UTC (19:47 IST) Monday through Friday, on main pushes and manual dispatch. Scheduling may be delayed. Each run rebuilds SQLite, tests first and publishes a derived Markdown job summary. Full JSON and database stay ephemeral on runners. No paid runners, paid data, artifact storage or private portfolio uploads. Keep private files outside Git and never put secrets in source URLs.
* Optional Actions secret or local environment variable NSE_MCP_URL must be a trusted, authorized free HTTPS MCP endpoint. Only the initialize request is tested. No server tools are invoked. No verified endpoint was supplied, so only mocked connectivity was tested. Authentication flows are unsupported.
* Cloud run dated 2026-12-18 IST found 500 current matches and 499 complete technical histories. November 10 and 24 archive responses carried the previous date and were rejected. No verified filings were provided. Scheduled runs have no statement inputs, leaving fundamental, forensic and valuation sections unavailable until sourced. Public download availability from GitHub runners remains unverified.
* Initial deployment blocked. GitHub denied HTTPS push to main (403) despite account-level push permission. Integration access to Actions settings also returned 403. Verify connector contents and workflows write permissions and that repository Actions are enabled. From the committed checkout run `git push -u origin main` with authorized access, then check the first Actions run, coverage and summary. Scheduled execution requires the workflow on the default branch. No successful hosted run has been confirmed.
