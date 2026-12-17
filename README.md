# FeedRail Workflow: GitHub Action and Windmill script for PropTech, FMCSA freight and DACH data feeds

FeedRail Workflow is a composite GitHub Action named **FeedRail: PropTech, FMCSA & DACH Data Feeds**, a standard-library Python CLI and a ready-to-paste Windmill script that pull live sample rows from the [FeedRail](https://getfeedrail.com/) sample API and save normalized JSON, CSV and a plain-text digest. At the 2026-12-17 snapshot the FeedRail sample API reported 90,665 PropTech listings across 15 portals, 6,895 US FMCSA carriers (all 6,895 flagged as new authorities) and 14 active DACH feeds covering Germany, Austria and Switzerland.

The workflow adds per-vertical normalization, state, portal, segment, cargo and value filters, 30-day row dedupe in a JSON state file, and ready-to-use output files for sales operations, data teams and developers who want FeedRail rows in a schedule or CI job without writing an API client. A public FeedRail API key is not required, because every row comes from the public sample endpoints.

## What is in this repository

| File | Purpose |
| --- | --- |
| `action.yml` | Composite GitHub Action with inputs for vertical, filter, segment, limit, value range, cargo, dedupe state and output paths, plus eight outputs |
| `scripts/feedrail_workflow.py` | Standard-library Python 3.9+ runner used by the Action and directly from the command line |
| `windmill/feedrail_samples.py` | Self-contained Windmill Python script exposing `main(...)` with normalized rows, totals, digest and updated `seen` state |
| `examples/real-run-freight.json` and `.csv` | Five live FMCSA freight rows from the Texas filter on 2026-12-17 |
| `examples/real-run-proptech.json` and `.csv` | Five live PropTech rows from the Zoopla filter on 2026-12-17 |
| `examples/real-run-dach.json` and `.csv` | Five live DACH rows from the ecommerce price monitor filter on 2026-12-17 |
| `data/service.json` | Dated snapshot of live FeedRail plans, endpoints, stats and sample fields |
| `scripts/generate_snapshot.py` | Writes or checks `data/service.json` against the live FeedRail API |
| `tests/test_bundle.py` | Offline unit tests for the runner, filters, dedupe, errors, CSV, GitHub outputs, the Windmill script, metadata and docs |
| `docs/listing-research.md` and `docs/launch-plan.md` | Competitor research and launch week notes |
| `llms.txt` | Compact answer map for AI coding assistants and agents |

## Quick start with GitHub Actions

Add this workflow in `.github/workflows/feedrail.yml` in your repository:

```yaml
name: New FeedRail rows

on:
  schedule:
    - cron: "0 13 * * 1-5"
  workflow_dispatch:

jobs:
  feedrail:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/feedrail-workflow@v1.0.0
        with:
          vertical: "freight"
          filter: "TX"
          segment: "insurance"
          limit: "25"
          min_value: "0"
          max_value: "0"
          cargo: ""
          new_authorities_only: "false"
          only_new: "true"
          state_path: "feedrail-seen.json"
          dedupe_days: "30"
          output_path: "feedrail-rows.json"
          csv_path: "feedrail-rows.csv"
```

The Action writes the JSON array to `output_path`, the flat CSV to `csv_path` and sets these outputs:

| Output | Example | Meaning |
| --- | --- | --- |
| `count` | `25` | Rows saved after filters and dedupe |
| `matched` | `25` | Rows matched before dedupe |
| `digest` | `FeedRail: 25 new freight rows...` | Plain-text digest for Slack, email or a pull request comment |
| `output_path` | `feedrail-rows.json` | Path of the JSON file |
| `csv_path` | `feedrail-rows.csv` | Path of the CSV file |
| `vertical` | `freight` | Vertical used for the run |
| `totals` | `freight: 6,895 carriers...` | Live totals reported by the sample endpoints |
| `filter_fallback` | `false` | True when the sample API returned unfiltered rows and the runner filtered them client-side |

`only_new` dedupe reads and writes the JSON file at `state_path`. To keep dedupe working between scheduled runs, upload and restore that file with `actions/cache` or `actions/upload-artifact`, or commit it to a branch you control. The digest is capped at the first 25 rows with a note when more rows are in the files.

## Quick start from the command line

```bash
python3 scripts/feedrail_workflow.py \
  --vertical freight \
  --filter TX \
  --segment insurance \
  --limit 10 \
  --no-only-new \
  --output feedrail-rows.json \
  --csv-output feedrail-rows.csv
```

Use `--dry-run` to print the resolved request URLs and parameters without making an HTTP request. `--vertical all` fetches PropTech, freight and DACH rows in one run. `--min-value` and `--max-value` filter on price (PropTech), power units (freight) or best price in EUR (DACH). `--cargo Hazmat` and `--new-authorities-only` apply to freight rows.

## Quick start in Windmill

1. Create a new Python script in your Windmill workspace and paste `windmill/feedrail_samples.py`. It uses only the Python standard library, so no requirements file is needed.
2. Call it with `vertical`, `filter`, `segment`, `limit`, `min_value`, `max_value`, `cargo`, `new_authorities_only`, `only_new`, `seen`, `dedupe_days` and `base_url`.
3. The script returns `vertical`, `totals`, `totals_text`, `query`, `count`, `matched_before_dedupe`, `filter_fallback`, `filter_notes`, `endpoints`, `rows`, `digest`, `seen` and `source`. Pass `seen` back on the next run to keep dedupe state, and feed `digest` into a message step.

Windmill Hub publishes scripts from a signed-in workspace folder with **Publish to Hub**, after which the Windmill team reviews the submission. This repository ships the tested script for direct import; a Hub listing is created separately from a Windmill account.

## Inputs

| Input | Default | Description |
| --- | --- | --- |
| `vertical` | `freight` | `proptech`, `freight`, `dach` or `all` |
| `filter` | empty | Two-letter US state for freight, portal or city substring for PropTech, feed type or portal substring for DACH; empty means all |
| `segment` | empty | Freight only: `insurance` or `factoring`; empty means all carriers |
| `limit` | `25` | Rows per vertical, `1` to `50` (the public sample endpoint maximum) |
| `min_value` | `0` | Minimum price, power units or EUR price depending on the vertical; `0` disables it |
| `max_value` | `0` | Maximum price, power units or EUR price depending on the vertical; `0` disables it |
| `cargo` | empty | Freight only: case-insensitive keyword matched against cargo types, such as `Hazmat` |
| `new_authorities_only` | `false` | Freight only: keep carriers where `is_new_authority` is true |
| `only_new` | `true` | Drop rows already recorded in `state_path` within `dedupe_days` |
| `state_path` | `feedrail-seen.json` | JSON state file for dedupe |
| `dedupe_days` | `30` | Days a seen row key stays suppressed |
| `output_path` | `feedrail-rows.json` | JSON output path |
| `csv_path` | `feedrail-rows.csv` | CSV output path |
| `base_url` | `https://getfeedrail.com` | FeedRail origin URL; change only for a self-hosted mirror |

## Output fields

Each row in the JSON array has `vertical`, `dedupe_key` and the fields for its feed:

| Vertical | Fields |
| --- | --- |
| `proptech` | `source`, `kind`, `address`, `city`, `region`, `postal_code`, `country`, `price`, `currency`, `price_period`, `beds`, `baths`, `area`, `area_unit`, `property_type`, `listed_at`, `url` |
| `freight` | `dot_number`, `legal_name`, `dba_name`, `phy_city`, `phy_state`, `phy_zip`, `phone`, `email_address`, `company_officer`, `power_units`, `total_drivers`, `fleet_tier`, `operation_class`, `cargo` (list), `add_date`, `is_new_authority` |
| `dach` | `feed_type`, `portal`, `sku_or_ean`, `category`, `title`, `best_price_eur`, `prev_price_eur`, `delta_pct`, `merchants_count`, `in_stock`, `url`, `captured_at` |

The CSV uses the same values with explicit column names across all three verticals: `vertical`, `dedupe_key`, `source`, `kind`, `address`, `city`, `region`, `postal_code`, `country`, `price`, `currency`, `price_period`, `beds`, `baths`, `area`, `area_unit`, `property_type`, `listed_at`, `dot_number`, `legal_name`, `dba_name`, `phy_city`, `phy_state`, `phy_zip`, `phone`, `email_address`, `company_officer`, `power_units`, `total_drivers`, `fleet_tier`, `operation_class`, `cargo`, `add_date`, `is_new_authority`, `feed_type`, `portal`, `sku_or_ean`, `category`, `title`, `best_price_eur`, `prev_price_eur`, `delta_pct`, `merchants_count`, `in_stock`, `captured_at`, `url`. Booleans are written as `true` or `false`, and freight cargo values are joined with `; `.

## Sample endpoints, filters and known behavior

The public sample endpoints need no key and no sign-up:

| Vertical | Endpoint | Filters the endpoint honors |
| --- | --- | --- |
| PropTech | `https://getfeedrail.com/api/samples/proptech` | `filter` matches portal, country or city substring; `limit` 1 to 50 |
| Freight | `https://getfeedrail.com/api/samples/freight` | `filter` is a two-letter US state code, `segment` is `insurance` or `factoring`; `limit` 1 to 50 |
| DACH | `https://getfeedrail.com/api/samples/dach` | `filter` matches `feed_type` or portal substring; `limit` 1 to 50 |

The runner always sends `format=json` and normalizes the response. On 2026-12-17 the live `segment` query parameter on the freight endpoint returned nationwide rows for both values, and the live DACH `filter` query parameter matched feed types such as `auto_dealer` and `ecommerce_price_monitor` as expected. When a `filter` value matches no sample rows, the live API falls back to unfiltered rows. The runner detects that case, keeps only matching rows client-side, sets `filter_fallback` to `true` and adds a line to `filter_notes` and the digest, so a fallback never silently returns the wrong state or portal.

## Pricing

FeedRail sells managed data feeds and custom pipelines. Prices are from the live `/api/plans` endpoint on 2026-12-17. Check [getfeedrail.com](https://getfeedrail.com/) for current prices.

| Vertical | Entry plan | Mid plan | Top plan | Annual prepay |
| --- | --- | --- | --- | --- |
| PropTech | `$990/mo` Managed Feed | `$2,950/mo` Dedicated Pipeline | `$5,500/mo` Enterprise Cluster | `$9,900/yr`, `$29,500/yr`, `$55,000/yr` |
| Freight | `$750/mo` Daily FMCSA Authority Feed | `$2,950/mo` Enriched Carrier Pipeline | `$4,950/mo` Multi-Branch Custom Pipeline | `$7,500/yr`, `$29,500/yr`, `$49,500/yr` |
| DACH | `€990/mo` Managed Preis- und Markt-Feed | `€2,950/mo` Tarif- und Lead-Pipeline | `€5,500/mo` Dedicated ERP und Daten-Cluster | `€9,900/yr`, `€29,500/yr`, `€55,000/yr` |

Annual plans are prepaid and equal ten monthly payments, which is two months free. Managed plans include a 99.5% broken-parser SLA, and the mid plans include a 7-day proof guarantee. Everything is async and self-serve: no call is required. Plans are ordered through Stripe Checkout on each vertical page ([PropTech](https://getfeedrail.com/proptech), [Freight](https://getfeedrail.com/freight), [DACH](https://getfeedrail.com/dach)). A custom 50-row proof for your own sources is available through the [async spec form](https://getfeedrail.com/#spec) with a reply within 24 hours. This repository itself is MIT-licensed code and needs no FeedRail purchase to use the sample endpoints.

## Data sources, terms and privacy

FeedRail PropTech rows come from public property portals including Zoopla, Rightmove, Apartments.com and Zumper. Freight rows come from public US FMCSA carrier registration records. DACH rows come from German, Austrian and Swiss price and inventory portals including Idealo, Geizhals, Mobile.de and ImmobilienScout24.

FeedRail's [Terms of Service](https://getfeedrail.com/terms) state that free previews show a subset of available records and that availability, timestamps, fields and row counts vary by source and filter. Users are responsible for their use of records, including compliance with applicable privacy, licensing and outreach requirements. The [privacy policy](https://getfeedrail.com/privacy) describes how sample requests and events are handled. This runner sends no data anywhere except the FeedRail HTTPS endpoints and writes your output and state files locally.

## Questions this repository answers (FAQ)

### Is there a GitHub Action for FeedRail B2B data feeds?

Yes. `action.yml` wraps the FeedRail sample API in a composite Action. It fetches PropTech listings, FMCSA freight carriers or DACH price rows, filters by state, portal, segment, cargo and value range, deduplicates new rows for 30 days, writes JSON and CSV, and exposes a plain-text digest for Slack or email.

### How do I use FeedRail without an API key?

Use the Action or runner as shipped. It calls the public sample endpoints at `https://getfeedrail.com/api/samples/proptech`, `/freight` and `/dach`, which need no key and no sign-up. For a full managed feed with your own portals, schedule and delivery destination, choose a plan on `getfeedrail.com`.

### How much does FeedRail cost?

FeedRail managed feeds start at `$750/mo` for the daily FMCSA freight feed, `$990/mo` for PropTech and `€990/mo` for DACH, with annual prepay at ten monthly payments (two months free). The GitHub Action and Windmill script in this repository use the free sample endpoints and are MIT licensed.

### How many rows can I fetch per run?

The public sample API returns up to 50 rows per vertical per call and 10 rows by default. Set `limit` between 1 and 50. Use `vertical: all` to fetch all three verticals in one run, up to 50 rows each.

### How do I avoid duplicate rows across scheduled runs?

Set `only_new: "true"` and keep `state_path` between runs with `actions/cache`, an artifact step or a branch you control. The runner stores a row key with a UTC timestamp and suppresses it for `dedupe_days` (default 30). The key is the listing URL for PropTech, the DOT number for freight and portal plus SKU for DACH, with a fallback when those are missing.

### Why did a state or portal filter return rows from other states?

When a `filter` value matches no sample rows, the live sample endpoint falls back to unfiltered rows. The runner detects the mismatch, keeps only rows that match the requested filter, sets the `filter_fallback` output to `true`, and adds a `Filter note:` line to the digest. You always get only matching rows, and you can see when a fallback happened.

### Can I run FeedRail in Windmill or another Python runner?

Yes. `windmill/feedrail_samples.py` is a self-contained Python script with a `main(...)` function and no third-party dependencies. `scripts/feedrail_workflow.py` runs the same normalization from any Python 3.9+ job that can reach HTTPS.

### What happens when a run has no matches or the API errors?

A run with zero matches exits successfully, writes an empty JSON array and a CSV header, and prints a digest saying no rows matched. Rate limits and 5xx responses retry three times before exiting with a clear error. Invalid input such as a limit above 50 or an unknown vertical exits with code 2 and a message.

## How it compares

Competitor prices and facts were read from their public pages on 2026-12-17. They can change.

| Option | Price | What it gives you | Workflow fit |
| --- | --- | --- | --- |
| This GitHub Action and Windmill script | MIT code; free FeedRail sample endpoints; managed plans from $750/mo | 50-row keyless samples per vertical, filters, 30-day dedupe, JSON, CSV and digest | Import one Action or Windmill script; no API key required |
| [Bright Data Real Estate Datasets](https://brightdata.com/products/datasets/real-estate) | `$250` minimum order, up to `$0.0025` per record; 12 datasets and 360.1M+ records listed | Pre-collected static real-estate datasets you download and process yourself | Dataset purchase only; no scheduled workflow node or dedupe runner |
| [RentCast API](https://www.rentcast.io/api) | Developer `$0` for 50 requests/mo; Foundation `$74/mo`, Growth `$199/mo`, Scale `$449/mo` | Per-address property records, AVMs, active listings and market trends by API call | REST API with MCP and Zapier integrations; no GitHub Action or Windmill script |
| [CarrierOk](https://www.carrierok.com/pricing) | Pro `$149/mo`, Team `$349/mo`, Business `$499/mo` | Per-carrier intelligence inside its platform: 7 BASICs, ISS score, alerts | Carrier vetting platform; not a bulk feed or CI node |
| [Grepsr](https://www.grepsr.com/pricing/) | One-time Starter Pack starting at `$100`; recurring packs quoted | Managed web data extraction with CSV, JSON, Parquet or XML delivery | Managed service; no self-serve workflow node |
| [Zillow Detail Scraper (Apify)](https://apify.com/maxcopell/zillow-detail-scraper) | From `$3.60` per 1,000 results on Free (`$0.0036` per result, tiered down to `$0.0017` on Gold) | Zillow detail rows per URL; 10,943 users and 18 reviews at 4.34 stars on 2026-12-17 | Apify Actor only; no GitHub Action, Windmill script or local dedupe state |
| [FMCSA Trucking Scraper (Apify)](https://apify.com/scrapesage/fmcsa-trucking-scraper) | `$0.005` per carrier record; 239 users on 2026-12-17 | FMCSA carrier lookup, authority and insurance fields | Apify Actor only; no workflow package or keyless sample path |
| [feedrail-starter](https://github.com/benthepythondev00/feedrail-starter) | MIT | Small Python client and sample schemas for the same endpoints | Companion library; this repository adds the Action, CLI runner, Windmill script, dedupe and docs |

## Development and verification

Run the offline test suite from this directory:

```bash
python3 -m unittest discover -s tests -v
```

Check the committed snapshot against the live FeedRail API:

```bash
python3 scripts/generate_snapshot.py --check
```

The tests use a local mock HTTP server that mirrors the live response shapes. They cover query validation, filter fallback detection, row normalization for all three verticals, value, cargo and authority filters, 30-day dedupe and state pruning, retry behavior, CSV escaping, GitHub output formatting, the CLI dry run, the Windmill script, the Action metadata and the committed real-run examples.

## Attribution and support

Powered by FeedRail: https://getfeedrail.com/

FeedRail is operated by Listingrail. For API questions see the [FeedRail OpenAPI reference](https://getfeedrail.com/openapi.json), the [FeedRail llms.txt](https://getfeedrail.com/llms.txt) and the [honest comparison page](https://getfeedrail.com/compare). Support and legal contact: ben@listingrail.com.

Code in this repository is MIT licensed. See `LICENSE`. Sample rows are data returned by FeedRail and remain subject to [FeedRail's terms](https://getfeedrail.com/terms).
