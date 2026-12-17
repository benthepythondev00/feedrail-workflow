# Listing research: FeedRail Workflow (github)

Date: 2026-12-17
Store: github

## Search terms
- `feedrail`: rank before: #2 of 5 (GitHub repository search on 2026-12-17) and not found in the top 100 on Apify Store search for `feedrail` (100 results returned, none is FeedRail)
- `real estate data feed github action`: rank before: not found of 0 (GitHub repository search returned 0 repositories)
- `windmill data feed`: rank before: not found of 0 (GitHub repository search returned 0 repositories)
- `proptech data feed`: rank before: #2 of 2 (only `benthepythondev00/feedrail-starter` and an unrelated MLS Grid repo)
- `github action data feed`: rank before: not found of 74 (top results are unrelated feed alert Actions and general repos)
- `fmcsa carrier feed`: rank before: not found of 3 (top results are the two `benthepythondev00` FMCSA repos and one unrelated insurance repo)

## Rivals
- [Bright Data Real Estate Datasets](https://brightdata.com/products/datasets/real-estate): "Real Estate Datasets - Buy Real Estate Data - $250/100K Records"; `$250` minimum order, up to `$0.0025` per record, 12 datasets and 360.1M+ records on 2026-12-17; leads with dataset counts and a buy-dataset flow.
- [RentCast API](https://www.rentcast.io/api): "Real Estate & Property Data API"; Developer `$0` for 50 requests/mo, Foundation `$74/mo` for 1,000, Growth `$199/mo` for 5,000, Scale `$449/mo` for 25,000; leads with 150+ million property records and an MCP server plus Zapier.
- [CarrierOk](https://www.carrierok.com/pricing): "Know exactly who you're doing business with."; Pro `$149/mo`, Team `$349/mo`, Business `$499/mo`; leads with 7 BASICs, ISS score, 50+ risk signals and a 14-day free trial that requires a card.
- [Grepsr](https://www.grepsr.com/pricing/): "Fully managed web data extraction so you can focus on insights, not infrastructure."; Starter Pack starting at `$100` based on records; leads with managed extraction packs and CSV, JSON, Parquet or XML delivery.
- [Zillow Detail Scraper (Apify)](https://apify.com/maxcopell/zillow-detail-scraper): "Get details of Zillow properties from URLs."; from `$3.60` per 1,000 results on Free (`$0.0036` per result, tiered down to `$0.0017` on Gold); 10,943 users, 18 reviews at 4.34 stars on 2026-12-17; leads with one detail row per Zillow URL and no workflow node or dedupe runner.
- [FMCSA Trucking Scraper (Apify)](https://apify.com/scrapesage/fmcsa-trucking-scraper): "FMCSA Trucking Scraper - Motor Carriers, Authority & Leads"; `$0.005` per carrier record; 239 users, 0 reviews on 2026-12-17; leads with carrier lookup, authority and insurance fields and no GitHub Action or Windmill script.
- [Zillow & Redfin Property Data Scraper (Apify)](https://apify.com/scrapebench/zillow-redfin-property-scraper): "Zillow & Redfin Property Data Scraper"; `$0.004` per property lookup (market insights as a second event); 144 users, 0 reviews on 2026-12-17; leads with one property lookup per address and no workflow Action or dedupe runner.
- [feedrail-starter](https://github.com/benthepythondev00/feedrail-starter): "Free sample client and schemas for FeedRail managed B2B data feeds"; MIT; leads with a small Python client and sample schema, no GitHub Action, Windmill script or dedupe state.

## Applied
- Title: `FeedRail: PropTech, FMCSA & DACH Data Feeds` (43 characters, within GitHub Marketplace's 100-character limit)
- Repository: `benthepythondev00/feedrail-workflow` with tag `v1.0.0`, used as `uses: benthepythondev00/feedrail-workflow@v1.0.0`
- Headline: `FeedRail Workflow: GitHub Action and Windmill script for PropTech, FMCSA freight and DACH data feeds`
- Description: Leads with what the workflow returns (live FeedRail sample rows for PropTech listings, US FMCSA carriers and DACH price rows; 90,665 listings, 6,895 carriers and 14 active feeds at the 2026-12-17 snapshot), both run paths (composite GitHub Action and Windmill Python script), the keyless sample endpoints, filters by state, portal, segment, cargo and value range, 30-day dedupe, JSON and CSV files and a digest. Answers cost, filter fallback, row limits and dedupe questions.
- Why: The managed rivals are either static datasets with a $250 minimum (Bright Data), per-request APIs (RentCast), a per-seat vetting platform (CarrierOk) or managed projects (Grepsr), and none of them ships a GitHub Action or Windmill script. The existing `feedrail-starter` library is a Python client only. This repository puts FeedRail's live samples into CI and workflow pickers with the same field names production feeds use, and links back to FeedRail for managed delivery.

## Feature baseline
- Free sample before payment: baseline (4 of 8 rivals have a free or low-cost first step: Bright Data sample datasets and $250 minimum, RentCast free 50 requests, CarrierOk 14-day trial, Grepsr sample packs; feedrail-starter is free; Apify charges per run on credit); ours: yes, tested by live runs in `examples/real-run-freight.json`, `examples/real-run-proptech.json` and `examples/real-run-dach.json` and by `test_cli_dry_run_and_live_run`
- Published pricing on the page: baseline (7 of 8 rivals; Bright Data, RentCast, CarrierOk, Grepsr and all three Apify actors publish prices, feedrail-starter only names plan tiers); ours: yes, README pricing table matches `data/service.json` and is checked by `test_snapshot_contract_matches_live_shape`
- JSON and CSV output: baseline (7 of 8 rivals: Bright Data datasets, RentCast API JSON, Grepsr CSV/JSON/Parquet/XML, Apify datasets JSON/CSV, feedrail-starter JSON/CSV helpers); ours: yes, tested by `test_csv_columns_escaping_and_empty_rows` and the three `examples/real-run-*.json` and `.csv` files
- Filter by geography, category or segment: baseline (6 of 8 rivals: RentCast address criteria, CarrierOk segments, Grepsr project filters and all three Apify actors accept URL or lookup input filters); ours: yes, tested by `test_fetch_freight_state_and_totals`, `test_fetch_proptech_and_dach_and_all` and `test_client_side_fallback_flagged_when_server_falls_back`
- Scheduled or recurring delivery: baseline (4 of 8 rivals: Bright Data Data Firehose, RentCast alerts, CarrierOk monitoring, Grepsr recurring packs; Apify schedules live on the platform); ours: yes, tested by `test_end_to_end_freight_run_with_dedupe` and the cron snippet in README
- GitHub Action and Windmill script in one MIT package: differentiator (0 of 8 rivals); ours: yes, tested by `test_action_metadata` and `test_windmill_all_verticals_and_cargo`
- 30-day row dedupe in a JSON state file: differentiator (0 of 8 rivals expose a local dedupe state file); ours: yes, tested by `test_only_new_dedupe_and_prune`, `test_state_file_round_trip_and_invalid_json` and `test_windmill_freight_with_filters_dedupe_and_seen`
- Filter-fallback detection so a state filter never returns other states: differentiator (0 of 8 rivals; none discloses fallback behavior); ours: yes, tested by `test_client_side_fallback_flagged_when_server_falls_back` and `test_value_cargo_and_authority_filters`
- Plain-text digest ready for Slack or email: differentiator (2 of 8 rivals: RentCast alerts and CarrierOk alerts are hosted notifications; the others return datasets or files); ours: yes, tested by `test_digest_formats_all_verticals_and_cap`
- Apify dataset output and platform scheduling UI: differentiator (not offered by the managed rivals; Apify actors provide it); ours: no (writes local JSON and CSV files; GitHub Actions and Windmill provide scheduling)

## AI search (GEO/AEO)
- "Is there a GitHub Action for FeedRail B2B data feeds?": answered by the README FAQ "Is there a GitHub Action for FeedRail B2B data feeds?" and `action.yml`
- "How do I use FeedRail without an API key?": answered by the README FAQ "How do I use FeedRail without an API key?" and `examples/real-run-freight.json`
- "How much does FeedRail cost?": answered by the README "Pricing" table and `data/service.json` plan amounts (`$750/mo`, `$990/mo`, `€990/mo`)
- "How many rows can I fetch from the FeedRail sample API per run?": answered by the README FAQ "How many rows can I fetch per run?" and the `limit` input (1 to 50 per vertical)
- "How do I avoid duplicate FeedRail rows across scheduled runs?": answered by the README FAQ "How do I avoid duplicate rows across scheduled runs?" and the `only_new` input
- "Can I run FeedRail in Windmill or another Python runner?": answered by the README "Quick start in Windmill" section and `windmill/feedrail_samples.py`

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
