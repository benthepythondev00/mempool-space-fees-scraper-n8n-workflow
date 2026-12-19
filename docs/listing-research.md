# Listing research: Bitcoin Fee Pulse with n8n, Slack and Google Sheets (github)

Date: 2026-12-19
Store: github

## Search terms

- `mempool`: our Actor `benthepythondev/mempool-space-fees-scraper` rank before: #4 of 41 (Apify Store API search, 2026-12-19)
- `mempool space`: our Actor rank before: #21 of 100 (Apify Store API search, 2026-12-19)
- `mempool fees`: our Actor rank before: #85 of 100 (Apify Store API search, 2026-12-19)
- `bitcoin fee`: our Actor rank before: #32 of 100 (Apify Store API search, 2026-12-19)
- `bitcoin transaction fee`: our Actor rank before: #43 of 100 (Apify Store API search, 2026-12-19)
- `bitcoin fees scraper`: our Actor rank before: #8 of 100 (Apify Store API search, 2026-12-19)

## Rivals

- [parseforge/mempool-bitcoin-scraper](https://apify.com/parseforge/mempool-bitcoin-scraper): "Scrape Bitcoin blocks, fees, mempool stats, and address or transaction details from Mempool.space, up to a million records per run."; from $2.00 / 1,000 results, 2 total users, 0 monthly users, 5.00 stars from 1 rating with no written review text; leads with blocks, fees, mempool summary, difficulty adjustment and address or transaction lookups in one flat schema.
- [zerobreak/bitcoin-mempool-fees-scraper](https://apify.com/zerobreak/bitcoin-mempool-fees-scraper): "Bitcoin Mempool Fees Scraper is a Python tool designed to extract real-time mempool transaction fee rates, priority estimates (low, medium, high), and unconfirmed transaction counts from blockchain data providers."; from $1.99 / 1,000 results, 2 total users, 1 monthly user, no ratings; leads with configurable fees, mempool, blocks and address modes plus duplicate reduction.
- [yadroo/bitcoin-mempool](https://apify.com/yadroo/bitcoin-mempool): "Live Bitcoin data from the public mempool.space API in clean JSON: recommended fees and congestion, mempool projections, address balances with transaction history, payment confirmation status (with RBF detection), blocks with pool and fee stats."; from $1.40 / 1,000 result items, 2 total users, 1 monthly user, no ratings; leads with ten modes across fees, mempool, blocks, address, tx, mining, lightning and price on mainnet and testnets.
- [jedii_123/btc-mempool-pulse](https://apify.com/jedii_123/btc-mempool-pulse): "Keyless Bitcoin mempool + fees monitor (mempool.space, no API key): mempool depth (tx count, vsize, total fee), fee tiers, recent block cadence, 60m hashrate. Stateful KVS: repeat runs report mempool drift + fee-tier shifts; alerts on fee-spike / mempool-surge / hashrate-dip."; from $1.00 / 1,000 dataset items, 2 total users, 1 monthly user, no ratings; leads with Actor-side stateful drift and alert types.
- [chrisp1211/bitcoin-mempool-scraper-max](https://apify.com/chrisp1211/bitcoin-mempool-scraper-max): "Scrape live Bitcoin network data from mempool.space: recommended fees, recent blocks, mempool stats, price and address balances. No API key. Pay per record; empty or failed runs cost nothing."; $1.00 / 1,000 records, 1 total user, 0 monthly users, no ratings; leads with a $0.001 per record price and no start fee.
- [0xgollum/bitcoin-pulse](https://apify.com/0xgollum/bitcoin-pulse): "One live signal feed for Bitcoin: price momentum, funding rates, open interest, long/short ratio and the Fear & Greed index, distilled into a pulse score and actionable trader signals."; $2.50 / 1,000 results, 42 total users, 7 monthly users, no ratings, 82.9% runs succeeded (7 failed of 41 in 30 days); adjacent Bitcoin signal leader, not a fee feed.

## Applied

- Title: `Bitcoin Fee Pulse with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/mempool-space-fees-scraper-n8n-workflow` with tag `v1.0.0` so the Action is usable as `uses: benthepythondev00/mempool-space-fees-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Mempool Space Fees Scraper Apify Actor, compare each fee snapshot with the previous reading, alert on configurable fee thresholds or spikes with a cooldown, log every snapshot to Google Sheets, and send alerts to Slack.
- Description: Leads with the concrete output fields (`fastest_fee`, `half_hour_fee`, `hour_fee`, `economy_fee`, `minimum_fee`, `fastest_delta`, `fastest_change_pct`, `alert`, `status`, `conditions`, `checked_at`, `source`, `scraped_at`), both delivery paths (n8n and GitHub Action), threshold and spike rules, cooldown state in workflow static data or a state file, dated Apify Free plan prices, Mempool Open Source Project license and trademark notes, a rival comparison and an FAQ. The FAQ answers price, login, empty runs, alert conditions, cooldown, GitHub Actions and missing fields.
- Why: No n8n template matches `mempool` (`https://api.n8n.io/api/templates/search?search=mempool` returned `totalWorkflows: 0` on 2026-12-19). GitHub repository search `mempool n8n` returned 2 repositories, neither a mempool fee alert workflow: `xCodeWraith/Crypto-Alpha-Scanner` (crypto alpha scanner) and `Velocity-BPA/n8n-nodes-bitcoin` (a community node with 0 stars, last update 2026-04-25). The target repository answered 404 before publish. Fee-focused Apify Actors are tied at 2 users each with no written reviews, and none ships a ready n8n workflow with threshold alerts, cooldown, Slack and Google Sheets. The wrapped Actor returned 1 real fee row on 19 December 2026 for `{"maxResults": 1}` in run `u9ecmuG0yiV4XQQzk`.

## Feature baseline

- Five recommended Bitcoin fee tiers (fastest, half hour, hour, economy, minimum in sat/vB): baseline (5 of 5 fee-focused rivals list these tiers); ours: yes, tested by `test_committed_real_run_and_snapshot` and the live run on 2026-12-19
- Result cap input: baseline (5 of 5 rivals cap returned rows); ours: yes, `maxResults` defaults to 1 because the Actor returns one current snapshot, tested by `test_runner_build_input_and_settings`
- Mempool depth, blocks, hashrate, whale transfers or address lookup: baseline (5 of 5 fee rivals return at least one of blocks, mempool stats, address or hashrate); ours: missing (the Actor returns fees only)
- Local fastest and economy fee thresholds: differentiator (`jedii_123` has Actor-side alerts for fee-spike, mempool-surge and hashrate-dip; no fee Actor ships workflow threshold settings); ours: yes, tested by `test_runner_evaluate_threshold_spike_and_cooldown` and `test_code_node_harness`
- Spike rule with multiplier, minimum delta and cooldown state: differentiator (0 of 5 rivals ship a configurable cooldown in a workflow or JSON state file); ours: yes, tested by `test_runner_evaluate_threshold_spike_and_cooldown` and the Code node harness
- Importable n8n workflow JSON: differentiator (0 of 5 rivals; n8n template search for `mempool` returned 0); ours: yes, tested by `test_workflow_shape`, `test_http_node_maps_input_to_actor` and `test_code_node_harness`
- Composite GitHub Action with JSON state file and v1.0.0 release: differentiator (0 of 5 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint` and published as tag `v1.0.0`
- Slack digest plus Google Sheets fee history: differentiator (0 of 5 rivals ship delivery nodes); ours: yes, wired in the workflow and digest tested by `test_runner_evaluate_first_run_and_quiet_second` and the Code node harness
- Dual-provider failover: differentiator ([kaitoeasyapi](https://apify.com/kaitoeasyapi/bitcoin-mempool-onchain-fees-whales-blocks-scraper) offers dual-rail Esplora failover); ours: missing (the Actor calls the single public mempool.space endpoint)

## AI search (GEO/AEO)

- "Is there an n8n workflow for Bitcoin fee alerts?": answered by the README title, intro, `workflows/bitcoin-fee-pulse.json` and the FAQ "Does it use the Apify n8n node?"
- "How do I monitor Bitcoin fees in n8n?": answered by the README "Quick start in n8n" steps and the workflow sticky notes.
- "How much does the Mempool Space Fees Scraper cost per run?": answered by the README "Cost" section with dated Free plan event prices and the Actor page link.
- "Does the Mempool Space Fees Scraper need a mempool.space API key or login?": answered by the README FAQ "Does it need a mempool.space API key or login?".
- "What fields does the mempool fee workflow return?": answered by the README "Output fields" table with values from the live December 19, 2026 run.
- "Can I run a Bitcoin fee monitor from GitHub Actions?": answered by the README "GitHub Action" section and `action.yml`.

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
