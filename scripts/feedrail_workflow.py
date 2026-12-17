#!/usr/bin/env python3
"""Fetch live FeedRail B2B data samples and save JSON, CSV and a digest.

Standard library only. Used by the composite GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE_URL = "https://getfeedrail.com"
VERTICALS = ("proptech", "freight", "dach")
VERTICAL_TOKENS = ("proptech", "freight", "dach", "all")
SEGMENTS = ("", "insurance", "factoring")
MAX_LIMIT = 50
SERVICE_NAME = "FeedRail"
USER_AGENT = "feedrail-workflow/1.0 (+https://getfeedrail.com/)"
RETRY_BASE_DELAY = 1.0
RETRY_CODES = (429, 500, 502, 503, 504)
DIGEST_MAX_ROWS = 25
CSV_FIELDS = (
    "vertical",
    "dedupe_key",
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
    "cargo",
    "add_date",
    "is_new_authority",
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
    "captured_at",
    "url",
)


class FeedRailError(RuntimeError):
    """A request or response error from the FeedRail sample API."""


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def to_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None or clean(value) == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None or clean(value) == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def to_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("", "0", "false", "no", "off", "null", "none"):
            return False
        if text in ("1", "true", "yes", "on"):
            return True
        return bool(text)
    return bool(value)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso_datetime(raw: object) -> datetime | None:
    text = clean(raw)
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def validate_base_url(raw: object) -> str:
    text = clean(raw)
    if not text:
        return BASE_URL
    parsed = urllib.parse.urlsplit(text)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("base_url must be an http or https URL such as https://getfeedrail.com")
    return text.rstrip("/")


def build_query(
    *,
    vertical: str = "freight",
    filter: str = "",
    segment: str = "",
    limit: object = 25,
    min_value: object = 0,
    max_value: object = 0,
    cargo: str = "",
    new_authorities_only: bool = False,
    only_new: bool = True,
    state_path: str = "feedrail-seen.json",
    dedupe_days: object = 30,
    output_path: str = "feedrail-rows.json",
    csv_path: str = "feedrail-rows.csv",
    base_url: str = BASE_URL,
) -> dict:
    vertical_clean = (clean(vertical) or "freight").lower()
    if vertical_clean not in VERTICAL_TOKENS:
        raise ValueError("vertical must be one of: " + ", ".join(VERTICAL_TOKENS))
    filter_clean = clean(filter)
    if len(filter_clean) > 80:
        raise ValueError("filter must be 80 characters or fewer")
    segment_clean = clean(segment).lower()
    if segment_clean not in SEGMENTS:
        raise ValueError("segment must be empty, insurance or factoring")
    if segment_clean and vertical_clean not in ("freight", "all"):
        raise ValueError("segment applies to freight runs only; use vertical freight or all")
    if isinstance(limit, bool):
        raise ValueError("limit must be an integer")
    try:
        limit_int = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit must be an integer") from exc
    if not 1 <= limit_int <= MAX_LIMIT:
        raise ValueError(
            f"limit must be between 1 and {MAX_LIMIT} (the public FeedRail sample endpoint returns at most {MAX_LIMIT} rows per vertical)"
        )
    if isinstance(min_value, bool):
        raise ValueError("min_value must be a number of 0 or more")
    try:
        min_float = float(min_value if clean(min_value) != "" else 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("min_value must be a number of 0 or more") from exc
    if min_float < 0:
        raise ValueError("min_value must be 0 or more")
    if isinstance(max_value, bool):
        raise ValueError("max_value must be a number of 0 or more")
    try:
        max_float = float(max_value if clean(max_value) != "" else 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_value must be a number of 0 or more") from exc
    if max_float < 0:
        raise ValueError("max_value must be 0 or more")
    if max_float > 0 and max_float < min_float:
        raise ValueError("max_value must be 0 (disabled) or greater than or equal to min_value")
    cargo_clean = clean(cargo)
    if len(cargo_clean) > 80:
        raise ValueError("cargo must be 80 characters or fewer")
    if cargo_clean and vertical_clean not in ("freight", "all"):
        raise ValueError("cargo applies to freight runs only; use vertical freight or all")
    authorities = bool(new_authorities_only)
    if authorities and vertical_clean not in ("freight", "all"):
        raise ValueError("new_authorities_only applies to freight runs only; use vertical freight or all")
    if isinstance(dedupe_days, bool):
        raise ValueError("dedupe_days must be an integer between 1 and 3650")
    try:
        dedupe_int = int(dedupe_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("dedupe_days must be an integer between 1 and 3650") from exc
    if not 1 <= dedupe_int <= 3650:
        raise ValueError("dedupe_days must be between 1 and 3650")
    return {
        "vertical": vertical_clean,
        "filter": filter_clean,
        "segment": segment_clean,
        "limit": limit_int,
        "min_value": min_float,
        "max_value": max_float,
        "cargo": cargo_clean,
        "new_authorities_only": authorities,
        "only_new": bool(only_new),
        "state_path": clean(state_path) or "feedrail-seen.json",
        "dedupe_days": dedupe_int,
        "output_path": clean(output_path) or "feedrail-rows.json",
        "csv_path": clean(csv_path) or "feedrail-rows.csv",
        "base_url": validate_base_url(base_url),
    }


def api_params(query: dict, vertical: str) -> dict:
    params: dict[str, str] = {}
    if query["filter"]:
        params["filter"] = query["filter"]
    if vertical == "freight" and query["segment"]:
        params["segment"] = query["segment"]
    params["limit"] = str(query["limit"])
    params["format"] = "json"
    return params


def sample_url(base_url: str, vertical: str, query: dict) -> str:
    base = clean(base_url).rstrip("/") or BASE_URL
    return f"{base}/api/samples/{vertical}?{urllib.parse.urlencode(api_params(query, vertical))}"


def _http_error_message(code: int, body: str) -> str:
    detail = ""
    try:
        parsed = json.loads(body)
        if isinstance(parsed, dict):
            raw = parsed.get("detail")
            if isinstance(raw, list):
                detail = "; ".join(
                    str(item.get("msg") or item.get("loc") or item) if isinstance(item, dict) else str(item)
                    for item in raw
                )
            elif raw is not None:
                detail = str(raw)
            elif parsed.get("message"):
                detail = str(parsed.get("message"))
    except (ValueError, TypeError):
        pass
    detail = clean(detail)[:300]
    if code == 404 and detail == "unknown vertical":
        return "FeedRail sample API returned HTTP 404: unknown vertical (use proptech, freight or dach)"
    if code == 429:
        return "FeedRail rate limit reached (HTTP 429). Try again later or use a smaller limit"
    if code == 422 and detail:
        return f"FeedRail rejected a request parameter (HTTP 422): {detail}"
    return f"FeedRail API error (HTTP {code})" + (f": {detail}" if detail else "")


def request_json(url: str, *, timeout: int = 30, retries: int = 3) -> dict:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if os.environ.get("IE_PROBE") == "1":
        request_headers["X-IE-Probe"] = "1"
    last_error = ""
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(url, headers=request_headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise FeedRailError("FeedRail returned an unexpected response shape")
            return parsed
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            if exc.code in RETRY_CODES and attempt < retries:
                time.sleep(RETRY_BASE_DELAY * attempt)
                last_error = f"HTTP {exc.code}"
                continue
            raise FeedRailError(_http_error_message(exc.code, body)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = str(getattr(exc, "reason", exc))
            if attempt < retries:
                time.sleep(RETRY_BASE_DELAY * attempt)
                continue
            raise FeedRailError(f"FeedRail request failed after {retries} attempts: {last_error[:200]}") from None
        except json.JSONDecodeError:
            raise FeedRailError("FeedRail returned a response that is not valid JSON") from None
    raise FeedRailError(f"FeedRail request failed: {last_error[:200]}")


def parse_cargo(value: object) -> list[str]:
    if isinstance(value, list):
        return [clean(item) for item in value if clean(item)]
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except ValueError:
            return [value.strip()]
        if isinstance(parsed, list):
            return [clean(item) for item in parsed if clean(item)]
        return [clean(parsed)] if clean(parsed) else []
    return []


def normalize_row(vertical: str, row: dict) -> dict:
    if vertical == "proptech":
        url = clean(row.get("url"))
        source = clean(row.get("source"))
        address = clean(row.get("address"))
        listed_at = clean(row.get("listed_at"))
        return {
            "vertical": "proptech",
            "dedupe_key": url or f"{source}|{address}|{listed_at}",
            "source": source,
            "kind": clean(row.get("kind")),
            "address": address,
            "city": clean(row.get("city")),
            "region": clean(row.get("region")),
            "postal_code": clean(row.get("postal_code")),
            "country": clean(row.get("country")).upper(),
            "price": to_float(row.get("price")),
            "currency": clean(row.get("currency")).upper(),
            "price_period": clean(row.get("price_period")),
            "beds": to_float(row.get("beds")),
            "baths": to_float(row.get("baths")),
            "area": to_float(row.get("area")),
            "area_unit": clean(row.get("area_unit")),
            "property_type": clean(row.get("property_type")),
            "listed_at": listed_at,
            "url": url,
        }
    if vertical == "freight":
        dot_number = clean(row.get("dot_number"))
        legal_name = clean(row.get("legal_name"))
        state = clean(row.get("phy_state")).upper()
        add_date = clean(row.get("add_date"))
        return {
            "vertical": "freight",
            "dedupe_key": dot_number or f"{legal_name}|{state}|{add_date}",
            "dot_number": dot_number,
            "legal_name": legal_name,
            "dba_name": clean(row.get("dba_name")),
            "phy_city": clean(row.get("phy_city")),
            "phy_state": state,
            "phy_zip": clean(row.get("phy_zip")),
            "phone": clean(row.get("phone")),
            "email_address": clean(row.get("email_address")),
            "company_officer": clean(row.get("company_officer")),
            "power_units": to_int(row.get("power_units")),
            "total_drivers": to_int(row.get("total_drivers")),
            "fleet_tier": clean(row.get("fleet_tier")),
            "operation_class": clean(row.get("operation_class")),
            "cargo": parse_cargo(row.get("cargo_json") if "cargo_json" in row else row.get("cargo")),
            "add_date": add_date,
            "is_new_authority": to_bool(row.get("is_new_authority")),
        }
    if vertical == "dach":
        portal = clean(row.get("portal"))
        sku = clean(row.get("sku_or_ean"))
        url = clean(row.get("url"))
        return {
            "vertical": "dach",
            "dedupe_key": f"{portal}|{sku}" if (portal or sku) else url,
            "feed_type": clean(row.get("feed_type")),
            "portal": portal,
            "sku_or_ean": sku,
            "category": clean(row.get("category")),
            "title": clean(row.get("title")),
            "best_price_eur": to_float(row.get("best_price_eur")),
            "prev_price_eur": to_float(row.get("prev_price_eur")),
            "delta_pct": to_float(row.get("delta_pct")),
            "merchants_count": to_int(row.get("merchants_count")),
            "in_stock": to_bool(row.get("in_stock")),
            "url": url,
            "captured_at": clean(row.get("captured_at")),
        }
    raise ValueError(f"unknown vertical: {vertical!r}")


def fetch_vertical(service_url: str, query: dict, vertical: str) -> tuple[list[dict], dict, dict]:
    base = clean(service_url).rstrip("/") or BASE_URL
    url = sample_url(base, vertical, query)
    payload = request_json(url)
    raw_rows = payload.get("rows")
    if not isinstance(raw_rows, list):
        raise FeedRailError("FeedRail response did not include a rows list")
    rows = [normalize_row(vertical, row) for row in raw_rows if isinstance(row, dict)]
    if vertical == "proptech":
        totals = {
            "total_listings": to_int(payload.get("total_listings")) or 0,
            "portals": len(payload.get("sources") or []),
        }
    elif vertical == "freight":
        totals = {
            "total_carriers": to_int(payload.get("total_carriers")) or 0,
            "new_authorities": to_int(payload.get("new_authorities")) or 0,
        }
    else:
        totals = {
            "feeds_active": to_int(payload.get("feeds_active")) or 0,
            "coverage": clean(payload.get("coverage")),
            "updated_at": clean(payload.get("updated_at")),
        }
    return rows, totals, {"url": url, "raw_count": len(raw_rows)}


def filter_matches(vertical: str, row: dict, filter_text: str) -> bool:
    needle = clean(filter_text).lower()
    if not needle:
        return True
    if vertical == "proptech":
        hay = " ".join(str(row.get(key) or "") for key in ("source", "country", "city")).lower()
        return needle in hay
    if vertical == "freight":
        state = clean(row.get("phy_state")).upper()
        return state == clean(filter_text).upper()[:2]
    hay = " ".join(str(row.get(key) or "") for key in ("feed_type", "portal")).lower()
    return needle in hay


def apply_filter_fallback(rows: list[dict], query: dict, vertical: str) -> tuple[list[dict], list[str], bool]:
    text = query["filter"]
    if not text or not rows:
        return rows, [], False
    matching = [row for row in rows if filter_matches(vertical, row, text)]
    if len(matching) == len(rows):
        return rows, [], False
    note = (
        f"{vertical} filter {text!r} matched {len(matching)} of {len(rows)} sample rows; "
        "the sample endpoint fell back to unfiltered rows, so the runner kept only matching rows."
    )
    return matching, [note], True


def fetch_samples(service_url: str, query: dict) -> tuple[list[dict], dict]:
    verticals = VERTICALS if query["vertical"] == "all" else (query["vertical"],)
    rows: list[dict] = []
    totals: dict[str, dict] = {}
    endpoints: list[str] = []
    notes: list[str] = []
    raw_count = 0
    fallback = False
    for vertical in verticals:
        vertical_rows, vertical_totals, meta = fetch_vertical(service_url, query, vertical)
        kept, filter_notes, flagged = apply_filter_fallback(vertical_rows, query, vertical)
        rows.extend(kept)
        totals[vertical] = vertical_totals
        endpoints.append(meta["url"])
        raw_count += meta["raw_count"]
        notes.extend(filter_notes)
        fallback = fallback or flagged
    return rows, {
        "totals": totals,
        "raw_count": raw_count,
        "endpoints": endpoints,
        "filter_fallback": fallback,
        "filter_notes": notes,
    }


def metric_value(row: dict) -> float | int | None:
    vertical = row.get("vertical")
    if vertical == "proptech":
        return row.get("price")
    if vertical == "freight":
        return row.get("power_units")
    if vertical == "dach":
        return row.get("best_price_eur")
    return None


def apply_filters(rows: list[dict], query: dict) -> list[dict]:
    min_value = query["min_value"]
    max_value = query["max_value"]
    cargo = query["cargo"].lower()
    filtered: list[dict] = []
    for row in rows:
        if min_value > 0 or max_value > 0:
            value = metric_value(row)
            if value is None:
                continue
            if min_value > 0 and value < min_value:
                continue
            if max_value > 0 and value > max_value:
                continue
        if row.get("vertical") == "freight":
            if cargo:
                cargo_text = " ".join(row.get("cargo") or []).lower()
                if cargo not in cargo_text:
                    continue
            if query["new_authorities_only"] and row.get("is_new_authority") is not True:
                continue
        filtered.append(row)
    return filtered


def state_key(row: dict) -> str:
    return f"{row.get('vertical', '')}:{row.get('dedupe_key', '')}"


def load_seen(path: str | pathlib.Path) -> dict:
    file_path = pathlib.Path(path)
    if not file_path.exists():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"state file is not valid JSON: {file_path}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("seen"), dict):
        raise ValueError(f"state file must hold a seen object: {file_path}")
    return dict(data["seen"])


def save_seen(path: str | pathlib.Path, seen: dict) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"seen": seen}, indent=2, sort_keys=True) + "\n"
    tmp_path = file_path.with_name(file_path.name + ".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, file_path)


def dedupe_new(rows: list[dict], seen: dict, *, now: datetime, dedupe_days: int) -> tuple[list[dict], dict]:
    cutoff = now - timedelta(days=dedupe_days)
    kept: dict[str, str] = {}
    for key, raw_ts in seen.items():
        parsed = parse_iso_datetime(raw_ts)
        if parsed is not None and parsed >= cutoff:
            kept[str(key)] = parsed.isoformat().replace("+00:00", "Z")
    fresh: list[dict] = []
    stamp = now.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for row in rows:
        key = state_key(row)
        if key in kept:
            continue
        kept[key] = stamp
        fresh.append(row)
    return fresh, kept


def fmt_number(value: float | int | None) -> str:
    if value is None:
        return "not stated"
    number = float(value)
    if number.is_integer():
        return f"{int(number):,}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def format_totals(totals: dict) -> str:
    parts: list[str] = []
    if "proptech" in totals:
        item = totals["proptech"]
        parts.append(f"proptech: {int(item.get('total_listings') or 0):,} listings across {int(item.get('portals') or 0)} portals")
    if "freight" in totals:
        item = totals["freight"]
        parts.append(
            f"freight: {int(item.get('total_carriers') or 0):,} carriers ({int(item.get('new_authorities') or 0):,} new authorities)"
        )
    if "dach" in totals:
        item = totals["dach"]
        tail = ""
        if item.get("coverage") or item.get("updated_at"):
            tail = " (" + ", ".join(part for part in (item.get("coverage"), f"updated {item['updated_at']}" if item.get("updated_at") else "") if part) + ")"
        parts.append(f"dach: {int(item.get('feeds_active') or 0)} active feeds{tail}")
    return "; ".join(parts)


def build_digest(
    rows: list[dict],
    query: dict,
    *,
    totals: dict,
    filter_notes: list[str],
    matched_before_dedupe: int,
) -> str:
    count = len(rows)
    noun = "row" if count == 1 else "rows"
    prefix = "new " if query["only_new"] else ""
    lines = [f"FeedRail: {count} {prefix}{query['vertical']} {noun}"]
    bits = [f"vertical={query['vertical']}"]
    if query["filter"]:
        bits.append(f"filter={query['filter']}")
    if query["segment"]:
        bits.append(f"segment={query['segment']}")
    bits.append(f"limit={query['limit']}")
    if query["min_value"] > 0:
        bits.append(f"min_value={fmt_number(query['min_value'])}")
    if query["max_value"] > 0:
        bits.append(f"max_value={fmt_number(query['max_value'])}")
    if query["cargo"]:
        bits.append(f"cargo={query['cargo']}")
    if query["new_authorities_only"]:
        bits.append("new_authorities_only=true")
    bits.append(f"only_new={'true' if query['only_new'] else 'false'}")
    lines.append("Query: " + ", ".join(bits))
    totals_line = format_totals(totals)
    if totals_line:
        lines.append("Live totals: " + totals_line)
    for note in filter_notes:
        lines.append("Filter note: " + note)
    if query["only_new"]:
        lines.append(f"Rows matched before dedupe: {matched_before_dedupe}")
    if not rows:
        lines.append("No new rows matched this run." if query["only_new"] else "No rows matched this run.")
    for index, row in enumerate(rows[:DIGEST_MAX_ROWS], start=1):
        vertical = row.get("vertical")
        if vertical == "proptech":
            price = row.get("price")
            price_text = f"{row.get('currency') or 'price'} {fmt_number(price)}" if price is not None else "price not stated"
            place = ", ".join(part for part in (row.get("address"), row.get("city"), row.get("country")) if part) or "address not stated"
            details = []
            if row.get("beds") is not None:
                details.append(f"{fmt_number(row.get('beds'))} bed")
            if row.get("baths") is not None:
                details.append(f"{fmt_number(row.get('baths'))} bath")
            if row.get("area") is not None:
                details.append(f"{fmt_number(row.get('area'))} {row.get('area_unit') or 'area'}")
            detail_text = " / ".join(details) or "size not stated"
            lines.append(
                f"{index}. [proptech] {place} | {price_text} {row.get('kind') or 'listing'} | {detail_text} | "
                f"{row.get('source') or 'portal not stated'} | listed {row.get('listed_at') or 'unknown'} | "
                f"{row.get('url') or 'URL not provided'}"
            )
        elif vertical == "freight":
            place = ", ".join(part for part in (row.get("phy_city"), row.get("phy_state")) if part) or "location not stated"
            cargo_text = ", ".join(row.get("cargo") or []) or "cargo not stated"
            lines.append(
                f"{index}. [freight] {row.get('legal_name') or 'unnamed carrier'} | DOT {row.get('dot_number') or 'not provided'} | "
                f"{place} | {fmt_number(row.get('power_units'))} power units | {cargo_text} | "
                f"authority {row.get('add_date') or 'unknown'} | {row.get('phone') or 'phone not listed'}"
            )
        else:
            price = row.get("best_price_eur")
            price_text = f"EUR {fmt_number(price)}" if price is not None else "price not stated"
            delta = row.get("delta_pct")
            delta_text = f"{fmt_number(delta)}% vs prev" if delta is not None else "no prior price"
            lines.append(
                f"{index}. [dach] {row.get('title') or 'untitled'} | {row.get('portal') or 'portal not stated'} | "
                f"{price_text} ({delta_text}) | {fmt_number(row.get('merchants_count'))} merchants | "
                f"captured {row.get('captured_at') or 'unknown'} | {row.get('url') or 'URL not provided'}"
            )
    if count > DIGEST_MAX_ROWS:
        lines.append(f"... and {count - DIGEST_MAX_ROWS} more rows in the JSON and CSV output.")
    lines.append("Powered by FeedRail: https://getfeedrail.com/")
    return "\n".join(lines)


def write_text(path: str | pathlib.Path, content: str) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")


def write_json_output(path: str | pathlib.Path, rows: list[dict]) -> None:
    write_text(path, json.dumps(rows, indent=2, ensure_ascii=False) + "\n")


def csv_value(field: str, value: object) -> str:
    if field == "cargo":
        return "; ".join(value or []) if isinstance(value, list) else clean(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value)


def write_csv_output(path: str | pathlib.Path, rows: list[dict]) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS))
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(field, row.get(field)) for field in CSV_FIELDS})


def write_github_output(path: str | pathlib.Path, outputs: dict) -> None:
    if not clean(path):
        return
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = []
    for key, value in outputs.items():
        text = str(value)
        if "\n" in text:
            delimiter = f"feedrail_{key}_eof"
            while delimiter in text:
                delimiter += "_x"
            chunks.append(f"{key}<<{delimiter}\n{text}\n{delimiter}\n")
        else:
            chunks.append(f"{key}={text}\n")
    with file_path.open("a", encoding="utf-8") as handle:
        handle.write("".join(chunks))


def run_workflow(
    *,
    service_url: str = BASE_URL,
    vertical: str = "freight",
    filter: str = "",
    segment: str = "",
    limit: object = 25,
    min_value: object = 0,
    max_value: object = 0,
    cargo: str = "",
    new_authorities_only: bool = False,
    only_new: bool = True,
    state_path: str = "feedrail-seen.json",
    dedupe_days: object = 30,
    output_path: str = "feedrail-rows.json",
    csv_path: str = "feedrail-rows.csv",
    github_output: str = "",
    now: datetime | None = None,
) -> dict:
    query = build_query(
        vertical=vertical,
        filter=filter,
        segment=segment,
        limit=limit,
        min_value=min_value,
        max_value=max_value,
        cargo=cargo,
        new_authorities_only=new_authorities_only,
        only_new=only_new,
        state_path=state_path,
        dedupe_days=dedupe_days,
        output_path=output_path,
        csv_path=csv_path,
        base_url=service_url,
    )
    rows, meta = fetch_samples(query["base_url"], query)
    filtered = apply_filters(rows, query)
    if query["only_new"]:
        seen = load_seen(query["state_path"])
        fresh_rows, updated_seen = dedupe_new(
            filtered,
            seen,
            now=now or utc_now(),
            dedupe_days=query["dedupe_days"],
        )
        save_seen(query["state_path"], updated_seen)
    else:
        fresh_rows = filtered
    digest = build_digest(
        fresh_rows,
        query,
        totals=meta["totals"],
        filter_notes=meta["filter_notes"],
        matched_before_dedupe=len(filtered),
    )
    write_json_output(query["output_path"], fresh_rows)
    write_csv_output(query["csv_path"], fresh_rows)
    totals_text = format_totals(meta["totals"])
    summary = {
        "vertical": query["vertical"],
        "count": len(fresh_rows),
        "matched_before_dedupe": len(filtered),
        "raw_count": meta["raw_count"],
        "totals": meta["totals"],
        "totals_text": totals_text,
        "filter_fallback": meta["filter_fallback"],
        "filter_notes": meta["filter_notes"],
        "query": query,
        "endpoints": meta["endpoints"],
        "digest": digest,
        "output_path": query["output_path"],
        "csv_path": query["csv_path"],
        "state_path": query["state_path"] if query["only_new"] else "",
    }
    if clean(github_output):
        write_github_output(
            github_output,
            {
                "count": len(fresh_rows),
                "matched": len(filtered),
                "digest": digest,
                "output_path": query["output_path"],
                "csv_path": query["csv_path"],
                "vertical": query["vertical"],
                "totals": totals_text,
                "filter_fallback": "true" if meta["filter_fallback"] else "false",
            },
        )
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch live FeedRail PropTech, FMCSA freight and DACH sample rows and save JSON, CSV and a digest."
    )
    parser.add_argument("--service-url", default=os.environ.get("FEEDRAIL_BASE_URL") or os.environ.get("FEEDRAIL_URL") or BASE_URL)
    parser.add_argument("--vertical", default=os.environ.get("FEEDRAIL_VERTICAL", "freight"))
    parser.add_argument("--filter", default=os.environ.get("FEEDRAIL_FILTER", ""))
    parser.add_argument("--segment", default=os.environ.get("FEEDRAIL_SEGMENT", ""))
    parser.add_argument("--limit", default=os.environ.get("FEEDRAIL_LIMIT", "25"))
    parser.add_argument("--min-value", default=os.environ.get("FEEDRAIL_MIN_VALUE", "0"))
    parser.add_argument("--max-value", default=os.environ.get("FEEDRAIL_MAX_VALUE", "0"))
    parser.add_argument("--cargo", default=os.environ.get("FEEDRAIL_CARGO", ""))
    parser.add_argument(
        "--new-authorities-only",
        action=argparse.BooleanOptionalAction,
        default=env_bool("FEEDRAIL_NEW_AUTHORITIES_ONLY", False),
    )
    parser.add_argument(
        "--only-new",
        action=argparse.BooleanOptionalAction,
        default=env_bool("FEEDRAIL_ONLY_NEW", True),
    )
    parser.add_argument("--state-path", default=os.environ.get("FEEDRAIL_STATE_PATH", "feedrail-seen.json"))
    parser.add_argument("--dedupe-days", default=os.environ.get("FEEDRAIL_DEDUPE_DAYS", "30"))
    parser.add_argument("--output", default=os.environ.get("FEEDRAIL_OUTPUT_PATH", "feedrail-rows.json"))
    parser.add_argument("--csv-output", default=os.environ.get("FEEDRAIL_CSV_PATH", "feedrail-rows.csv"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        query = build_query(
            vertical=args.vertical,
            filter=args.filter,
            segment=args.segment,
            limit=args.limit,
            min_value=args.min_value,
            max_value=args.max_value,
            cargo=args.cargo,
            new_authorities_only=args.new_authorities_only,
            only_new=args.only_new,
            state_path=args.state_path,
            dedupe_days=args.dedupe_days,
            output_path=args.output,
            csv_path=args.csv_output,
            base_url=args.service_url,
        )
        if args.dry_run:
            verticals = VERTICALS if query["vertical"] == "all" else (query["vertical"],)
            requests = [
                {
                    "vertical": vertical,
                    "endpoint": sample_url(query["base_url"], vertical, query),
                    "api_params": api_params(query, vertical),
                }
                for vertical in verticals
            ]
            print(
                json.dumps(
                    {
                        "dry_run": True,
                        "vertical": query["vertical"],
                        "requests": requests,
                        "query": query,
                        "note": "No HTTP request made. Remove --dry-run to run live.",
                    },
                    indent=2,
                )
            )
            return 0
        summary = run_workflow(
            service_url=query["base_url"],
            vertical=query["vertical"],
            filter=query["filter"],
            segment=query["segment"],
            limit=query["limit"],
            min_value=query["min_value"],
            max_value=query["max_value"],
            cargo=query["cargo"],
            new_authorities_only=query["new_authorities_only"],
            only_new=query["only_new"],
            state_path=query["state_path"],
            dedupe_days=query["dedupe_days"],
            output_path=query["output_path"],
            csv_path=query["csv_path"],
            github_output=args.github_output,
        )
        summary["dry_run"] = False
        print(json.dumps(summary, indent=2))
        step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if step_summary:
            write_text(step_summary, f"## FeedRail\n\n```text\n{summary['digest']}\n```\n")
        return 0
    except (FeedRailError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
