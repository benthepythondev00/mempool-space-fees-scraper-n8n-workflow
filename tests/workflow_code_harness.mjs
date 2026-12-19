import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'bitcoin-fee-pulse.json'), 'utf8')
);
const evaluateNode = workflow.nodes.find((item) => item.name === 'Evaluate fee alert');
const httpNode = workflow.nodes.find((item) => item.name === 'Run Mempool Space Fees Scraper');
assert.ok(evaluateNode, 'workflow must contain the Evaluate fee alert Code node');
assert.ok(httpNode, 'workflow must contain the Run Mempool Space Fees Scraper HTTP node');
const evaluateCode = evaluateNode.parameters.jsCode;
const sampleRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);

const settings = {
  fastestThreshold: 10,
  economyThreshold: 2,
  spikeMultiplier: 1.5,
  spikeMinDelta: 2,
  cooldownMinutes: 120,
  notifyOnFirstRun: true,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runEvaluate(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set alert settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', evaluateCode);
  return fn($input, $getWorkflowStaticData, $);
}

function sample(overrides = {}) {
  return { ...sampleRows[0], ...overrides };
}

// First run with the real committed row sends a baseline digest and seeds state.
const state = {};
let out = runEvaluate([sampleRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.alert, true);
assert.equal(out[0].json.status, 'alert');
assert.deepEqual(out[0].json.conditions, ['first_run']);
assert.equal(out[0].json.fastest_fee, 1);
assert.equal(out[0].json.half_hour_fee, 1);
assert.equal(out[0].json.source, 'Mempool.space');
assert.equal(out[0].json.scraped_at, '2026-12-19T20:04:48.994252+00:00');
assert.equal(out[0].json.subject, 'Bitcoin fee alert: fastest 1 sat/vB (first_run)');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.fees.length, 1);
assert.equal(out[0].json.fees[0].conditions, 'first_run');
assert.equal(out[0].json.fees[0].alert, true);
assert.ok(out[0].json.digest.includes('Bitcoin fees (sat/vB)'));
assert.ok(out[0].json.digest.includes('fastest: 1'));
assert.ok(out[0].json.digest.includes('change: first reading'));
assert.ok(out[0].json.digest.includes('conditions: first_run'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/mempool-space-fees-scraper'));
assert.equal(state.mempoolFeesState.last.fastest_fee, 1);
assert.ok(state.mempoolFeesState.last.checked_at);
assert.ok(state.mempoolFeesState.lastAlertAt);

// Same quiet fees on the next run produce no alert and keep the state.
out = runEvaluate([sampleRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.alert, false);
assert.equal(out[0].json.status, 'ok');
assert.deepEqual(out[0].json.conditions, []);
assert.equal(out[0].json.subject, 'Bitcoin fee monitor: fastest 1 sat/vB (no alert)');
assert.ok(out[0].json.digest.includes('conditions: none'));

// A threshold crossing alerts with both threshold and spike conditions.
state.mempoolFeesState.lastAlertAt = '2020-01-01T00:00:00.000Z';
out = runEvaluate([sample({ fastest_fee: 12, economy_fee: 1 })], state);
assert.equal(out[0].json.alert, true);
assert.equal(out[0].json.status, 'alert');
assert.deepEqual(out[0].json.conditions, ['fastest_threshold', 'spike']);
assert.equal(out[0].json.fastest_delta, 11);
assert.equal(out[0].json.fastest_change_pct, 1100);
assert.ok(out[0].json.subject.includes('fastest 12 sat/vB'));
assert.ok(out[0].json.digest.includes('change: +11 sat/vB (+1100.00%)'));
assert.ok(out[0].json.digest.includes('conditions: fastest_threshold, spike'));

// Same conditions inside the cooldown are logged as cooldown and skip Slack.
state.mempoolFeesState.lastAlertConditions = ['fastest_threshold'];
out = runEvaluate([sample({ fastest_fee: 12, economy_fee: 1 })], state);
assert.equal(out[0].json.alert, false);
assert.equal(out[0].json.status, 'cooldown');
assert.equal(out[0].json.suppressed, true);
assert.deepEqual(out[0].json.conditions, ['fastest_threshold']);
assert.equal(out[0].json.fees[0].status, 'cooldown');
assert.equal(out[0].json.fees[0].alert, false);

// A wrapped full-response item also honours cooldown.
out = runEvaluate(
  [{ statusCode: 201, headers: {}, body: [sample({ fastest_fee: 12 })] }],
  state,
  { ...settings, notifyOnFirstRun: false }
);
assert.equal(out[0].json.alert, false);
assert.equal(out[0].json.status, 'cooldown');
assert.equal(out[0].json.suppressed, true);
assert.deepEqual(out[0].json.conditions, ['fastest_threshold']);

// Economy threshold fires on its own when fastest stays low.
const economyState = {
  mempoolFeesState: { last: { fastest_fee: 1, economy_fee: 1, source: 'Mempool.space', scraped_at: '2026-12-19T00:00:00Z' } },
};
out = runEvaluate(
  [sample({ fastest_fee: 1, economy_fee: 2 })],
  economyState,
  { ...settings, notifyOnFirstRun: false }
);
assert.deepEqual(out[0].json.conditions, ['economy_threshold']);
assert.equal(out[0].json.alert, true);

// A spike needs both the multiplier and the minimum delta.
const spikeState = {
  mempoolFeesState: { last: { fastest_fee: 2, economy_fee: 1, source: 'Mempool.space', scraped_at: '2026-12-19T00:00:00Z' } },
};
out = runEvaluate([sample({ fastest_fee: 3, economy_fee: 1 })], spikeState, { ...settings, notifyOnFirstRun: false, fastestThreshold: 0, economyThreshold: 0 });
assert.deepEqual(out[0].json.conditions, []);
assert.equal(out[0].json.alert, false);
const spikeState2 = {
  mempoolFeesState: { last: { fastest_fee: 2, economy_fee: 1, source: 'Mempool.space', scraped_at: '2026-12-19T00:00:00Z' } },
};
out = runEvaluate([sample({ fastest_fee: 4, economy_fee: 1 })], spikeState2, { ...settings, notifyOnFirstRun: false, fastestThreshold: 0, economyThreshold: 0 });
assert.deepEqual(out[0].json.conditions, ['spike']);
assert.equal(out[0].json.fastest_delta, 2);

// First run can be quiet when notifyOnFirstRun is false.
const quietState = {};
out = runEvaluate(
  [{ statusCode: 201, headers: {}, body: [sample({ fastest_fee: 1, economy_fee: 1 })] }],
  quietState,
  { ...settings, notifyOnFirstRun: false }
);
assert.equal(out[0].json.alert, false);
assert.equal(out[0].json.status, 'ok');
assert.deepEqual(out[0].json.conditions, []);
assert.equal(quietState.mempoolFeesState.last.fastest_fee, 1);

// Full-response items, wrapped arrays, error objects and no_results markers are handled.
out = runEvaluate([{ statusCode: 201, headers: {}, body: [sample()] }], {});
assert.equal(out.length, 1);
out = runEvaluate([{ items: [sample()] }], {});
assert.equal(out.length, 1);
out = runEvaluate([{ data: [sample()] }], {});
assert.equal(out.length, 1);
assert.deepEqual(runEvaluate([{ status: 'no_results' }], {}), []);
assert.deepEqual(runEvaluate([{ error: { type: 'run-failed', message: 'Actor run did not succeed' } }], {}), []);
assert.deepEqual(runEvaluate([{ statusCode: 400, headers: {}, body: { error: { type: 'run-failed' } } }], {}), []);
assert.deepEqual(runEvaluate([[]], {}), []);
assert.deepEqual(runEvaluate([[{ fastest_fee: null }]], {}), []);

console.log('workflow code harness: all checks passed');
