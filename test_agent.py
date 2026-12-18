"""Dimensionless arithmetic fixtures only. No market observations or performance claims."""

import unittest, sqlite3, io, json, tempfile, os
from unittest.mock import patch
from contextlib import chdir, redirect_stdout
from pathlib import Path
from datetime import date
import agent as g
import analysis as a
import summary


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        g.init(self.db)
        self.addCleanup(self.db.close)
        self.f = dict(
            sales=10,
            profit=2,
            equity=4,
            debt=1,
            ebit=4,
            tax=0.25,
            da=1,
            capex=1,
            delta_wc=1,
            cfo=-1,
            assets=10,
            prior_sales=10,
            receivables=2,
            prior_receivables=1,
        )

    def test_fundamentals(self):
        self.assertEqual(
            a.fundamentals(self.f),
            dict(net_margin=0.2, roe=0.5, debt_equity=0.25, fcff=2),
        )

    def test_forensic(self):
        self.assertEqual(len(a.forensic(self.f)["review"]), 3)

    def test_dcf(self):
        self.assertAlmostEqual(a.dcf(1, 2, 2, 0, 0.1, 0), 4)
        self.assertRaises(ValueError, a.dcf, 1, 0, 1, terminal=0.12)

    def test_technical(self):
        self.assertEqual(a.technical(list(range(1, 22)))["rsi14"], 100)
        self.assertIsNone(a.technical([1]))

    def test_risk(self):
        r = a.risk({"X": {1: 2, 2: 1, 3: 2}}, {"X": 1})
        self.assertEqual(r["max_drawdown"], -0.5)
        self.assertIn("max_weight", r["limit_breaches"])
        self.assertRaises(ValueError, a.risk, {}, {"X": -1})

    def test_lag_and_cost(self):
        p = [1] * 20 + [2, 4, 4]
        self.assertAlmostEqual(a.backtest(p)["period_return"], -0.001)
        self.assertIsNone(a.backtest(p[:-1]))

    def test_ingest(self):
        data = b"SYMBOL, SERIES, DATE1, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, CLOSE_PRICE, TTL_TRD_QNTY\nX, EQ, 01-Jan-2000,1,2,1,2,1"
        d = date(2000, 1, 1)
        for _ in range(2):
            g.ingest(self.db, d, data)
        self.assertRaises(
            ValueError, g.ingest, self.db, d, data.replace(b",2,1,2", b",1,1,2")
        )
        self.assertEqual(self.db.execute("select c from bars").fetchall(), [(2,)])

    def test_screen(self):
        for i in range(1, 24):
            d = str(i).zfill(2)
            self.db.execute("insert into sources(day) values(?)", (d,))
            self.db.execute(
                "insert into bars(day,symbol,series,c) values(?,'X','EQ',?)", (d, i)
            )
        self.assertEqual(
            g.screen(self.db, {"X": "EQ", "Y": "EQ"}, d, {})["ranked"], ["X"]
        )
        self.assertEqual(g.screen(self.db, {"X": "EQ"}, "24", {})["ranked"], [])

    def test_index(self):
        self.assertRaises(ValueError, g.universe, b"Symbol,Series\nX,EQ")

    @patch("agent.urlopen")
    def test_mcp(self, m):
        self.assertEqual(g.mcp(None), "unconfigured")
        m.return_value.__enter__.return_value.read.return_value = b'{"id":1,"result":{"serverInfo":{"name":"test"},"protocolVersion":"2025-06-18"}}'
        self.assertEqual(g.mcp("https://example.invalid"), "initialize succeeded")
        self.assertEqual(json.loads(m.call_args.args[0].data)["method"], "initialize")

    @patch("sys.argv", ["agent.py", "--days", "0"])
    @patch(
        "agent.get",
        return_value=b"Symbol,Series\n"
        + b"".join(f"X{i},EQ\n".encode() for i in range(500)),
    )
    @patch.dict(os.environ, {"NSE_MCP_URL": ""})
    def test_report(self, _):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(
            io.StringIO()
        ) as out:
            Path("private").mkdir()
            Path("private/filings.csv").write_text(
                "symbol,published,source\nX1,9999-01-01,https://example.invalid"
            )
            self.assertRaises(SystemExit, g.main)
            r = json.loads(next(Path("reports").glob("*")).read_text())
            self.assertEqual(r["issues"], {})
            self.assertIsNone(r["securities"]["X1"]["statement"])
            summary.render(r)
            self.assertIn("Coverage", out.getvalue())
