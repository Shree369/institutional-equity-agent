import argparse, csv, io, json, os, sqlite3, time, hashlib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit
from math import isfinite
import analysis as a

INDEX = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
ARCHIVE = (
    "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{:%d%m%Y}.csv"
)


def get(url):
    with urlopen(url, timeout=20) as response:
        return response.read(5000000)


def rows(data):
    for r in csv.DictReader(
        io.StringIO(data.decode("utf-8-sig")), skipinitialspace=True
    ):
        yield {k.strip(): v.strip() for k, v in r.items()}


def universe(data):
    members = {r["Symbol"]: r["Series"] for r in rows(data)}
    if len(members) < 490 or len(members) > 510 or "" in members:
        raise ValueError("unexpected index")
    return members


def init(db):
    db.executescript(
        """CREATE TABLE IF NOT EXISTS bars(day TEXT,symbol TEXT,series TEXT,o REAL,h REAL,l REAL,c REAL,v INTEGER,PRIMARY KEY(day,symbol,series));
 CREATE TABLE IF NOT EXISTS sources(day TEXT PRIMARY KEY,url TEXT,sha256 TEXT);"""
    )


def ingest(db, d, data):
    batch = []
    for r in rows(data):
        if datetime.strptime(r["DATE1"], "%d-%b-%Y").date() != d:
            raise ValueError("date mismatch")
        if r["SERIES"] not in ("BE", "EQ", "RR"):
            continue
        o, h, l, c = [
            float(r[k])
            for k in ("OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE")
        ]
        v = int(r["TTL_TRD_QNTY"])
        if not (
            all(map(isfinite, (o, h, l, c)))
            and 0 < l <= min(o, c) <= max(o, c) <= h
            and v >= 0
        ):
            raise ValueError("bad bar")
        batch.append((d.isoformat(), r["SYMBOL"], r["SERIES"], o, h, l, c, v))
    if not batch:
        raise ValueError("empty file")
    with db:
        db.execute("DELETE FROM bars WHERE day=?", (d.isoformat(),))
        db.executemany("INSERT INTO bars VALUES(?,?,?,?,?,?,?,?)", batch)
        db.execute(
            "INSERT OR REPLACE INTO sources VALUES(?,?,?)",
            (d.isoformat(), ARCHIVE.format(d), hashlib.sha256(data).hexdigest()),
        )


def error(e):
    return f"HTTP {e.code}" if isinstance(e, HTTPError) else type(e).__name__


def mcp(url):
    if not url:
        return "unconfigured"
    if urlsplit(url).scheme != "https":
        return "invalid endpoint"
    payload = dict(
        jsonrpc="2.0",
        id=1,
        method="initialize",
        params=dict(
            protocolVersion="2025-06-18",
            capabilities={},
            clientInfo=dict(name="research", version="1"),
        ),
    )
    req = Request(
        url,
        json.dumps(payload).encode(),
        {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    try:
        with urlopen(req, timeout=12) as res:
            if res.headers.get_content_type() == "text/event-stream":
                msg = json.loads(
                    next(line[5:] for line in res if line.startswith(b"data:"))
                )
            else:
                msg = json.load(res)
        if (
            msg.get("id") == 1
            and msg["result"]["serverInfo"]["name"]
            and msg["result"]["protocolVersion"]
        ):
            return "initialize succeeded"
        return "invalid response"
    except Exception as e:
        return error(e)


def screen(db, members, day, filings, start=""):
    prices = {s: {} for s in members}
    dates = [
        r[0]
        for r in db.execute("SELECT day FROM sources WHERE day BETWEEN ? AND ? ORDER BY day", (start, day))
    ]
    for d, s, series, c in db.execute(
        "SELECT day,symbol,series,c FROM bars WHERE day BETWEEN ? AND ? ORDER BY day", (start, day)
    ):
        if members.get(s) == series:
            prices[s][d] = c
    results = {}
    for s, history in prices.items():
        p = list(history.values())
        complete = list(history) == dates
        tech = a.technical(p) if complete else None
        results[s] = dict(
            series=members[s],
            observations=len(p),
            close=history.get(day),
            technical=tech,
            backtest=a.backtest(p) if complete else None,
            statement=filings.get(s),
            passes=bool(
                tech
                and day in history
                and p[-1] > tech["sma20"]
                and tech["momentum20"] > 0
            ),
        )
    ranked = sorted(
        (s for s in results if results[s]["passes"]),
        key=lambda s: -results[s]["technical"]["momentum20"],
    )
    basket = [s for s, h in prices.items() if list(h) == dates and day in h]
    risk = (
        a.risk(prices, {s: 1 / len(basket) for s in basket})
        if basket and len(dates) >= 3
        else None
    )
    return dict(
        securities=results, ranked=ranked, equal_weight_members=basket, risk=risk
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=45)
    args = parser.parse_args()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    day = today.isoformat()
    db = sqlite3.connect("market.sqlite")
    init(db)
    report = dict(
        as_of=day,
        issues={},
        index=INDEX,
        mcp=mcp(os.getenv("NSE_MCP_URL")),
        basis="Current constituents and series, raw closes, incomplete sessions possible. Diagnostic only.",
    )
    issues = report["issues"]
    try:
        raw = get(INDEX)
        members = universe(raw)
        report["index_sha256"] = hashlib.sha256(raw).hexdigest()
    except Exception as e:
        issues["index"] = error(e)
        members = {}
    for i in range(args.days):
        d = today - timedelta(days=i)
        if d.weekday() > 4 or (
            i
            and db.execute(
                "SELECT 1 FROM sources WHERE day=?", (d.isoformat(),)
            ).fetchone()
        ):
            continue
        try:
            ingest(db, d, get(ARCHIVE.format(d)))
        except Exception as e:
            issues[d.isoformat()] = "date mismatch" if str(e) == "date mismatch" else error(e)
        time.sleep(1)
    filings = {}
    path = Path("private/filings.csv")
    if path.exists():
        for r in rows(path.read_bytes()):
            try:
                s = r["symbol"]
                if (
                    date.fromisoformat(r["published"]) <= today
                    and r["published"] > filings.get(s, {}).get("published", "")
                    and r["source"].startswith("https://")
                ):
                    filings[s] = a.filing(r)
            except (ValueError, KeyError):
                issues["filings"] = "invalid row"
    start = (today - timedelta(days=args.days - 1)).isoformat()
    report.update(screen(db, members, day, filings, start))
    report["sources"] = db.execute("SELECT * FROM sources WHERE day BETWEEN ? AND ? ORDER BY day", (start, day)).fetchall()
    covered = sum(x["close"] is not None for x in report["securities"].values())
    analyzed = sum(x["technical"] is not None for x in report["securities"].values())
    report["coverage"] = dict(
        members=len(members),
        current=covered,
        technical=analyzed,
        filings=len(members.keys() & filings.keys()),
    )
    Path("reports").mkdir(exist_ok=True)
    Path(f"reports/{day}.json").write_text(
        json.dumps(report, indent=2, allow_nan=False)
    )
    print(day, report["coverage"], "issues", len(issues))
    if not members or not covered or not analyzed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
