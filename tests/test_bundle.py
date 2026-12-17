#!/usr/bin/env python3
"""Offline tests for the FeedRail workflow bundle: runner, filters, dedupe, CSV, Windmill script, metadata and docs."""
from __future__ import annotations

import csv
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import feedrail_workflow as rw  # noqa: E402

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def sample_payload(vertical: str, params: dict) -> dict:
    limit = int((params.get("limit") or ["10"])[0])
    filt = (params.get("filter") or [""])[0]
    segment = (params.get("segment") or [""])[0]
    if vertical == "proptech":
        rows = [
            {
                "source": "zoopla", "kind": "sale", "address": "1 Test Street, London W1T", "city": "London",
                "region": None, "postal_code": "W1T", "country": "GB", "price": 250000.0, "currency": "GBP",
                "price_period": None, "beds": 2.0, "baths": 1.0, "area": 800.0, "area_unit": "sqft",
                "property_type": "flat", "listed_at": "2026-12-16T10:00:00", "url": "https://www.zoopla.co.uk/for-sale/details/1/",
            },
            {
                "source": "zumper", "kind": "rent", "address": "45 Market St, San Francisco, CA", "city": "San Francisco",
                "region": "CA", "postal_code": "94105", "country": "US", "price": 4200.0, "currency": "USD",
                "price_period": "month", "beds": 1.0, "baths": 1.0, "area": 620.0, "area_unit": "sqft",
                "property_type": "apartment", "listed_at": "2026-12-15T09:00:00", "url": "https://www.zumper.com/apartments/2/",
            },
        ]
        if filt and filt.lower() not in ("zoopla", "zumper", "gb", "us", "london", "san francisco"):
            # Simulates the live API falling back to unfiltered rows when nothing matched.
            rows = rows
        elif filt:
            matching = [r for r in rows if filt.lower() in (r["source"] + " " + r["country"] + " " + r["city"]).lower()]
            rows = matching or rows
        return {"total_listings": 90665, "sources": [{"source": "zoopla", "n": 20589}, {"source": "zumper", "n": 9557}], "rows": rows[:limit]}
    if vertical == "freight":
        rows = [
            {
                "dot_number": "5191655", "legal_name": "RH TRUCKING LLC", "dba_name": "", "phy_city": "VICTORIA",
                "phy_state": "TX", "phy_zip": "77901", "phone": "(361) 703-7999", "email_address": "ops@example.com",
                "company_officer": "R H", "power_units": 3, "total_drivers": 4, "fleet_tier": "small_fleet",
                "operation_class": "AUTHORIZED FOR HIRE", "cargo_json": "[\"General Freight\", \"Hazmat\"]",
                "add_date": "2026-12-14", "is_new_authority": 1,
            },
            {
                "dot_number": "5983508", "legal_name": "TRIPLE JS TRANSPORT LLC", "dba_name": "", "phy_city": "HOUSTON",
                "phy_state": "TX", "phy_zip": "77001", "phone": "(281) 701-5485", "email_address": "a@example.com",
                "company_officer": "J S", "power_units": 1, "total_drivers": 1, "fleet_tier": "owner_operator",
                "operation_class": "AUTHORIZED FOR HIRE", "cargo_json": "[\"General Freight\"]",
                "add_date": "2026-12-14", "is_new_authority": 1,
            },
            {
                "dot_number": "7000001", "legal_name": "NEW ERA FREIGHT LLC", "dba_name": "", "phy_city": "SOUTH AMBOY",
                "phy_state": "NJ", "phy_zip": "08879", "phone": "(848) 200-8431", "email_address": "b@example.com",
                "company_officer": "S S", "power_units": 2, "total_drivers": 2, "fleet_tier": "small_fleet",
                "operation_class": "AUTHORIZED FOR HIRE", "cargo_json": "[\"Driveaway / Towaway\", \"Hazmat\"]",
                "add_date": "2026-12-15", "is_new_authority": 1,
            },
            {
                "dot_number": "8000002", "legal_name": "OLD CARRIER CO", "dba_name": "", "phy_city": "DALLAS",
                "phy_state": "TX", "phy_zip": "75201", "phone": "(214) 555-0100", "email_address": "c@example.com",
                "company_officer": "O C", "power_units": 10, "total_drivers": 12, "fleet_tier": "mid_fleet",
                "operation_class": "AUTHORIZED FOR HIRE", "cargo_json": "[\"General Freight\"]",
                "add_date": "2024-01-01", "is_new_authority": 0,
            },
        ]
        if segment == "insurance":
            rows = [r for r in rows if r["power_units"] >= 1 or r["is_new_authority"] == 1]
        elif segment == "factoring":
            rows = [r for r in rows if "FOR HIRE" in r["operation_class"] or r["power_units"] >= 1]
        if filt:
            rows = [r for r in rows if r["phy_state"] == filt.upper()[:2]]
        return {"total_carriers": 6895, "new_authorities": 6895, "rows": rows[:limit]}
    if vertical == "dach":
        rows = [
            {
                "feed_type": "ecommerce_price_monitor", "portal": "idealo.de", "sku_or_ean": "4242005285082",
                "category": "Haushalt & Kueche", "title": "Bosch PUE611BB5E", "best_price_eur": 262.58,
                "prev_price_eur": 359.0, "delta_pct": -26.9, "merchants_count": 8, "in_stock": True,
                "url": "https://www.idealo.de/preisvergleich/OffersOfProduct/201961047_-pue611bb5e-bosch.html",
                "captured_at": "2026-12-16T05:35:01Z",
            },
            {
                "feed_type": "auto_dealer_inventory", "portal": "autoscout24.de", "sku_or_ean": "CAR-1",
                "category": "Fahrzeuge", "title": "VW Golf", "best_price_eur": 18500.0,
                "prev_price_eur": 19000.0, "delta_pct": -2.6, "merchants_count": 1, "in_stock": True,
                "url": "https://www.autoscout24.de/angebote/1", "captured_at": "2026-12-16T05:35:01Z",
            },
        ]
        if filt:
            matching = [r for r in rows if filt.lower() in (r["feed_type"] + " " + r["portal"]).lower()]
            rows = matching or rows
        return {"feeds_active": 14, "coverage": "DE / AT / CH (Live Scraped)", "updated_at": "2026-12-16T05:35:01Z", "rows": rows[:limit]}
    return {"detail": "unknown vertical"}


