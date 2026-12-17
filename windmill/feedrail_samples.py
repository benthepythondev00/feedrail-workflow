#!/usr/bin/env python3
"""Windmill script: fetch FeedRail PropTech, FMCSA freight and DACH sample rows.

Paste this file into a Windmill Python script (standard library only, no requirements)
or import it with the Windmill CLI. Call main(...) with the inputs defined below.
"""
from __future__ import annotations

import json
import os
import time as _time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE_URL = "https://getfeedrail.com"
VERTICALS = ("proptech", "freight", "dach")
VERTICAL_TOKENS = ("proptech", "freight", "dach", "all")
SEGMENTS = ("", "insurance", "factoring")
MAX_LIMIT = 50
USER_AGENT = "feedrail-windmill/1.0 (+https://getfeedrail.com/)"
RETRY_BASE_DELAY = 1.0
RETRY_CODES = (429, 500, 502, 503, 504)
DIGEST_MAX_ROWS = 25


class FeedRailError(RuntimeError):
    """A request or response error from the FeedRail sample API."""


def _clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _to_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None or _clean(value) == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None or _clean(value) == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_bool(value: object) -> bool:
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


def _parse_cargo(value: object) -> list[str]:
    if isinstance(value, list):
        return [_clean(item) for item in value if _clean(item)]
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except ValueError:
            return [value.strip()]
        if isinstance(parsed, list):
            return [_clean(item) for item in parsed if _clean(item)]
        return [_clean(parsed)] if _clean(parsed) else []
    return []


def _normalize(vertical: str, row: dict) -> dict:
    if vertical == "proptech":
        url = _clean(row.get("url"))
        source = _clean(row.get("source"))
        address = _clean(row.get("address"))
        listed_at = _clean(row.get("listed_at"))
        return {
            "vertical": "proptech",
            "dedupe_key": url or f"{source}|{address}|{listed_at}",
            "source": source,
            "kind": _clean(row.get("kind")),
            "address": address,
            "city": _clean(row.get("city")),
            "region": _clean(row.get("region")),
            "postal_code": _clean(row.get("postal_code")),
            "country": _clean(row.get("country")).upper(),
            "price": _to_float(row.get("price")),
            "currency": _clean(row.get("currency")).upper(),
            "price_period": _clean(row.get("price_period")),
            "beds": _to_float(row.get("beds")),
            "baths": _to_float(row.get("baths")),
            "area": _to_float(row.get("area")),
            "area_unit": _clean(row.get("area_unit")),
            "property_type": _clean(row.get("property_type")),
            "listed_at": listed_at,
            "url": url,
        }
    if vertical == "freight":
        dot_number = _clean(row.get("dot_number"))
        legal_name = _clean(row.get("legal_name"))
        state = _clean(row.get("phy_state")).upper()
        add_date = _clean(row.get("add_date"))
        return {
            "vertical": "freight",
            "dedupe_key": dot_number or f"{legal_name}|{state}|{add_date}",
            "dot_number": dot_number,
            "legal_name": legal_name,
            "dba_name": _clean(row.get("dba_name")),
            "phy_city": _clean(row.get("phy_city")),
            "phy_state": state,
            "phy_zip": _clean(row.get("phy_zip")),
            "phone": _clean(row.get("phone")),
            "email_address": _clean(row.get("email_address")),
            "company_officer": _clean(row.get("company_officer")),
            "power_units": _to_int(row.get("power_units")),
            "total_drivers": _to_int(row.get("total_drivers")),
            "fleet_tier": _clean(row.get("fleet_tier")),
            "operation_class": _clean(row.get("operation_class")),
            "cargo": _parse_cargo(row.get("cargo_json") if "cargo_json" in row else row.get("cargo")),
            "add_date": add_date,
            "is_new_authority": _to_bool(row.get("is_new_authority")),
        }
    if vertical == "dach":
        portal = _clean(row.get("portal"))
        sku = _clean(row.get("sku_or_ean"))
        url = _clean(row.get("url"))
        return {
            "vertical": "dach",
            "dedupe_key": f"{portal}|{sku}" if (portal or sku) else url,
            "feed_type": _clean(row.get("feed_type")),
            "portal": portal,
            "sku_or_ean": sku,
            "category": _clean(row.get("category")),
            "title": _clean(row.get("title")),
            "best_price_eur": _to_float(row.get("best_price_eur")),
            "prev_price_eur": _to_float(row.get("prev_price_eur")),
            "delta_pct": _to_float(row.get("delta_pct")),
            "merchants_count": _to_int(row.get("merchants_count")),
            "in_stock": _to_bool(row.get("in_stock")),
            "url": url,
            "captured_at": _clean(row.get("captured_at")),
        }
    raise ValueError(f"unknown vertical: {vertical!r}")


