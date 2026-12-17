#!/usr/bin/env python3
"""Fetch the live FeedRail contract and write or check data/service.json."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = ROOT / "data" / "service.json"
BASE_URL = "https://getfeedrail.com"
USER_AGENT = "feedrail-workflow/1.0 (+https://getfeedrail.com/)"
REQUIRED_PLANS = {
    "proptech_feed_monthly": 99000,
    "proptech_feed_annual": 990000,
    "proptech_pipeline_monthly": 295000,
    "proptech_pipeline_annual": 2950000,
    "proptech_cluster_monthly": 550000,
    "proptech_cluster_annual": 5500000,
    "freight_feed_monthly": 75000,
    "freight_feed_annual": 750000,
    "freight_pipeline_monthly": 295000,
    "freight_pipeline_annual": 2950000,
    "freight_enterprise_monthly": 495000,
    "freight_enterprise_annual": 4950000,
    "dach_feed_monthly": 99000,
    "dach_feed_annual": 990000,
    "dach_pipeline_monthly": 295000,
    "dach_pipeline_annual": 2950000,
    "dach_enterprise_monthly": 550000,
    "dach_enterprise_annual": 5500000,
}
REQUIRED_ENDPOINTS = (
    "/api/metrics",
    "/api/plans",
    "/api/samples/{vertical}",
    "/api/sample-request",
    "/api/async-spec",
    "/api/checkout",
    "/proptech",
    "/freight",
    "/dach",
    "/compare",
    "/terms",
    "/privacy",
)
REQUIRED_SAMPLE_FIELDS = {
    "proptech": (
        "source",
        "kind",
        "address",
        "city",
        "region",
        "postal_code",
        "country",
        "price",
        "currency",
        "price_period",
        "beds",
        "baths",
        "area",
        "area_unit",
        "property_type",
        "listed_at",
        "url",
    ),
    "freight": (
        "dot_number",
        "legal_name",
        "dba_name",
        "phy_city",
        "phy_state",
        "phy_zip",
        "phone",
        "email_address",
        "company_officer",
        "power_units",
        "total_drivers",
        "fleet_tier",
        "operation_class",
        "cargo_json",
        "add_date",
        "is_new_authority",
    ),
    "dach": (
        "feed_type",
        "portal",
        "sku_or_ean",
        "category",
        "title",
        "best_price_eur",
        "prev_price_eur",
        "delta_pct",
        "merchants_count",
        "in_stock",
        "url",
        "captured_at",
    ),
}


def _get_json(url: str) -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if os.environ.get("IE_PROBE") == "1":
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    if not isinstance(payload, dict):
        raise RuntimeError("FeedRail returned an unexpected response shape")
    return payload


def live_contract() -> dict:
    metrics = _get_json(f"{BASE_URL}/api/metrics")
    plans_payload = _get_json(f"{BASE_URL}/api/plans")
    openapi = _get_json(f"{BASE_URL}/openapi.json")
    sample_fields: dict[str, list[str]] = {}
    sample_rows: dict[str, int] = {}
    for vertical in ("proptech", "freight", "dach"):
        sample = _get_json(f"{BASE_URL}/api/samples/{vertical}?limit=2")
        rows = sample.get("rows") or []
        sample_fields[vertical] = sorted(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
        sample_rows[vertical] = len(rows)
    plans = {}
    for plan in plans_payload.get("plans") or []:
        if isinstance(plan, dict) and plan.get("id"):
            plans[plan["id"]] = {
                "name": plan.get("name"),
                "vertical": plan.get("vertical"),
                "display": plan.get("display"),
                "unit_amount": plan.get("unit_amount"),
                "currency": plan.get("currency"),
                "interval": plan.get("interval"),
            }
    return {
        "service": "FeedRail",
        "service_url": "https://getfeedrail.com/",
        "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "stats": {
            "proptech_listings": metrics.get("proptech_listings"),
            "proptech_portals": metrics.get("proptech_portals"),
            "freight_carriers": metrics.get("freight_carriers"),
            "freight_new_authorities": metrics.get("freight_new_authorities"),
            "dach_feeds_active": metrics.get("dach_feeds_active"),
            "sla_uptime": metrics.get("sla_uptime"),
            "async_proof_eta_hours": metrics.get("async_proof_eta_hours"),
            "updated_at": metrics.get("updated_at"),
        },
        "plans": plans,
        "endpoints": sorted((openapi.get("paths") or {}).keys()),
        "sample_fields": sample_fields,
        "sample_rows_probed": sample_rows,
        "sample_limit_default": 10,
        "sample_limit_max": 50,
        "sample_filters": {
            "proptech": {"filter": "portal, country or city substring", "segment": "not used by the sample endpoint"},
            "freight": {"filter": "two-letter US state code", "segment": "insurance or factoring"},
            "dach": {"filter": "feed_type or portal substring", "segment": "not used by the sample endpoint"},
        },
        "sample_endpoints": {
            "proptech": f"{BASE_URL}/api/samples/proptech",
            "freight": f"{BASE_URL}/api/samples/freight",
            "dach": f"{BASE_URL}/api/samples/dach",
        },
        "source_terms": f"{BASE_URL}/terms",
        "privacy": f"{BASE_URL}/privacy",
        "openapi": f"{BASE_URL}/openapi.json",
        "llms_txt": f"{BASE_URL}/llms.txt",
        "compare": f"{BASE_URL}/compare",
        "starter_repo": "https://github.com/benthepythondev00/feedrail-starter",
        "pricing_pages": {
            "proptech": f"{BASE_URL}/proptech",
            "freight": f"{BASE_URL}/freight",
            "dach": f"{BASE_URL}/dach",
        },
    }


def check_contract(snapshot: dict, live: dict) -> list[str]:
    problems: list[str] = []
    if live.get("service_url") != snapshot.get("service_url"):
        problems.append("service_url changed")
    live_plans = live.get("plans") or {}
    for plan_id, amount in REQUIRED_PLANS.items():
        plan = live_plans.get(plan_id) or {}
        if plan.get("unit_amount") != amount:
            problems.append(f"plan {plan_id} unit_amount is not {amount}")
        if not plan.get("currency") or not plan.get("interval"):
            problems.append(f"plan {plan_id} missing currency or interval")
    for path in REQUIRED_ENDPOINTS:
        if path not in (live.get("endpoints") or []):
            problems.append(f"endpoint {path} is missing from /openapi.json")
    for vertical, required in REQUIRED_SAMPLE_FIELDS.items():
        fields = set(live.get("sample_fields", {}).get(vertical) or [])
        missing = [field for field in required if field not in fields]
        if missing:
            problems.append(f"{vertical} sample is missing fields: {', '.join(missing)}")
    stats = live.get("stats") or {}
    for key in ("proptech_listings", "freight_carriers", "dach_feeds_active"):
        if int(stats.get(key) or 0) <= 0:
            problems.append(f"/api/metrics has no {key}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check the FeedRail live contract snapshot.")
    parser.add_argument("--check", action="store_true", help="Compare the live contract with data/service.json")
    parser.add_argument("--write", action="store_true", help="Write the live contract to data/service.json")
    args = parser.parse_args(argv)
    try:
        live = live_contract()
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, RuntimeError) as exc:
        print(f"ERROR: live FeedRail probe failed: {exc}", file=sys.stderr)
        return 2
    if args.write or not args.check:
        SNAPSHOT_PATH.write_text(json.dumps(live, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(
            f"Wrote {SNAPSHOT_PATH.relative_to(ROOT)} measured {live['measured_at']}: "
            f"{live['stats']['proptech_listings']} proptech listings, {live['stats']['freight_carriers']} carriers, "
            f"{live['stats']['dach_feeds_active']} DACH feeds, {len(live['plans'])} plans, {len(live['endpoints'])} endpoints"
        )
        return 0
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    problems = check_contract(snapshot, live)
    if problems:
        print("Snapshot check failed: " + "; ".join(problems), file=sys.stderr)
        return 1
    print(
        f"Snapshot check passed: {live['measured_at']} live, "
        f"{live['stats']['proptech_listings']} proptech listings, {live['stats']['freight_carriers']} carriers, "
        f"{live['stats']['dach_feeds_active']} DACH feeds, {len(live['plans'])} plans, {len(live['endpoints'])} endpoints"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