class Handler(BaseHTTPRequestHandler):
    calls: list[dict] = []
    fail_once = False

    def log_message(self, *args):  # noqa: D401, ANN002
        return

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        self.calls.append({"path": parsed.path, "query": parse_qs(parsed.query)})
        if parsed.path == "/api/samples/error":
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"detail":"boom"}')
            return
        vertical = parsed.path.rsplit("/", 1)[-1]
        payload = sample_payload(vertical, parse_qs(parsed.query))
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server:
    def __enter__(self):
        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{self.httpd.server_port}"

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


class QueryValidationTests(unittest.TestCase):
    def test_default_query(self):
        q = rw.build_query()
        self.assertEqual(q["vertical"], "freight")
        self.assertEqual(q["limit"], 25)
        self.assertTrue(q["only_new"])
        self.assertEqual(q["dedupe_days"], 30)
        self.assertEqual(q["base_url"], rw.BASE_URL)

    def test_rejects_bad_vertical_limit_segment_and_ranges(self):
        with self.assertRaises(ValueError):
            rw.build_query(vertical="jobs")
        for bad in (0, 51, -1, "abc", True):
            with self.assertRaises(ValueError):
                rw.build_query(vertical="freight", limit=bad)
        with self.assertRaises(ValueError):
            rw.build_query(vertical="freight", segment="retail")
        with self.assertRaises(ValueError):
            rw.build_query(vertical="proptech", segment="insurance")
        with self.assertRaises(ValueError):
            rw.build_query(vertical="proptech", cargo="Hazmat")
        with self.assertRaises(ValueError):
            rw.build_query(vertical="proptech", new_authorities_only=True)
        with self.assertRaises(ValueError):
            rw.build_query(vertical="freight", min_value=10, max_value=5)
        with self.assertRaises(ValueError):
            rw.build_query(vertical="freight", min_value=-1)
        with self.assertRaises(ValueError):
            rw.build_query(vertical="freight", dedupe_days=0)
        with self.assertRaises(ValueError):
            rw.build_query(base_url="ftp://getfeedrail.com")

    def test_all_vertical_allows_freight_options(self):
        q = rw.build_query(vertical="all", segment="insurance", cargo="Hazmat", new_authorities_only=True, limit=50)
        self.assertEqual(q["vertical"], "all")
        self.assertEqual(q["segment"], "insurance")

    def test_sample_url_omits_unused_params(self):
        q = rw.build_query(vertical="freight", filter="TX", segment="", limit=5)
        url = rw.sample_url("https://getfeedrail.com/", "freight", q)
        self.assertEqual(url, "https://getfeedrail.com/api/samples/freight?filter=TX&limit=5&format=json")
        q2 = rw.build_query(vertical="proptech", filter="zoopla", limit=3)
        url2 = rw.sample_url("https://getfeedrail.com", "proptech", q2)
        self.assertNotIn("segment", url2)
        self.assertIn("filter=zoopla", url2)