def _filter_matches(vertical: str, row: dict, filter_text: str) -> bool:
    needle = _clean(filter_text).lower()
    if not needle:
        return True
    if vertical == "proptech":
        hay = " ".join(str(row.get(key) or "") for key in ("source", "country", "city")).lower()
        return needle in hay
    if vertical == "freight":
        return _clean(row.get("phy_state")).upper() == _clean(filter_text).upper()[:2]
    hay = " ".join(str(row.get(key) or "") for key in ("feed_type", "portal")).lower()
    return needle in hay


def _request_json(url: str, retries: int = 3) -> dict:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if os.environ.get("IE_PROBE") == "1":
        request_headers["X-IE-Probe"] = "1"
    last_error = ""
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(url, headers=request_headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8", "replace"))
            if not isinstance(payload, dict):
                raise FeedRailError("FeedRail returned an unexpected response shape")
            return payload
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            detail = ""
            try:
                parsed = json.loads(body)
                raw = parsed.get("detail") if isinstance(parsed, dict) else None
                if isinstance(raw, list):
                    detail = "; ".join(
                        str(item.get("msg") or item.get("loc") or item) if isinstance(item, dict) else str(item)
                        for item in raw
                    )
                elif raw is not None:
                    detail = str(raw)
            except (ValueError, TypeError):
                pass
            detail = _clean(detail)[:200]
            if exc.code in RETRY_CODES and attempt < retries:
                last_error = f"HTTP {exc.code}"
                _time.sleep(RETRY_BASE_DELAY * attempt)
                continue
            if exc.code == 429:
                raise FeedRailError("FeedRail rate limit reached (HTTP 429). Try again later or use a smaller limit") from None
            if exc.code == 422:
                raise FeedRailError(f"FeedRail rejected a request parameter (HTTP 422)" + (f": {detail}" if detail else "")) from None
            raise FeedRailError(f"FeedRail API error (HTTP {exc.code})" + (f": {detail}" if detail else "")) from None
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            if attempt < retries:
                _time.sleep(RETRY_BASE_DELAY * attempt)
                continue
            raise FeedRailError(f"FeedRail request failed: {last_error[:200]}") from None
    raise FeedRailError(f"FeedRail request failed: {last_error[:200]}")


def _fmt_number(value: float | int | None) -> str:
    if value is None:
        return "not stated"
    number = float(value)
    if number.is_integer():
        return f"{int(number):,}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def _format_totals(totals: dict) -> str:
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


def _build_digest(rows: list[dict], query: dict, *, totals: dict, filter_notes: list[str], matched: int) -> str:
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
        bits.append(f"min_value={_fmt_number(query['min_value'])}")
    if query["max_value"] > 0:
        bits.append(f"max_value={_fmt_number(query['max_value'])}")
    if query["cargo"]:
        bits.append(f"cargo={query['cargo']}")
    if query["new_authorities_only"]:
        bits.append("new_authorities_only=true")
    bits.append(f"only_new={'true' if query['only_new'] else 'false'}")
    lines.append("Query: " + ", ".join(bits))
    totals_line = _format_totals(totals)
    if totals_line:
        lines.append("Live totals: " + totals_line)
    for note in filter_notes:
        lines.append("Filter note: " + note)
    if query["only_new"]:
        lines.append(f"Rows matched before dedupe: {matched}")
    if not rows:
        lines.append("No new rows matched this run." if query["only_new"] else "No rows matched this run.")
    for index, row in enumerate(rows[:DIGEST_MAX_ROWS], start=1):
        vertical = row.get("vertical")
        if vertical == "proptech":
            price = row.get("price")
            price_text = f"{row.get('currency') or 'price'} {_fmt_number(price)}" if price is not None else "price not stated"
            place = ", ".join(part for part in (row.get("address"), row.get("city"), row.get("country")) if part) or "address not stated"
            details = []
            if row.get("beds") is not None:
                details.append(f"{_fmt_number(row.get('beds'))} bed")
            if row.get("baths") is not None:
                details.append(f"{_fmt_number(row.get('baths'))} bath")
            if row.get("area") is not None:
                details.append(f"{_fmt_number(row.get('area'))} {row.get('area_unit') or 'area'}")
            lines.append(
                f"{index}. [proptech] {place} | {price_text} {row.get('kind') or 'listing'} | {' / '.join(details) or 'size not stated'} | "
                f"{row.get('source') or 'portal not stated'} | listed {row.get('listed_at') or 'unknown'} | {row.get('url') or 'URL not provided'}"
            )
        elif vertical == "freight":
            place = ", ".join(part for part in (row.get("phy_city"), row.get("phy_state")) if part) or "location not stated"
            cargo_text = ", ".join(row.get("cargo") or []) or "cargo not stated"
            lines.append(
                f"{index}. [freight] {row.get('legal_name') or 'unnamed carrier'} | DOT {row.get('dot_number') or 'not provided'} | "
                f"{place} | {_fmt_number(row.get('power_units'))} power units | {cargo_text} | "
                f"authority {row.get('add_date') or 'unknown'} | {row.get('phone') or 'phone not listed'}"
            )
        else:
            price = row.get("best_price_eur")
            price_text = f"EUR {_fmt_number(price)}" if price is not None else "price not stated"
            delta = row.get("delta_pct")
            delta_text = f"{_fmt_number(delta)}% vs prev" if delta is not None else "no prior price"
            lines.append(
                f"{index}. [dach] {row.get('title') or 'untitled'} | {row.get('portal') or 'portal not stated'} | "
                f"{price_text} ({delta_text}) | {_fmt_number(row.get('merchants_count'))} merchants | "
                f"captured {row.get('captured_at') or 'unknown'} | {row.get('url') or 'URL not provided'}"
            )
    if count > DIGEST_MAX_ROWS:
        lines.append(f"... and {count - DIGEST_MAX_ROWS} more rows in the JSON and CSV output.")
    lines.append("Powered by FeedRail: https://getfeedrail.com/")
    return "\n".join(lines)


def _validate(
    vertical: str,
    filter: str,
    segment: str,
    limit: int,
    min_value: float,
    max_value: float,
    cargo: str,
    new_authorities_only: bool,
    dedupe_days: int,
    base_url: str,
) -> dict:
    vertical_clean = (_clean(vertical) or "freight").lower()
    if vertical_clean not in VERTICAL_TOKENS:
        raise ValueError("vertical must be one of: " + ", ".join(VERTICAL_TOKENS))
    filter_clean = _clean(filter)
    if len(filter_clean) > 80:
        raise ValueError("filter must be 80 characters or fewer")
    segment_clean = _clean(segment).lower()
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
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if isinstance(min_value, bool):
        raise ValueError("min_value must be a number of 0 or more")
    try:
        min_float = float(min_value if _clean(min_value) != "" else 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("min_value must be a number of 0 or more") from exc
    if min_float < 0:
        raise ValueError("min_value must be 0 or more")
    if isinstance(max_value, bool):
        raise ValueError("max_value must be a number of 0 or more")
    try:
        max_float = float(max_value if _clean(max_value) != "" else 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_value must be a number of 0 or more") from exc
    if max_float < 0:
        raise ValueError("max_value must be 0 or more")
    if max_float > 0 and max_float < min_float:
        raise ValueError("max_value must be 0 (disabled) or greater than or equal to min_value")
    cargo_clean = _clean(cargo)
    if len(cargo_clean) > 80:
        raise ValueError("cargo must be 80 characters or fewer")
    if cargo_clean and vertical_clean not in ("freight", "all"):
        raise ValueError("cargo applies to freight runs only; use vertical freight or all")
    if new_authorities_only and vertical_clean not in ("freight", "all"):
        raise ValueError("new_authorities_only applies to freight runs only; use vertical freight or all")
    if isinstance(dedupe_days, bool):
        raise ValueError("dedupe_days must be between 1 and 3650")
    try:
        dedupe_int = int(dedupe_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("dedupe_days must be between 1 and 3650") from exc
    if not 1 <= dedupe_int <= 3650:
        raise ValueError("dedupe_days must be between 1 and 3650")
    base = _clean(base_url).rstrip("/") or BASE_URL
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("base_url must be an http or https URL such as https://getfeedrail.com")
    return {
        "vertical": vertical_clean,
        "filter": filter_clean,
        "segment": segment_clean,
        "limit": limit_int,
        "min_value": min_float,
        "max_value": max_float,
        "cargo": cargo_clean,
        "new_authorities_only": bool(new_authorities_only),
        "dedupe_days": dedupe_int,
        "base_url": base,
    }


def main(
    vertical: str = "freight",
    filter: str = "",
    segment: str = "",
    limit: int = 25,
    min_value: float = 0,
    max_value: float = 0,
    cargo: str = "",
    new_authorities_only: bool = False,
    only_new: bool = True,
    seen: dict = None,
    dedupe_days: int = 30,
    base_url: str = "https://getfeedrail.com",
) -> dict:
    """Fetch FeedRail sample rows for PropTech, FMCSA freight or DACH feeds.

    Args:
        vertical: Feed to fetch: proptech, freight, dach or all.
        filter: Two-letter US state for freight, portal or city substring for proptech, feed type or portal substring for dach.
        segment: Freight only, insurance or factoring. Empty means all carriers.
        limit: Rows per vertical, 1 to 50.
        min_value: Minimum price, power units or EUR price depending on the vertical. 0 disables it.
        max_value: Maximum price, power units or EUR price depending on the vertical. 0 disables it.
        cargo: Freight only keyword matched against cargo types, such as Hazmat.
        new_authorities_only: Freight only, keep carriers where is_new_authority is true.
        only_new: Drop rows whose key is already in seen within dedupe_days.
        seen: Mapping of seen row keys to UTC timestamps, returned updated for the next run.
        dedupe_days: Days a seen row stays suppressed.
        base_url: FeedRail origin URL.
    """
    query = _validate(
        vertical, filter, segment, limit, min_value, max_value, cargo,
        new_authorities_only, dedupe_days, base_url,
    )
    verticals = VERTICALS if query["vertical"] == "all" else (query["vertical"],)
    rows: list[dict] = []
    totals: dict[str, dict] = {}
    notes: list[str] = []
    endpoints: list[str] = []
    raw_count = 0
    fallback = False
    for name in verticals:
        params: dict[str, str] = {}
        if query["filter"]:
            params["filter"] = query["filter"]
        if name == "freight" and query["segment"]:
            params["segment"] = query["segment"]
        params["limit"] = str(query["limit"])
        params["format"] = "json"
        url = f"{query['base_url']}/api/samples/{name}?{urllib.parse.urlencode(params)}"
        payload = _request_json(url)
        raw_rows = payload.get("rows")
        if not isinstance(raw_rows, list):
            raise FeedRailError("FeedRail response did not include a rows list")
        vertical_rows = [_normalize(name, row) for row in raw_rows if isinstance(row, dict)]
        if query["filter"] and vertical_rows:
            matching = [row for row in vertical_rows if _filter_matches(name, row, query["filter"])]
            if len(matching) != len(vertical_rows):
                notes.append(
                    f"{name} filter {query['filter']!r} matched {len(matching)} of {len(vertical_rows)} sample rows; "
                    "the sample endpoint fell back to unfiltered rows, so the runner kept only matching rows."
                )
                fallback = True
                vertical_rows = matching
        if name == "proptech":
            totals[name] = {
                "total_listings": _to_int(payload.get("total_listings")) or 0,
                "portals": len(payload.get("sources") or []),
            }
        elif name == "freight":
            totals[name] = {
                "total_carriers": _to_int(payload.get("total_carriers")) or 0,
                "new_authorities": _to_int(payload.get("new_authorities")) or 0,
            }
        else:
            totals[name] = {
                "feeds_active": _to_int(payload.get("feeds_active")) or 0,
                "coverage": _clean(payload.get("coverage")),
                "updated_at": _clean(payload.get("updated_at")),
            }
        rows.extend(vertical_rows)
        endpoints.append(url)
        raw_count += len(raw_rows)
    filtered: list[dict] = []
    for row in rows:
        value = row.get("price") if row["vertical"] == "proptech" else row.get("power_units") if row["vertical"] == "freight" else row.get("best_price_eur")
        if query["min_value"] > 0 or query["max_value"] > 0:
            if value is None:
                continue
            if query["min_value"] > 0 and value < query["min_value"]:
                continue
            if query["max_value"] > 0 and value > query["max_value"]:
                continue
        if row["vertical"] == "freight":
            if query["cargo"]:
                cargo_text = " ".join(row.get("cargo") or []).lower()
                if query["cargo"].lower() not in cargo_text:
                    continue
            if query["new_authorities_only"] and row.get("is_new_authority") is not True:
                continue
        filtered.append(row)
    matched = len(filtered)
    updated_seen = dict(seen or {})
    if only_new:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=query["dedupe_days"])
        kept: dict[str, str] = {}
        for key, raw_ts in updated_seen.items():
            try:
                parsed = datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
            except ValueError:
                parsed = None
            if parsed is not None:
                parsed = parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            if parsed is not None and parsed >= cutoff:
                kept[str(key)] = parsed.isoformat().replace("+00:00", "Z")
        fresh: list[dict] = []
        stamp = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")
        for row in filtered:
            key = f"{row['vertical']}:{row['dedupe_key']}"
            if key in kept:
                continue
            kept[key] = stamp
            fresh.append(row)
        rows_out = fresh
        updated_seen = kept
    else:
        rows_out = filtered
    digest = _build_digest(
        rows_out,
        {**query, "only_new": bool(only_new)},
        totals=totals,
        filter_notes=notes,
        matched=matched,
    )
    return {
        "vertical": query["vertical"],
        "totals": totals,
        "totals_text": _format_totals(totals),
        "query": {**query, "only_new": bool(only_new)},
        "raw_count": raw_count,
        "matched_before_dedupe": matched,
        "count": len(rows_out),
        "filter_fallback": fallback,
        "filter_notes": notes,
        "endpoints": endpoints,
        "rows": rows_out,
        "digest": digest,
        "seen": updated_seen,
        "source": "https://getfeedrail.com/",
    }
