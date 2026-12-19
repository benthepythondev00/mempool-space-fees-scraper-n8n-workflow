# Launch week: Bitcoin Fee Pulse with n8n, Slack and Google Sheets (github)

Date: 2026-12-19

## Day 1

- Engine job publishes `benthepythondev00/mempool-space-fees-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON, `action.yml`, runner, examples and `llms.txt`, and records the verified live URL in `ecosystem_dist` and `organic`.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `bitcoin`, `bitcoin-fees`, `mempool`, `apify`, `github-actions`, `slack`, `google-sheets` and `workflow-automation`.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `mempool-space-fees-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community or r/Bitcoin thread where someone asks how to watch Bitcoin fees or mempool fee spikes, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since n8n template submissions are skipped per Ben 2026-10-06.
- Engine job watches Apify Actor runs for `mempool-space-fees-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count for `mempool-space-fees-scraper` with the day 1 baseline (126 total runs, 2 total users, 1 monthly user, 0 reviews, 29 of 29 public runs in 30 days succeeded before this change) to check for referral runs and real fee rows.
- Engine job refreshes `data/actor.json` if Apify pricing or metadata drifts.
- Engine job answers any GitHub issue with setup problems and fixes the workflow JSON, runner or alert evaluation if a real import or threshold error is reported.

## Measure

- GitHub repository views: at least 40 by day 7
- GitHub clones and release downloads: at least 8 by day 7
- New Apify runs for `mempool-space-fees-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