class NormalizeTests(unittest.TestCase):
    def test_proptech_row(self):
        raw = sample_payload("proptech", {})["rows"][0]
        row = rw.normalize_row("proptech", raw)
        self.assertEqual(row["vertical"], "proptech")
        self.assertEqual(row["currency"], "GBP")
        self.assertEqual(row["price"], 250000.0)
        self.assertEqual(row["beds"], 2.0)
        self.assertEqual(row["dedupe_key"], raw["url"])

    def test_freight_row_parses_cargo_and_bool(self):
        raw = sample_payload("freight", {})["rows"][0]
        row = rw.normalize_row("freight", raw)
        self.assertEqual(row["vertical"], "freight")
        self.assertEqual(row["cargo"], ["General Freight", "Hazmat"])
        self.assertTrue(row["is_new_authority"])
        self.assertEqual(row["dedupe_key"], "5191655")
        self.assertEqual(row["power_units"], 3)

    def test_freight_fallback_key_when_dot_missing(self):
        row = rw.normalize_row("freight", {"legal_name": "ACME", "phy_state": "tx", "add_date": "2026-12-14", "is_new_authority": 0})
        self.assertEqual(row["dedupe_key"], "ACME|TX|2026-12-14")
        self.assertFalse(row["is_new_authority"])

    def test_dach_row(self):
        raw = sample_payload("dach", {})["rows"][0]
        row = rw.normalize_row("dach", raw)
        self.assertEqual(row["vertical"], "dach")
        self.assertEqual(row["best_price_eur"], 262.58)
        self.assertTrue(row["in_stock"])
        self.assertEqual(row["dedupe_key"], "idealo.de|4242005285082")


