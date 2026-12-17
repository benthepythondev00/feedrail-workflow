# Launch week: FeedRail Workflow (github)

Date: 2026-12-17

## Day 1

- Engine job publishes `benthepythondev00/feedrail-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, `action.yml`, runner, Windmill script and examples, and records the asset in `ecosystem_dist` with status `live`.
- Engine job sets repository topics `github-actions`, `workflow-automation`, `windmill`, `fmcsa`, `real-estate`, `proptech`, `b2b-data`, `data-feeds`, `carrier-data` and `python`.
- Engine job checks the GitHub Actions CI run for the release commit and confirms it passes. GitHub Marketplace publication needs the owner's GitHub Marketplace Developer Agreement acceptance and a 2FA release click, so the engine proposes that as its own step instead of doing it here.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `feedrail-workflow`.
- Engine job runs `scripts/generate_snapshot.py --check` against the live FeedRail API and refreshes `data/service.json` if plans, endpoints, stats or sample fields drift.
- Draft for Ben only: one short factual note in a data-engineering or n8n community thread where someone asks how to monitor FMCSA carrier authorities or property portals in GitHub Actions or Windmill, disclosing authorship and linking `https://github.com/benthepythondev00/feedrail-workflow`. No unsolicited posts, no mass outreach and no fake reviews.
- Engine job checks whether FeedRail's `/llms.txt` or developer pages should link the workflow repository; if the FeedRail app repo is outside this job's worktree, open a follow-up proposal instead.

## Day 4-7

- Engine job reads GitHub repository views, clones and release downloads again and checks new issues for setup or filter problems.
- Engine job runs `scripts/generate_snapshot.py --check` and refreshes `data/service.json` if the live contract changed.
- Engine job checks GitHub search for `feedrail`, `real estate data feed github action`, `windmill data feed`, `proptech data feed` and `fmcsa carrier feed` and records the rank in `docs/listing-research.md`.
- Engine job checks FeedRail funnel or server logs for referral visits from the repository URL, if the engine holds the log access.
- Engine job checks whether the Windmill script fits a Windmill Hub submission once a Windmill account is connected; a Hub submission is separate from this repository and needs a signed-in workspace.

## Measure

- GitHub repository views: at least 40 by day 7
- GitHub clones and release downloads: at least 8 by day 7
- Action runs or Windmill imports reported in issues: 0 unresolved setup failures by day 7
- GitHub search presence for `feedrail` and `real estate data feed github action`: repository indexed by day 7
- FeedRail referral visits or new checkout starts attributed to the repository: at least 1 by day 30
