# Bitcoin Fee Pulse with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [Mempool Space Fees Scraper](https://apify.com/benthepythondev/mempool-space-fees-scraper) Apify Actor on a schedule, read the five recommended Bitcoin fee tiers in sat/vB, and send a Slack alert when fees cross a threshold or spike. It is built for Bitcoin traders, wallet and exchange operators, payment teams and automation builders who want a fee signal without maintaining a mempool.space API client.

The workflow calls the Actor through Apify's synchronous run endpoint and needs one Apify API token plus n8n workflow static data. It needs no database, LLM key or separate scraping code. The Actor reads the public mempool.space fee endpoint without a login or cookie. This package calls the Actor over HTTP instead of the community Apify n8n node, which has reported polling and error routing bugs ([n8n issue 46896](https://github.com/n8n-io/n8n/issues/46896), [n8n issue 28095](https://github.com/n8n-io/n8n/issues/28095)).

## What is in this repository

- `workflows/bitcoin-fee-pulse.json`: importable n8n workflow with sticky notes, a Set node for every alert setting, one synchronous Actor request, a Code node that normalizes the fee row, updates state, applies thresholds and cooldown and builds the digest, an IF node, a Slack digest, a Split Out node and a Google Sheets append.
- `action.yml` and `scripts/run_mempool_fees.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, keep the last snapshot and alert cooldown in a JSON state file, and write a JSON array with the fee snapshot plus a plain-text digest.
- `examples/real-run.json`: the real fee row returned by the live Actor on 19 December 2026 for the input `{"maxResults": 1}`.
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and current pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the committed real run and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/bitcoin-fee-pulse.json`.
3. Open **Set alert settings** and edit `fastestThreshold`, `economyThreshold`, the spike rule, `cooldownMinutes`, `notifyOnFirstRun` and `slackWebhookUrl`. The defaults alert at 10 sat/vB fastest or 2 sat/vB economy, treat a 1.5x move of at least 2 sat/vB as a spike, suppress repeat alerts for 120 minutes, send a baseline digest on the first run and leave a placeholder Slack webhook.
4. Select your Header Auth credential on **Run Mempool Space Fees Scraper**.
5. Replace the Google Sheet ID on **Append to Google Sheets** or disable that node if you only need the digest. The sheet is named `Bitcoin Fees`.
6. Click **Execute workflow** once to seed state, then activate **Fee schedule**. The default schedule runs every 10 minutes; change the interval on **Fee schedule** to match how fast you need the signal.

If the Actor returns no row or an HTTP error, the Code node returns no items and both delivery nodes are skipped. Every valid snapshot is appended to Google Sheets even when no Slack alert fires.

## Alert settings

| Setting | Default | What it does |
|---|---|---|
| `fastestThreshold` | `10` | Alert with condition `fastest_threshold` when `fastest_fee` reaches this many sat/vB. Set 0 to disable it. |
| `economyThreshold` | `2` | Alert with condition `economy_threshold` when `economy_fee` reaches this many sat/vB. Set 0 to disable it. |
| `spikeMultiplier` | `1.5` | Minimum factor over the previous `fastest_fee` for a `spike` alert, from 1 to 100. |
| `spikeMinDelta` | `2` | Minimum increase in sat/vB over the previous `fastest_fee` for a `spike` alert, from 0 to 100000. |
| `cooldownMinutes` | `120` | Minutes to suppress repeat alerts with the same conditions, from 0 to 10080. |
| `notifyOnFirstRun` | `true` | Send a baseline digest with condition `first_run` when no previous snapshot exists. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow sends the Actor this input on every run:

```json
{
  "maxResults": 1
}
```

The Actor returns one current fee snapshot, so `maxResults` above 1 adds no extra rows. Thresholds, spike rules and cooldown run locally after the Actor returns the row.

## Output fields

Each valid run becomes one fee row. The Slack digest shows the five fee tiers, the change from the previous reading, the active conditions, the check timestamp, the source and an attribution link.

| Field | Example from the live run |
|---|---|
| `fastest_fee` | `1` |
| `half_hour_fee` | `1` |
| `hour_fee` | `1` |
| `economy_fee` | `1` |
| `minimum_fee` | `1` |
| `fastest_delta` | Change in sat/vB from the previous snapshot, or empty on the first run |
| `fastest_change_pct` | Percent change from the previous snapshot, or empty on the first run |
| `alert` | `true` when conditions fired outside cooldown, otherwise `false` |
| `status` | `alert`, `ok`, `cooldown` or `no_results` |
| `conditions` | `first_run`, `fastest_threshold`, `economy_threshold`, `spike` |
| `checked_at` | Timestamp when the workflow or runner evaluated the row |
| `source` | `Mempool.space` |
| `scraped_at` | `2026-12-19T20:04:48.994252+00:00` |

## How alerts and state work

The Code node and the Python runner share the same rules:

1. Parse the fee row and ignore `no_results` markers, empty arrays, HTTP errors and rows without a numeric `fastest_fee`.
2. Compare `fastest_fee` and `economy_fee` with the configured thresholds.
3. Compare `fastest_fee` with the previous snapshot. A `spike` needs both `spikeMultiplier` and `spikeMinDelta` to pass.
4. On the first run with no previous snapshot, add `first_run` when `notifyOnFirstRun` is true.
5. If conditions fired before and the same sorted conditions are still active inside `cooldownMinutes`, mark `status` as `cooldown` and skip Slack. A different condition set alerts immediately.
6. Always update the last snapshot. Only a real alert updates `lastAlertAt` and `lastAlertConditions`.

In n8n the state lives in workflow static data under `mempoolFeesState`. In the GitHub Action it lives in a JSON state file with the same keys: `last`, `lastAlertAt` and `lastAlertConditions`. Deduplication and evaluation run after the Actor returns the row, so every scheduled run still pays Actor per-result charges.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: Bitcoin fee pulse

on:
  schedule:
    - cron: "*/10 * * * *"
  workflow_dispatch:

jobs:
  fees:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/mempool-space-fees-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          fastest_threshold: "10"
          economy_threshold: "2"
          spike_multiplier: "1.5"
          spike_min_delta: "2"
          cooldown_minutes: "120"
          notify_first_run: "true"
          state_file: mempool-fees-state.json
          output_path: mempool-fees.json
```

The Action writes the JSON array to `output_path` and exposes five outputs: `alert`, `status`, `fastest_fee`, `digest` and `output_path`. Commit the state file or cache it between workflow runs so later runs compare against the previous snapshot and apply the cooldown.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_mempool_fees.py \
  --fastest-threshold 10 \
  --economy-threshold 2 \
  --spike-multiplier 1.5 \
  --spike-min-delta 2 \
  --cooldown-minutes 120 \
  --state-file mempool-fees-state.json \
  --output mempool-fees.json
```