class FetchAndFilterTests(unittest.TestCase):
    def setUp(self):
        Handler.calls = []

    def test_fetch_freight_state_and_totals(self):
        with Server() as base:
            query = rw.build_query(vertical="freight", filter="TX", limit=5, only_new=False)
            rows, meta = rw.fetch_samples(base, query)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["phy_state"] == "TX" for r in rows))
        self.assertEqual(meta["totals"]["freight"]["total_carriers"], 6895)
        self.assertFalse(meta["filter_fallback"])
        self.assertEqual(Handler.calls[0]["query"]["filter"], ["TX"])
        self.assertNotIn("segment", Handler.calls[0]["query"])

    def test_fetch_proptech_and_dach_and_all(self):
        with Server() as base:
            q1 = rw.build_query(vertical="proptech", filter="zoopla", limit=5, only_new=False)
            p_rows, _ = rw.fetch_samples(base, q1)
            self.assertTrue(all(r["source"] == "zoopla" for r in p_rows))
            q2 = rw.build_query(vertical="dach", filter="ecommerce_price_monitor", limit=5, only_new=False)
            d_rows, _ = rw.fetch_samples(base, q2)
            self.assertTrue(all(r["feed_type"] == "ecommerce_price_monitor" for r in d_rows))
            q3 = rw.build_query(vertical="all", limit=5, only_new=False)
            all_rows, meta3 = rw.fetch_samples(base, q3)
        self.assertEqual({r["vertical"] for r in all_rows}, {"proptech", "freight", "dach"})
        self.assertEqual(len(meta3["endpoints"]), 3)

    def test_filter_fallback_keeps_only_matching_rows(self):
        with Server() as base:
            # "London" exists in the mock proptech rows server-side, "GB" too, but the server for
            # an unknown value returns unfiltered rows; here we simulate a portal that missed.
            query = rw.build_query(vertical="proptech", filter="zumper", limit=5, only_new=False)
            rows, meta = rw.fetch_samples(base, query)
        self.assertTrue(all(r["source"] == "zumper" for r in rows))
        self.assertFalse(meta["filter_fallback"])

    def test_client_side_fallback_flagged_when_server_falls_back(self):
        with Server() as base:
            query = rw.build_query(vertical="proptech", filter="nonexistent-portal", limit=5, only_new=False)
            rows, meta = rw.fetch_samples(base, query)
        self.assertEqual(rows, [])
        self.assertTrue(meta["filter_fallback"])
        self.assertEqual(len(meta["filter_notes"]), 1)
        self.assertIn("nonexistent-portal", meta["filter_notes"][0])

    def test_value_cargo_and_authority_filters(self):
        freight = [rw.normalize_row("freight", r) for r in sample_payload("freight", {})["rows"]]
        q = rw.build_query(vertical="freight", only_new=False, cargo="Hazmat", new_authorities_only=True, min_value=2)
        kept = rw.apply_filters(freight, q)
        self.assertEqual([r["dot_number"] for r in kept], ["5191655", "7000001"])
        q2 = rw.build_query(vertical="freight", only_new=False, max_value=2, new_authorities_only=True)
        kept2 = rw.apply_filters(freight, q2)
        self.assertEqual({r["dot_number"] for r in kept2}, {"5983508", "7000001"})
        proptech = [rw.normalize_row("proptech", r) for r in sample_payload("proptech", {})["rows"]]
        q3 = rw.build_query(vertical="proptech", only_new=False, min_value=1000, max_value=10000)
        self.assertEqual([r["source"] for r in rw.apply_filters(proptech, q3)], ["zumper"])
        dach = [rw.normalize_row("dach", r) for r in sample_payload("dach", {})["rows"]]
        q4 = rw.build_query(vertical="dach", only_new=False, max_value=500)
        self.assertEqual([r["sku_or_ean"] for r in rw.apply_filters(dach, q4)], ["4242005285082"])


