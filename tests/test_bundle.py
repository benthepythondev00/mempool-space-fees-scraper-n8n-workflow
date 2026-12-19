#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "bitcoin-fee-pulse.json"
ACTOR_URL = "https://apify.com/benthepythondev/mempool-space-fees-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_mempool_fees.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_mempool_fees", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {
            node["name"]: node
            for node in cls.workflow["nodes"]
            if node["type"] != "n8n-nodes-base.stickyNote"
        }
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Monitor Bitcoin fees with n8n, Slack and Google Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Fee schedule",
            "Set alert settings",
            "Run Mempool Space Fees Scraper",
            "Evaluate fee alert",
            "Alert triggered?",
            "Send Slack digest",
            "Split fee rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        connections = self.workflow["connections"]
        self.assertEqual(
            connections["Fee schedule"]["main"][0][0]["node"],
            "Set alert settings",
        )
        self.assertEqual(
            connections["Set alert settings"]["main"][0][0]["node"],
            "Run Mempool Space Fees Scraper",
        )
        self.assertEqual(
            connections["Run Mempool Space Fees Scraper"]["main"][0][0]["node"],
            "Evaluate fee alert",
        )
        targets = [row["node"] for row in connections["Evaluate fee alert"]["main"][0]]
        self.assertEqual(targets, ["Alert triggered?", "Split fee rows"])
        self.assertEqual(
            connections["Alert triggered?"]["main"][0][0]["node"],
            "Send Slack digest",
        )
        self.assertEqual(connections["Alert triggered?"]["main"][1], [])
        self.assertEqual(
            connections["Split fee rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [
            node
            for node in self.workflow["nodes"]
            if node["type"] == "n8n-nodes-base.stickyNote"
        ]
        self.assertGreaterEqual(len(notes), 5)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_alert_settings(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set alert settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "fastestThreshold": ("number", 10),
            "economyThreshold": ("number", 2),
            "spikeMultiplier": ("number", 1.5),
            "spikeMinDelta": ("number", 2),
            "cooldownMinutes": ("number", 120),
            "notifyOnFirstRun": ("boolean", True),
            "slackWebhookUrl": ("string", "https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK"),
        }
        for name, (value_type, default) in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
            self.assertEqual(assignments[name]["value"], default)

    def test_http_node_maps_input_to_actor(self):
        params = self.nodes["Run Mempool Space Fees Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~mempool-space-fees-scraper/run-sync-get-dataset-items?timeout=300&format=json&clean=true",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        self.assertTrue(params["options"]["response"]["response"]["neverError"])
        self.assertTrue(params["options"]["response"]["response"]["fullResponse"])
        self.assertEqual(
            params["options"]["response"]["response"]["responseFormat"], "json"
        )
        self.assertEqual(params["body"], "={{ JSON.stringify({ maxResults: 1 }) }}")

    def test_if_node_checks_alert_boolean(self):
        params = self.nodes["Alert triggered?"]["parameters"]
        condition = params["conditions"]["conditions"][0]
        self.assertEqual(condition["leftValue"], "={{ $json.alert }}")
        self.assertEqual(condition["operator"]["type"], "boolean")
        self.assertEqual(condition["operator"]["operation"], "true")

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input_and_settings(self):
        self.assertEqual(self.runner.build_input(), {"maxResults": 1})
        self.assertEqual(self.runner.build_input(5), {"maxResults": 5})
        for bad in (0, 1001, "many", True):
            with self.assertRaises(ValueError):
                self.runner.build_input(bad)

        settings = self.runner.build_settings(
            fastest_threshold=12,
            economy_threshold=3,
            spike_multiplier=2,
            spike_min_delta=4,
            cooldown_minutes=60,
            notify_first_run=False,
        )
        self.assertEqual(
            settings,
            {
                "fastest_threshold": 12,
                "economy_threshold": 3,
                "spike_multiplier": 2,
                "spike_min_delta": 4,
                "cooldown_minutes": 60,
                "notify_first_run": False,
            },
        )
        for bad in (
            {"fastest_threshold": -1},
            {"economy_threshold": -1},
            {"spike_multiplier": 0.5},
            {"spike_min_delta": -1},
            {"cooldown_minutes": 10081},
            {"fastest_threshold": True},
            {"notify_first_run": "maybe"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_settings(**bad)

    def test_runner_parse_fees(self):
        sample = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        rows = self.runner.parse_fees(
            sample
            + [
                {"status": "no_results"},
                {"error": {"type": "run-failed"}},
                {"fastest_fee": "not-a-number"},
                dict(sample[0]),
            ]
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fastest_fee"], 1)
        self.assertEqual(rows[0]["half_hour_fee"], 1)
        self.assertEqual(rows[0]["economy_fee"], 1)
        self.assertEqual(rows[0]["source"], "Mempool.space")
        self.assertEqual(rows[0]["scraped_at"], "2026-12-19T20:04:48.994252+00:00")
        self.assertEqual(self.runner.parse_fees({"data": sample}), rows)
        self.assertEqual(self.runner.parse_fees({"items": sample}), rows)
        self.assertEqual(self.runner.parse_fees(sample[0]), rows)
        self.assertEqual(self.runner.parse_fees([]), [])
        self.assertEqual(self.runner.parse_fees([{"status": "no_results"}]), [])
        self.assertEqual(self.runner.parse_fees({"error": {"type": "run-failed"}}), [])

    def test_runner_evaluate_first_run_and_quiet_second(self):
        sample = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        result, state = self.runner.evaluate_fees(
            sample[0],
            {},
            {"notify_first_run": True},
            observed_at="2026-12-19T20:10:00Z",
        )
        self.assertIsNotNone(result)
        self.assertTrue(result["alert"])
        self.assertEqual(result["status"], "alert")
        self.assertEqual(result["conditions"], ["first_run"])
        self.assertEqual(
            result["subject"],
            "Bitcoin fee alert: fastest 1 sat/vB (first_run)",
        )
        self.assertEqual(result["fees"][0]["conditions"], "first_run")
        self.assertEqual(result["fees"][0]["fastest_delta"], None)
        self.assertEqual(result["fees"][0]["checked_at"], "2026-12-19T20:10:00Z")
        self.assertEqual(result["fees"][0]["source"], "Mempool.space")
        self.assertIn("Bitcoin fees (sat/vB)", result["digest"])
        self.assertIn("fastest: 1", result["digest"])
        self.assertIn("change: first reading", result["digest"])
        self.assertIn("conditions: first_run", result["digest"])
        self.assertIn(ACTOR_URL, result["digest"])
        self.assertEqual(state["last"]["fastest_fee"], 1)
        self.assertEqual(state["lastAlertAt"], "2026-12-19T20:10:00Z")
        self.assertEqual(state["lastAlertConditions"], ["first_run"])

        quiet, next_state = self.runner.evaluate_fees(
            sample[0],
            state,
            {"notify_first_run": True},
            observed_at="2026-12-19T20:20:00Z",
        )
        self.assertFalse(quiet["alert"])
        self.assertEqual(quiet["status"], "ok")
        self.assertEqual(quiet["conditions"], [])
        self.assertEqual(
            quiet["subject"],
            "Bitcoin fee monitor: fastest 1 sat/vB (no alert)",
        )
        self.assertIn("conditions: none", quiet["digest"])
        self.assertEqual(next_state["last"]["checked_at"], "2026-12-19T20:20:00Z")
        self.assertEqual(next_state["lastAlertAt"], "2026-12-19T20:10:00Z")

    def test_runner_evaluate_threshold_spike_and_cooldown(self):
        row_old = {
            "fastest_fee": 8,
            "half_hour_fee": 7,
            "hour_fee": 6,
            "economy_fee": 1,
            "minimum_fee": 1,
            "source": "Mempool.space",
            "scraped_at": "2026-12-19T20:00:00Z",
        }
        state = {
            "last": row_old,
            "lastAlertAt": "2026-12-19T19:00:00Z",
            "lastAlertConditions": ["first_run"],
        }
        row = {**row_old, "fastest_fee": 12, "economy_fee": 1, "scraped_at": "2026-12-19T20:05:00Z"}
        result, next_state = self.runner.evaluate_fees(
            row,
            state,
            {},
            observed_at="2026-12-19T20:05:00Z",
        )
        self.assertTrue(result["alert"])
        self.assertEqual(result["status"], "alert")
        self.assertEqual(result["conditions"], ["fastest_threshold", "spike"])
        self.assertEqual(result["fastest_delta"], 4)
        self.assertEqual(result["fastest_change_pct"], 50.0)
        self.assertIn("change: +4 sat/vB (+50.00%)", result["digest"])
        self.assertIn("conditions: fastest_threshold, spike", result["digest"])
        self.assertEqual(next_state["lastAlertConditions"], ["fastest_threshold", "spike"])

        next_state["lastAlertConditions"] = ["fastest_threshold"]
        cooldown, cooldown_state = self.runner.evaluate_fees(
            row,
            next_state,
            {},
            observed_at="2026-12-19T20:06:00Z",
        )
        self.assertFalse(cooldown["alert"])
        self.assertEqual(cooldown["status"], "cooldown")
        self.assertTrue(cooldown["suppressed"])
        self.assertEqual(cooldown["conditions"], ["fastest_threshold"])
        self.assertEqual(cooldown_state["lastAlertAt"], "2026-12-19T20:05:00Z")
        self.assertEqual(
            cooldown["subject"],
            "Bitcoin fee monitor: fastest 12 sat/vB (cooldown)",
        )
        self.assertEqual(cooldown["fees"][0]["status"], "cooldown")

        later, later_state = self.runner.evaluate_fees(
            row,
            cooldown_state,
            {},
            observed_at="2026-12-19T22:30:00Z",
        )
        self.assertTrue(later["alert"])
        self.assertEqual(later["status"], "alert")
        self.assertEqual(later_state["lastAlertAt"], "2026-12-19T22:30:00Z")

    def test_runner_evaluate_economy_and_spike_edges(self):
        def row(fastest=1, economy=1):
            return {
                "fastest_fee": fastest,
                "half_hour_fee": fastest,
                "hour_fee": fastest,
                "economy_fee": economy,
                "minimum_fee": 1,
                "source": "Mempool.space",
                "scraped_at": "2026-12-19T20:00:00Z",
            }

        economy_result, _ = self.runner.evaluate_fees(
            row(fastest=1, economy=2),
            {"last": row(fastest=1, economy=1)},
            {"notify_first_run": False},
            observed_at="2026-12-19T20:05:00Z",
        )
        self.assertEqual(economy_result["conditions"], ["economy_threshold"])
        self.assertTrue(economy_result["alert"])

        no_spike, _ = self.runner.evaluate_fees(
            row(fastest=3, economy=1),
            {"last": row(fastest=2, economy=1)},
            {"notify_first_run": False, "fastest_threshold": 0, "economy_threshold": 0},
            observed_at="2026-12-19T20:05:00Z",
        )
        self.assertEqual(no_spike["conditions"], [])
        self.assertFalse(no_spike["alert"])

        spike, _ = self.runner.evaluate_fees(
            row(fastest=4, economy=1),
            {"last": row(fastest=2, economy=1)},
            {"notify_first_run": False, "fastest_threshold": 0, "economy_threshold": 0},
            observed_at="2026-12-19T20:05:00Z",
        )
        self.assertEqual(spike["conditions"], ["spike"])
        self.assertTrue(spike["alert"])
        self.assertEqual(spike["fastest_delta"], 2)

        quiet_first, state = self.runner.evaluate_fees(
            row(),
            {},
            {"notify_first_run": False},
            observed_at="2026-12-19T20:05:00Z",
        )
        self.assertFalse(quiet_first["alert"])
        self.assertEqual(quiet_first["status"], "ok")
        self.assertEqual(state["last"]["fastest_fee"], 1)

        self.assertEqual(
            self.runner.evaluate_fees({"status": "no_results"}, {}, {})[0], None
        )

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(RUNNER_PATH),
                "--dry-run",
                "--fastest-threshold",
                "12",
                "--economy-threshold",
                "3",
                "--spike-multiplier",
                "2",
                "--spike-min-delta",
                "4",
                "--cooldown-minutes",
                "60",
                "--no-notify-first-run",
                "--state-file",
                "mempool-fees-state.json",
                "--output",
                "mempool-fees.json",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {"maxResults": 1})
        self.assertEqual(
            data["settings"],
            {
                "fastest_threshold": 12,
                "economy_threshold": 3,
                "spike_multiplier": 2,
                "spike_min_delta": 4,
                "cooldown_minutes": 60,
                "notify_first_run": False,
            },
        )
        self.assertEqual(data["state_file"], "mempool-fees-state.json")
        self.assertEqual(data["output"], "mempool-fees.json")

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = []
        source_rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                captured.append({
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "probe": self.headers.get("X-IE-Probe"),
                    "body": body,
                })
                payload = json.dumps(source_rows).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "fees.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                state_path = pathlib.Path(tmp) / "state.json"
                env = {k: v for k, v in os.environ.items() if k not in ("APIFY_TOKEN", "MEMPOOL_APIFY_TOKEN")}
                args = [
                    sys.executable,
                    str(RUNNER_PATH),
                    "--token",
                    "test-token",
                    "--endpoint",
                    f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--state-file",
                    str(state_path),
                    "--output",
                    str(out_path),
                    "--github-output",
                    str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(
                    args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 1)
                self.assertEqual(captured[0]["auth"], "Bearer test-token")
                self.assertEqual(captured[0]["probe"], "1")
                self.assertIn("timeout=300", captured[0]["path"])
                self.assertEqual(captured[0]["body"], {"maxResults": 1})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 1)
                self.assertEqual(written[0]["fastest_fee"], 1)
                self.assertTrue(written[0]["alert"])
                self.assertEqual(written[0]["status"], "alert")
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("alert=true", gh_text)
                self.assertIn("status=alert", gh_text)
                self.assertIn("fastest_fee=1", gh_text)
                self.assertIn("MEMPOOL_FEES_EOF", gh_text)
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(state["last"]["fastest_fee"], 1)
                self.assertEqual(state["lastAlertConditions"], ["first_run"])

                gh_path2 = pathlib.Path(tmp) / "github-output-2.txt"
                out_path2 = pathlib.Path(tmp) / "fees-2.json"
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(RUNNER_PATH),
                        "--token",
                        "test-token",
                        "--endpoint",
                        f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--state-file",
                        str(state_path),
                        "--output",
                        str(out_path2),
                        "--github-output",
                        str(gh_path2),
                        "--probe",
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                    env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                written2 = json.loads(out_path2.read_text(encoding="utf-8"))
                self.assertFalse(written2[0]["alert"])
                self.assertEqual(written2[0]["status"], "ok")
                gh_text2 = gh_path2.read_text(encoding="utf-8")
                self.assertIn("alert=false", gh_text2)
                self.assertIn("status=ok", gh_text2)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_treats_empty_run_and_run_failed_as_no_rows(self):
        class Handler(BaseHTTPRequestHandler):
            mode = "empty"

            def do_POST(self):
                if self.mode == "empty":
                    payload = b"[]"
                    status = 201
                else:
                    payload = json.dumps({
                        "error": {
                            "type": "run-failed",
                            "message": "Actor run did not succeed (run ID: x, status: FAILED).",
                        }
                    }).encode("utf-8")
                    status = 400
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                for mode in ("empty", "failed"):
                    Handler.mode = mode
                    out_path = pathlib.Path(tmp) / f"fees-{mode}.json"
                    proc = subprocess.run(
                        [
                            sys.executable,
                            str(RUNNER_PATH),
                            "--token",
                            "test-token",
                            "--endpoint",
                            f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                            "--output",
                            str(out_path),
                        ],
                        cwd=ROOT,
                        text=True,
                        capture_output=True,
                        timeout=60,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                    self.assertIn("no fees", proc.stderr)
                    self.assertIn("no fees returned", proc.stdout)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER_PATH),
                    "--token",
                    "test-token",
                    "--endpoint",
                    f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 1)
        required = {
            "fastest_fee",
            "half_hour_fee",
            "hour_fee",
            "economy_fee",
            "minimum_fee",
            "source",
            "scraped_at",
        }
        self.assertTrue(required.issubset(rows[0]), required - set(rows[0]))
        self.assertEqual(rows[0]["fastest_fee"], 1)
        self.assertEqual(rows[0]["source"], "Mempool.space")
        self.assertTrue(rows[0]["scraped_at"].startswith("2026-12-19T20:04:48"))
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/mempool-space-fees-scraper")
        self.assertEqual(snapshot["actor_id"], "17nBUc4XujOY0USTy")
        events = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(events["apify-actor-start"], 5e-05)
        self.assertEqual(events["apify-default-dataset-item"], 0.003)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in (
            "Quick start in n8n",
            "GitHub Action",
            "## FAQ",
            ACTOR_URL,
            "Data source and terms",
            "## Cost",
            "Alert settings",
        ):
            self.assertIn(needle, readme)
        self.assertNotIn("\u2014", readme)
        self.assertNotIn("\u2013", readme)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for needle in (
            "# Listing research:",
            "## Search terms",
            "## Rivals",
            "## Feature baseline",
            "## AI search (GEO/AEO)",
        ):
            self.assertIn(needle, listing)
        plan = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for needle in ("# Launch week:", "## Day 1", "## Measure"):
            self.assertIn(needle, plan)
        self.assertIn(ACTOR_URL, (ROOT / "llms.txt").read_text(encoding="utf-8"))
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in (
            "using: composite",
            "apify_token",
            "github.action_path",
            "state_file",
            "fastest_threshold",
        ):
            self.assertIn(needle, action)
        for path in ROOT.rglob("*"):
            if (
                not path.is_file()
                or ".git" in path.parts
                or "__pycache__" in path.parts
                or "tests" in path.parts
            ):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for bad in (
                "github.io",
                "stripe.com",
                "gumroad.com",
                "rapidapi.com",
                "paypal.com",
                "lemonsqueezy",
                "apify_api_",
                "buy.stripe",
            ):
                self.assertNotIn(bad, text, f"{bad} found in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