Add `--dry-run` to print the Actor input and alert settings without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. On 19 December 2026 the Apify Store page listed the Actor from $2.40 per 1,000 results. The active pricing events on that date were $0.00005 per run start and $0.003 per saved result on the Free plan, with lower result tiers on Bronze ($0.0027), Silver ($0.00255) and Gold ($0.0024), and lower start tiers on Bronze ($0.000045), Silver ($0.0000425) and Gold ($0.00004). One snapshot is one row, so one run costs $0.00305 in event charges on Free plus platform usage. The live 1-row run on 19 December 2026 completed in about 4 seconds and reported $0.000156 in Apify platform usage. A 10-minute schedule is 144 runs a day, about $0.44 a day in Free event charges before platform usage, so change the schedule interval if that costs more than the signal is worth. Check the [Actor page](https://apify.com/benthepythondev/mempool-space-fees-scraper) for current rates before your first paid run.

## Data source and terms

The Actor reads `https://mempool.space/api/v1/fees/recommended` and returns the five recommended fee tiers in sat/vB. The Mempool Open Source Project is distributed under the GNU Affero General Public License version 3 or later, with a separate trademark policy published at [https://mempool.space/trademark-policy](https://mempool.space/trademark-policy) and the license text at [https://github.com/mempool/mempool/blob/master/LICENSE](https://github.com/mempool/mempool/blob/master/LICENSE). The Mempool name and logos are trademarks of Mempool Holdings. This repository wraps the already-listed Apify Actor and adds no scraping code. It is an independent automation package and is not affiliated with or endorsed by Mempool Holdings. The public endpoint needs no login, and you are responsible for keeping your run cadence polite and for checking the upstream terms before high-volume commercial use.

## Compared with other options

| Option | What it offers | How this repository differs |
|---|---|---|
| [parseforge/mempool-bitcoin-scraper](https://apify.com/parseforge/mempool-bitcoin-scraper) | 2 total users, 0 monthly users on 19 December 2026; from $2.00 per 1,000 results; 5.00 stars from 1 rating with no written review text; blocks, fees, mempool summary, difficulty adjustment and address or transaction lookups up to a million records. | Ships an importable n8n workflow and GitHub Action with threshold and spike alerts, cooldown state, Slack digest and Google Sheets history. parseforge returns extra chain datasets and larger caps. |
| [zerobreak/bitcoin-mempool-fees-scraper](https://apify.com/zerobreak/bitcoin-mempool-fees-scraper) | 2 total users, 1 monthly user on 19 December 2026; from $1.99 per 1,000 results; no ratings; fees, mempool, recent blocks and address lookups with duplicate reduction. | Adds scheduled monitoring, local alert rules and two delivery paths around the $2.40 per 1,000 results Actor. zerobreak covers more chain data in its Actor. |
| [yadroo/bitcoin-mempool](https://apify.com/yadroo/bitcoin-mempool) | 2 total users, 1 monthly user on 19 December 2026; from $1.40 per 1,000 result items; no ratings; ten modes across fees, mempool, blocks, address, tx, mining, lightning and price on mainnet and testnets. | Provides ready n8n and GitHub Action delivery with fee thresholds, spike rules and cooldown. yadroo returns far more Bitcoin data modes. |
| [jedii_123/btc-mempool-pulse](https://apify.com/jedii_123/btc-mempool-pulse) | 2 total users, 1 monthly user on 19 December 2026; from $1.00 per 1,000 dataset items; no ratings; stateful KVS drift and Actor-side alerts for fee-spike, mempool-surge and hashrate-dip. | Moves alert thresholds, spike multiplier, minimum delta, cooldown, Slack and Google Sheets into an inspectable n8n workflow and GitHub Action. jedii_123 returns mempool depth and hashrate that our Actor does not. |
| [0xgollum/bitcoin-pulse](https://apify.com/0xgollum/bitcoin-pulse) | 42 total users, 7 monthly users on 19 December 2026; $2.50 per 1,000 results; no ratings; 82.9% runs succeeded; Bitcoin price, funding, open interest, long/short ratio and Fear & Greed pulse score. | Focuses on transaction fee monitoring with a portable n8n workflow and Action. 0xgollum covers market signals rather than fee tiers. |
| [n8n template search](https://api.n8n.io/api/templates/search?search=mempool) and [GitHub search](https://api.github.com/search/repositories?q=mempool+n8n) | On 19 December 2026 the n8n template search for `mempool` returned `totalWorkflows: 0`, and GitHub repository search for `mempool n8n` returned 2 repositories, neither a fee alert workflow. | Provides a ready Bitcoin fee alert workflow and GitHub Action for the `mempool-space-fees-scraper` Actor. |

## FAQ

### What does the workflow return?

One fee snapshot per valid run with `fastest_fee`, `half_hour_fee`, `hour_fee`, `economy_fee`, `minimum_fee`, `fastest_delta`, `fastest_change_pct`, `alert`, `status`, `conditions`, `checked_at`, `source` and `scraped_at`. It also builds a plain-text digest for Slack or logs.

### Does it need a mempool.space API key, login or cookie?

No. The Actor reads the public `https://mempool.space/api/v1/fees/recommended` endpoint. The only external credential is an Apify API token. Slack and Google Sheets are optional destinations. There is no database or AI provider key.

### How much does a run cost?

Apify pay-per-event pricing applies: a start event plus one result event for the snapshot row. On 19 December 2026 the Free plan rate was $0.00005 per run start and $0.003 per saved result, and the Store page listed the Actor from $2.40 per 1,000 results. One run costs about $0.00305 in event charges plus platform usage. See the [Mempool Space Fees Scraper Actor page](https://apify.com/benthepythondev/mempool-space-fees-scraper) for current prices and plan discounts.

### What triggers an alert?

Any of these conditions fires an alert: `first_run` on the first snapshot when `notifyOnFirstRun` is true, `fastest_threshold` when `fastest_fee` reaches `fastestThreshold`, `economy_threshold` when `economy_fee` reaches `economyThreshold`, or `spike` when `fastest_fee` moves up by both `spikeMultiplier` and `spikeMinDelta` versus the previous snapshot. Multiple conditions can fire together.

### How does the cooldown work?

When an alert fires, the workflow stores the time and the sorted condition list. Later runs with the same condition list inside `cooldownMinutes` are logged with status `cooldown` and the Slack alert is skipped. A new condition set alerts immediately. Setting `cooldownMinutes` to 0 disables suppression.

### What happens when the Actor returns no row or an error?

The HTTP node sets `neverError` and captures the full response. The Code node and runner ignore `no_results` markers, empty arrays and HTTP error responses. No Slack message is sent. In the Action the output file contains `[]` and the `status` output is `no_results`.

### Can I run it from GitHub Actions?

Yes. Use `benthepythondev00/mempool-space-fees-scraper-n8n-workflow@v1.0.0` with an Apify token, alert settings, a state file and an output path. The Action writes the JSON array and a plain-text digest and exposes `alert`, `status`, `fastest_fee`, `digest` and `output_path` as step outputs.

### Does it use the Apify n8n node?

No. The workflow uses n8n's built-in HTTP Request node against Apify's synchronous `run-sync-get-dataset-items` endpoint, which avoids the community Apify node's reported polling and error routing bugs in [n8n issue 46896](https://github.com/n8n-io/n8n/issues/46896) and [n8n issue 28095](https://github.com/n8n-io/n8n/issues/28095).

### Why is `maxResults` fixed at 1?

The Actor returns one current fee snapshot with five fee tiers. Asking for more rows adds no data and only keeps the input explicit. For history, let the workflow or Action append every snapshot to Google Sheets or a JSON state file.

### Which data is not included?

The Actor returns recommended fee tiers only. It does not return mempool depth, blocks, whale transfers, hashrate or address lookups. Rivals such as yadroo and parseforge cover some of those in their own Actors. This repository is a workflow and delivery layer around the existing fee Actor, not a replacement for those datasets.
