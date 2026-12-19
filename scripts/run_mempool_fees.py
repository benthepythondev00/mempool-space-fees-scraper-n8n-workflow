#!/usr/bin/env python3
"""Run the Mempool Space Fees Scraper Apify Actor and save the fee snapshot plus a digest.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~mempool-space-fees-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/mempool-space-fees-scraper"
DEFAULT_FASTEST_THRESHOLD = 10.0
DEFAULT_ECONOMY_THRESHOLD = 2.0
DEFAULT_SPIKE_MULTIPLIER = 1.5
DEFAULT_SPIKE_MIN_DELTA = 2.0
DEFAULT_COOLDOWN_MINUTES = 120
DEFAULT_NOTIFY_FIRST_RUN = True
FEE_FIELDS = ("fastest_fee", "half_hour_fee", "hour_fee", "economy_fee", "minimum_fee")


def env_number(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number, got {raw!r}") from exc


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in ("true", "1", "yes", "on"):
        return True
    if value in ("false", "0", "no", "off"):
        return False
    raise SystemExit(f"{name} must be true or false, got {raw!r}")


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_number(value: object) -> int | float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        try:
            number = float(str(value).strip())
        except (TypeError, ValueError):
            return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def format_number(value: object) -> str:
    number = parse_number(value)
    if number is None:
        return ""
    if float(number).is_integer():
        return str(int(number))
    return f"{float(number):.2f}".rstrip("0").rstrip(".")


def parse_bool(value: object, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
    if value is None:
        return default
    raise ValueError("notify_first_run must be true or false")


def build_input(max_results: object = 1) -> dict:
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {"maxResults": limit}


def build_settings(
    *,
    fastest_threshold: object = DEFAULT_FASTEST_THRESHOLD,
    economy_threshold: object = DEFAULT_ECONOMY_THRESHOLD,
    spike_multiplier: object = DEFAULT_SPIKE_MULTIPLIER,
    spike_min_delta: object = DEFAULT_SPIKE_MIN_DELTA,
    cooldown_minutes: object = DEFAULT_COOLDOWN_MINUTES,
    notify_first_run: object = DEFAULT_NOTIFY_FIRST_RUN,
) -> dict:
    def number(value: object, label: str, low: float, high: float) -> float:
        if isinstance(value, bool):
            raise ValueError(f"{label} must be a number between {low:g} and {high:g}")
        try:
            parsed = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be a number between {low:g} and {high:g}") from exc
        if not math.isfinite(parsed) or not low <= parsed <= high:
            raise ValueError(f"{label} must be between {low:g} and {high:g}")
        return int(parsed) if parsed.is_integer() else parsed

    return {
        "fastest_threshold": number(fastest_threshold, "fastest_threshold", 0, 100000),
        "economy_threshold": number(economy_threshold, "economy_threshold", 0, 100000),
        "spike_multiplier": number(spike_multiplier, "spike_multiplier", 1, 100),
        "spike_min_delta": number(spike_min_delta, "spike_min_delta", 0, 100000),
        "cooldown_minutes": int(number(cooldown_minutes, "cooldown_minutes", 0, 10080)),
        "notify_first_run": parse_bool(notify_first_run),
    }


def normalize_row(row: object) -> dict | None:
    if not isinstance(row, dict) or row.get("status") == "no_results" or row.get("error"):
        return None
    fastest = parse_number(row.get("fastest_fee"))
    if fastest is None:
        return None
    normalized = {field: parse_number(row.get(field)) for field in FEE_FIELDS}
    normalized["source"] = clean(row.get("source")) or "Mempool.space"
    normalized["scraped_at"] = clean(row.get("scraped_at"))
    return normalized


def parse_fees(response: object) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    for row in rows:
        normalized = normalize_row(row)
        if normalized is not None:
            return [normalized]
    return []


def _snapshot_last(row: dict) -> dict:
    return {
        "fastest_fee": row.get("fastest_fee"),
        "half_hour_fee": row.get("half_hour_fee"),
        "hour_fee": row.get("hour_fee"),
        "economy_fee": row.get("economy_fee"),
        "minimum_fee": row.get("minimum_fee"),
        "source": row.get("source"),
        "scraped_at": row.get("scraped_at"),
    }


def format_subject(row: dict, alert: bool, status: str) -> str:
    fastest = format_number(row.get("fastest_fee"))
    if alert:
        conditions = ", ".join(row.get("conditions") or [])
        return f"Bitcoin fee alert: fastest {fastest} sat/vB ({conditions})"
    if status == "cooldown":
        return f"Bitcoin fee monitor: fastest {fastest} sat/vB (cooldown)"
    return f"Bitcoin fee monitor: fastest {fastest} sat/vB (no alert)"


def format_digest(row: dict) -> str:
    delta = row.get("fastest_delta")
    change = "first reading"
    if delta is not None:
        sign = "+" if float(delta) >= 0 else ""
        change = f"{sign}{format_number(delta)} sat/vB"
        pct = row.get("fastest_change_pct")
        if pct is not None:
            change += f" ({float(pct):+.2f}%)"
    conditions = row.get("conditions") or []
    lines = [
        "Bitcoin fees (sat/vB)",
        f"fastest: {format_number(row.get('fastest_fee'))}",
        f"half hour: {format_number(row.get('half_hour_fee'))}",
        f"hour: {format_number(row.get('hour_fee'))}",
        f"economy: {format_number(row.get('economy_fee'))}",
        f"minimum: {format_number(row.get('minimum_fee'))}",
        f"change: {change}",
        f"conditions: {', '.join(conditions) if conditions else 'none'}",
        f"checked: {clean(row.get('checked_at'))}",
        f"source: {clean(row.get('source')) or 'Mempool.space'}",
        f"Powered by {ACTOR_URL}",
    ]
    return "\n".join(lines)


def evaluate_fees(
    row: object,
    state: object,
    settings: object,
    *,
    observed_at: str = "",
) -> tuple[dict | None, dict]:
    """Evaluate one fee snapshot against thresholds, spike rule and cooldown state."""
    current = normalize_row(row)
    if current is None:
        return None, state if isinstance(state, dict) else {}
    config = build_settings(**(settings if isinstance(settings, dict) else {}))
    previous_state = state if isinstance(state, dict) else {}
    previous = previous_state.get("last") if isinstance(previous_state.get("last"), dict) else None
    now = observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    previous_fastest = parse_number(previous.get("fastest_fee")) if previous else None
    current_fastest = current.get("fastest_fee")
    current_economy = current.get("economy_fee")
    delta: int | float | None = None
    pct: float | None = None
    if previous_fastest is not None and current_fastest is not None:
        delta = parse_number(round(float(current_fastest) - float(previous_fastest), 4))
        if previous_fastest and float(previous_fastest) > 0:
            pct = round(float(delta) / float(previous_fastest) * 100, 2)

    conditions: list[str] = []
    if previous_fastest is None and config["notify_first_run"]:
        conditions.append("first_run")
    if (
        config["fastest_threshold"] > 0
        and current_fastest is not None
        and float(current_fastest) >= float(config["fastest_threshold"])
    ):
        conditions.append("fastest_threshold")
    if (
        config["economy_threshold"] > 0
        and current_economy is not None
        and float(current_economy) >= float(config["economy_threshold"])
    ):
        conditions.append("economy_threshold")
    if (
        previous_fastest is not None
        and current_fastest is not None
        and float(previous_fastest) > 0
        and float(current_fastest) > float(previous_fastest)
        and float(current_fastest) >= float(previous_fastest) * float(config["spike_multiplier"])
        and float(current_fastest) - float(previous_fastest) >= float(config["spike_min_delta"])
    ):
        conditions.append("spike")

    last_alert_at = clean(previous_state.get("lastAlertAt"))
    last_conditions = previous_state.get("lastAlertConditions")
    if not isinstance(last_conditions, list):
        last_conditions = []
    alert = False
    suppressed = False
    if conditions:
        in_cooldown = False
        if last_alert_at and config["cooldown_minutes"] > 0:
            try:
                last_dt = datetime.fromisoformat(last_alert_at.replace("Z", "+00:00"))
                now_dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
                elapsed = (now_dt - last_dt).total_seconds() / 60
                in_cooldown = 0 <= elapsed < config["cooldown_minutes"]
            except ValueError:
                in_cooldown = False
        if in_cooldown and sorted(last_conditions) == sorted(conditions):
            suppressed = True
            status = "cooldown"
        else:
            alert = True
            status = "alert"
    else:
        status = "ok"

    next_state = {
        "last": {**_snapshot_last(current), "checked_at": now},
        "lastAlertAt": now if alert else last_alert_at,
        "lastAlertConditions": conditions if alert else last_conditions,
    }
    sheet_row = {
        "checked_at": now,
        "fastest_fee": current.get("fastest_fee"),
        "half_hour_fee": current.get("half_hour_fee"),
        "hour_fee": current.get("hour_fee"),
        "economy_fee": current.get("economy_fee"),
        "minimum_fee": current.get("minimum_fee"),
        "fastest_delta": delta,
        "fastest_change_pct": pct,
        "alert": alert,
        "status": status,
        "conditions": ", ".join(conditions),
        "source": current.get("source"),
        "scraped_at": current.get("scraped_at"),
    }
    result = {
        **sheet_row,
        "conditions": conditions,
        "suppressed": suppressed,
        "subject": format_subject({**sheet_row, "conditions": conditions}, alert, status),
        "fees": [sheet_row],
    }
    result["digest"] = format_digest(result)
    return result, next_state


def request_fees(
    endpoint: str,
    payload: dict,
    token: str,
    *,
    probe: bool = False,
    timeout: int = 300,
) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "mempool-space-fees-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            error_payload = json.loads(detail)
        except json.JSONDecodeError:
            error_payload = {}
        error = error_payload.get("error") if isinstance(error_payload, dict) else None
        if exc.code == 400 and isinstance(error, dict) and error.get("type") == "run-failed":
            print(f"Actor run returned no fees: {clean(error.get('message'))[:200]}", file=sys.stderr)
            return []
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<MEMPOOL_FEES_EOF\n{value}\nMEMPOOL_FEES_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def load_state(path: str) -> dict:
    if not path:
        return {}
    state_path = pathlib.Path(path)
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"state file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"state file {path} must contain a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Mempool Space Fees Scraper Actor and save the fee snapshot.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("MEMPOOL_APIFY_TOKEN"))
    parser.add_argument("--endpoint", default=os.environ.get("MEMPOOL_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--max-results", type=int, default=1)
    parser.add_argument(
        "--fastest-threshold",
        type=float,
        default=env_number("MEMPOOL_FASTEST_THRESHOLD", DEFAULT_FASTEST_THRESHOLD),
    )
    parser.add_argument(
        "--economy-threshold",
        type=float,
        default=env_number("MEMPOOL_ECONOMY_THRESHOLD", DEFAULT_ECONOMY_THRESHOLD),
    )
    parser.add_argument(
        "--spike-multiplier",
        type=float,
        default=env_number("MEMPOOL_SPIKE_MULTIPLIER", DEFAULT_SPIKE_MULTIPLIER),
    )
    parser.add_argument(
        "--spike-min-delta",
        type=float,
        default=env_number("MEMPOOL_SPIKE_MIN_DELTA", DEFAULT_SPIKE_MIN_DELTA),
    )
    parser.add_argument(
        "--cooldown-minutes",
        type=int,
        default=int(env_number("MEMPOOL_COOLDOWN_MINUTES", DEFAULT_COOLDOWN_MINUTES)),
    )
    parser.add_argument(
        "--notify-first-run",
        action=argparse.BooleanOptionalAction,
        default=env_bool("MEMPOOL_NOTIFY_FIRST_RUN", DEFAULT_NOTIFY_FIRST_RUN),
    )
    parser.add_argument("--state-file", default=os.environ.get("MEMPOOL_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("MEMPOOL_OUTPUT_PATH", "mempool-fees.json"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and alert settings without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(args.max_results)
        settings = build_settings(
            fastest_threshold=args.fastest_threshold,
            economy_threshold=args.economy_threshold,
            spike_multiplier=args.spike_multiplier,
            spike_min_delta=args.spike_min_delta,
            cooldown_minutes=args.cooldown_minutes,
            notify_first_run=args.notify_first_run,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps({
            "endpoint": args.endpoint,
            "input": payload,
            "settings": settings,
            "state_file": args.state_file,
            "output": args.output,
        }, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_fees(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    rows = parse_fees(response)
    if not rows:
        print("Actor returned no fees", file=sys.stderr)
        digest = "Bitcoin fee monitor: no fees returned"
        output_path = pathlib.Path(args.output)
        if output_path.parent and not output_path.parent.exists():
            output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("[]\n", encoding="utf-8")
        print(digest)
        print(f"\nSaved no fee snapshot to {output_path}")
        if args.github_output:
            write_github_output(args.github_output, {
                "alert": "false",
                "status": "no_results",
                "fastest_fee": "",
                "digest": digest,
                "output_path": str(output_path),
            })
        return 0

    state = load_state(args.state_file)
    result, next_state = evaluate_fees(rows[0], state, settings)
    if result is None:
        print("Actor returned a row without a numeric fastest_fee", file=sys.stderr)
        return 1

    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps([result["fees"][0]], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.state_file:
        state_path = pathlib.Path(args.state_file)
        if state_path.parent and not state_path.parent.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(next_state, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    print(result["digest"])
    print(f"\nSaved fee snapshot to {output_path}")
    if args.github_output:
        write_github_output(args.github_output, {
            "alert": "true" if result["alert"] else "false",
            "status": result["status"],
            "fastest_fee": format_number(result.get("fastest_fee")),
            "digest": result["digest"],
            "output_path": str(output_path),
        })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