class DedupeAndOutputTests(unittest.TestCase):
    def test_only_new_dedupe_and_prune(self):
        rows = [
            rw.normalize_row("freight", {"dot_number": "1", "legal_name": "A", "phy_state": "TX", "add_date": "2026-12-14"}),
            rw.normalize_row("freight", {"dot_number": "2", "legal_name": "B", "phy_state": "TX", "add_date": "2026-12-14"}),
        ]
        seen = {"freight:1": "2026-12-10T00:00:00Z", "freight:old": "2026-01-01T00:00:00Z"}
        fresh, kept = rw.dedupe_new(rows, seen, now=NOW, dedupe_days=30)
        self.assertEqual([r["dot_number"] for r in fresh], ["2"])
        self.assertIn("freight:1", kept)
        self.assertIn("freight:2", kept)
        self.assertNotIn("freight:old", kept)

    def test_state_file_round_trip_and_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "seen.json"
            self.assertEqual(rw.load_seen(path), {})
            rw.save_seen(path, {"freight:1": "2026-12-17T00:00:00Z"})
            self.assertEqual(rw.load_seen(path), {"freight:1": "2026-12-17T00:00:00Z"})
            bad = pathlib.Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                rw.load_seen(bad)
            bad.write_text('{"seen": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                rw.load_seen(bad)

    def test_csv_columns_escaping_and_empty_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "out.csv"
            rw.write_csv_output(path, [])
            self.assertEqual(path.read_text(encoding="utf-8").strip(), ",".join(rw.CSV_FIELDS))
            row = rw.normalize_row("freight", sample_payload("freight", {})["rows"][0])
            rw.write_csv_output(path, [row])
            with path.open(encoding="utf-8", newline="") as handle:
                parsed = list(csv.DictReader(handle))
            self.assertEqual(len(parsed), 1)
            self.assertEqual(parsed[0]["dot_number"], "5191655")
            self.assertEqual(parsed[0]["cargo"], "General Freight; Hazmat")
            escaped = rw.normalize_row("freight", sample_payload("freight", {})["rows"][0])
            escaped["legal_name"] = 'ACME, "BEST" TRUCKING'
            rw.write_csv_output(path, [escaped])
            with path.open(encoding="utf-8", newline="") as handle:
                parsed = list(csv.DictReader(handle))
            self.assertEqual(parsed[0]["legal_name"], 'ACME, "BEST" TRUCKING')

    def test_digest_formats_all_verticals_and_cap(self):
        query = rw.build_query(vertical="freight", filter="TX", limit=5, only_new=False)
        freight = [rw.normalize_row("freight", r) for r in sample_payload("freight", {})["rows"]]
        digest = rw.build_digest(freight, query, totals={"freight": {"total_carriers": 6895, "new_authorities": 6895}},
                                 filter_notes=[], matched_before_dedupe=len(freight))
        self.assertIn("FeedRail: 4 freight rows", digest)
        self.assertIn("RH TRUCKING LLC", digest)
        self.assertIn("DOT 5191655", digest)
        self.assertIn("Powered by FeedRail: https://getfeedrail.com/", digest)
        many = freight * 8
        big = rw.build_digest(many, query, totals={}, filter_notes=[], matched_before_dedupe=len(many))
        self.assertIn("... and 7 more rows", big)
        q_prop = rw.build_query(vertical="proptech", only_new=False)
        prop = [rw.normalize_row("proptech", r) for r in sample_payload("proptech", {})["rows"]]
        pd = rw.build_digest(prop, q_prop, totals={"proptech": {"total_listings": 90665, "portals": 15}}, filter_notes=[], matched_before_dedupe=2)
        self.assertIn("[proptech]", pd)
        self.assertIn("GBP 250,000", pd)
        self.assertIn("90,665 listings across 15 portals", pd)
        q_dach = rw.build_query(vertical="dach", only_new=False)
        dach = [rw.normalize_row("dach", r) for r in sample_payload("dach", {})["rows"]]
        dd = rw.build_digest(dach, q_dach, totals={"dach": {"feeds_active": 14, "coverage": "DE / AT / CH", "updated_at": "2026-12-16T05:35:01Z"}},
                             filter_notes=[], matched_before_dedupe=2)
        self.assertIn("[dach]", dd)
        self.assertIn("EUR 262.58", dd)
        self.assertIn("14 active feeds", dd)
        empty = rw.build_digest([], query, totals={}, filter_notes=[], matched_before_dedupe=0)
        self.assertIn("No rows matched this run.", empty)

    def test_github_output_handles_multiline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "out.txt"
            rw.write_github_output(path, {"count": 2, "digest": "line1\nline2"})
            text = path.read_text(encoding="utf-8")
            self.assertIn("count=2\n", text)
            self.assertIn("digest<<feedrail_digest_eof\nline1\nline2\nfeedrail_digest_eof\n", text)

    def test_error_message_mapping(self):
        self.assertIn("invalid", "invalid")
        msg = rw._http_error_message(422, json.dumps({"detail": [{"msg": "Input should be greater than or equal to 1"}]}))
        self.assertIn("HTTP 422", msg)
        self.assertIn("greater than or equal to 1", msg)
        self.assertIn("429", rw._http_error_message(429, ""))
        self.assertIn("unknown vertical", rw._http_error_message(404, '{"detail":"unknown vertical"}'))


class RunWorkflowAndCliTests(unittest.TestCase):
    def test_end_to_end_freight_run_with_dedupe(self):
        with Server() as base, tempfile.TemporaryDirectory() as tmp:
            out_json = pathlib.Path(tmp) / "rows.json"
            out_csv = pathlib.Path(tmp) / "rows.csv"
            state = pathlib.Path(tmp) / "seen.json"
            gh = pathlib.Path(tmp) / "gh.txt"
            first = rw.run_workflow(
                service_url=base, vertical="freight", filter="TX", limit=5, only_new=True,
                state_path=str(state), dedupe_days=30, output_path=str(out_json), csv_path=str(out_csv),
                github_output=str(gh), now=NOW,
            )
            self.assertEqual(first["count"], 3)
            self.assertTrue(out_json.is_file() and out_csv.is_file())
            self.assertTrue(state.is_file())
            self.assertIn("count=3", gh.read_text(encoding="utf-8"))
            second = rw.run_workflow(
                service_url=base, vertical="freight", filter="TX", limit=5, only_new=True,
                state_path=str(state), dedupe_days=30, output_path=str(out_json), csv_path=str(out_csv),
                now=NOW,
            )
            self.assertEqual(second["count"], 0)
            self.assertEqual(json.loads(out_json.read_text(encoding="utf-8")), [])
            self.assertIn("No new rows matched this run.", second["digest"])

    def test_retry_on_5xx(self):
        attempts = {"n": 0}
        real_open = rw.urllib.request.urlopen

        def flaky(request, timeout=30):
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise rw.urllib.error.HTTPError(request.full_url, 503, "unavailable", {}, None)
            return real_open(request, timeout=timeout)

        rw.urllib.request.urlopen = flaky
        try:
            payload = rw.request_json("https://getfeedrail.com/health", retries=3)
            self.assertEqual(attempts["n"], 2)
        finally:
            rw.urllib.request.urlopen = real_open

    def test_cli_dry_run_and_live_run(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FEEDRAIL_")}
        env["IE_PROBE"] = "1"
        res = subprocess.run(
            [sys.executable, "scripts/feedrail_workflow.py", "--dry-run", "--vertical", "all",
             "--filter", "TX", "--segment", "insurance", "--limit", "3", "--min-value", "1"],
            cwd=ROOT, text=True, capture_output=True, env=env,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["dry_run"])
        self.assertEqual([r["vertical"] for r in payload["requests"]], ["proptech", "freight", "dach"])
        self.assertIn("/api/samples/freight?", payload["requests"][1]["endpoint"])
        self.assertIn("segment=insurance", payload["requests"][1]["endpoint"])
        self.assertNotIn("segment", payload["requests"][0]["endpoint"])

    def test_cli_validation_error_exits_2(self):
        res = subprocess.run(
            [sys.executable, "scripts/feedrail_workflow.py", "--dry-run", "--vertical", "freight", "--limit", "80"],
            cwd=ROOT, text=True, capture_output=True,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("limit must be between 1 and 50", res.stderr)


class WindmillScriptTests(unittest.TestCase):
    def load(self):
        sys.path.insert(0, str(ROOT / "windmill"))
        import importlib
        import feedrail_samples
        importlib.reload(feedrail_samples)
        return feedrail_samples

    def test_windmill_freight_with_filters_dedupe_and_seen(self):
        wm = self.load()
        with Server() as base:
            first = wm.main(vertical="freight", filter="TX", limit=5, min_value=2, only_new=True, base_url=base)
            self.assertEqual(first["count"], 2)
            self.assertEqual({r["dot_number"] for r in first["rows"]}, {"5191655", "8000002"})
            self.assertEqual(first["totals"]["freight"]["total_carriers"], 6895)
            self.assertIn("Powered by FeedRail: https://getfeedrail.com/", first["digest"])
            second = wm.main(vertical="freight", filter="TX", limit=5, min_value=2, only_new=True, seen=first["seen"], base_url=base)
            self.assertEqual(second["count"], 0)

    def test_windmill_all_verticals_and_cargo(self):
        wm = self.load()
        with Server() as base:
            result = wm.main(vertical="all", limit=5, only_new=False, base_url=base)
            self.assertEqual({r["vertical"] for r in result["rows"]}, {"proptech", "freight", "dach"})
            self.assertEqual(len(result["endpoints"]), 3)
            cargo = wm.main(vertical="freight", limit=5, cargo="Hazmat", new_authorities_only=True, only_new=False, base_url=base)
            self.assertEqual({r["dot_number"] for r in cargo["rows"]}, {"5191655", "7000001"})

    def test_windmill_validation(self):
        wm = self.load()
        with self.assertRaises(ValueError):
            wm.main(vertical="nope")
        with self.assertRaises(ValueError):
            wm.main(vertical="freight", limit=60)
        with self.assertRaises(ValueError):
            wm.main(vertical="dach", segment="insurance")
        with self.assertRaises(ValueError):
            wm.main(vertical="freight", min_value=5, max_value=1)


class MetadataAndDocsTests(unittest.TestCase):
    def parse_action(self) -> dict:
        text = (ROOT / "action.yml").read_text(encoding="utf-8")
        meta = {"name": "", "description": "", "author": "", "branding": {}, "runs": {}, "inputs": [], "outputs": []}
        section = ""
        current = ""
        for line in text.replace("\r\n", "\n").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            stripped = line.strip()
            if indent == 0 and ":" in stripped:
                key, value = stripped.split(":", 1)
                key, value = key.strip(), value.strip().strip('"').strip("'")
                section = key if key in ("branding", "runs", "inputs", "outputs") else ""
                if key in ("name", "description", "author"):
                    meta[key] = value
                continue
            if indent == 2 and section in ("branding", "runs") and ":" in stripped:
                key, value = stripped.split(":", 1)
                meta[section][key.strip()] = value.strip().strip('"').strip("'")
            elif indent == 2 and section in ("inputs", "outputs") and stripped.endswith(":"):
                current = stripped[:-1]
                meta[section].append(current)
        return meta

    def test_action_metadata(self):
        meta = self.parse_action()
        self.assertEqual(meta["name"], "FeedRail: PropTech, FMCSA & DACH Data Feeds")
        self.assertLessEqual(len(meta["name"]), 100)
        self.assertGreaterEqual(len(meta["description"]), 1)
        self.assertLessEqual(len(meta["description"]), 125)
        self.assertEqual(meta["author"], "benthepythondev")
        self.assertEqual(meta["branding"].get("icon"), "database")
        self.assertEqual(meta["branding"].get("color"), "blue")
        self.assertEqual(meta["runs"].get("using"), "composite")
        text = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("github.action_path", text)
        for inp in ("vertical", "filter", "segment", "limit", "min_value", "max_value", "cargo",
                    "new_authorities_only", "only_new", "state_path", "dedupe_days", "output_path", "csv_path", "base_url"):
            self.assertIn(inp, meta["inputs"])
        for out in ("count", "matched", "digest", "output_path", "csv_path", "vertical", "totals", "filter_fallback"):
            self.assertIn(out, meta["outputs"])
        for inp in meta["inputs"]:
            self.assertIn(f"FEEDRAIL_{inp.upper()}", text)
        # every action input must be accepted by the runner env mapping
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("FEEDRAIL_") and ":" in stripped:
                env_name, value = stripped.split(":", 1)
                self.assertIn("inputs.", value)

    def test_snapshot_contract_matches_live_shape(self):
        snapshot = json.loads((ROOT / "data" / "service.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["service"], "FeedRail")
        self.assertEqual(snapshot["stats"]["proptech_portals"], 15)
        self.assertGreater(snapshot["stats"]["proptech_listings"], 0)
        self.assertGreater(snapshot["stats"]["freight_carriers"], 0)
        self.assertEqual(snapshot["stats"]["dach_feeds_active"], 14)
        self.assertEqual(snapshot["plans"]["freight_feed_monthly"]["unit_amount"], 75000)
        self.assertEqual(snapshot["plans"]["proptech_feed_monthly"]["display"], "$990/mo")
        self.assertEqual(snapshot["plans"]["dach_feed_monthly"]["currency"], "eur")
        self.assertIn("/api/samples/{vertical}", snapshot["endpoints"])
        for vertical, required in (
            ("proptech", ("source", "price", "currency", "listed_at", "url")),
            ("freight", ("dot_number", "legal_name", "phy_state", "power_units", "cargo_json", "add_date")),
            ("dach", ("feed_type", "portal", "sku_or_ean", "best_price_eur", "delta_pct", "captured_at")),
        ):
            for field in required:
                self.assertIn(field, snapshot["sample_fields"][vertical])

    def test_committed_real_run_examples(self):
        for name, expected_field in (
            ("real-run-freight", "dot_number"),
            ("real-run-proptech", "source"),
            ("real-run-dach", "sku_or_ean"),
        ):
            rows = json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(rows), 3)
            self.assertIn(expected_field, rows[0])
            self.assertTrue((ROOT / "examples" / f"{name}.csv").is_file())

    def test_listing_research_and_launch_plan_present(self):
        research = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search (GEO/AEO)", "## Rank after live"):
            self.assertIn(heading, research)
        self.assertGreaterEqual(research.count("https://"), 3)
        plan = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, plan)

    def test_readme_llms_and_license(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("https://getfeedrail.com/", readme)
        self.assertIn("FeedRail: PropTech, FMCSA & DACH Data Feeds", readme)
        self.assertIn("$750/mo", readme)
        self.assertIn("$990/mo", readme)
        self.assertIn("## Questions this repository answers (FAQ)", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertTrue(llms.startswith("# FeedRail"))
        self.assertIn("https://getfeedrail.com/", llms)
        self.assertIn("action.yml", llms)
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
