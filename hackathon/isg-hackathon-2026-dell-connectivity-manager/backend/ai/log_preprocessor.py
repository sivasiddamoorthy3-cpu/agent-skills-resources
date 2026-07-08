import re
from datetime import datetime, timezone
from collections import defaultdict

from database import get_all_logs, get_all_telemetry, get_all_connectivity


def format_fleet_logs():
    all_logs = get_all_logs()
    all_telemetry = get_all_telemetry()
    all_connectivity = get_all_connectivity()

    telemetry_map = {t["deviceId"]: t for t in all_telemetry}
    connectivity_map = {c["deviceId"]: c for c in all_connectivity}

    unhealthy_blocks = []
    healthy_ids = []
    unknown_ids = []

    for device_log in all_logs:
        device_id = device_log["deviceId"]
        logs = device_log.get("logs", [])

        if not logs:
            unknown_ids.append(device_id)
            continue

        errors = [l for l in logs if l["level"] == "ERROR"]
        warnings = [l for l in logs if l["level"] == "WARN"]

        if not errors and not warnings:
            healthy_ids.append(device_id)
            continue

        conn = connectivity_map.get(device_id, {})
        telem = telemetry_map.get(device_id)
        block = _format_device_block(device_id, logs, errors, warnings, conn, telem)
        unhealthy_blocks.append(block)

    lines = ["=== FLEET LOG DIGEST (last 24h) ===", ""]

    for block in unhealthy_blocks:
        lines.append(block)
        lines.append("")

    if healthy_ids:
        ids_str = ",".join(d.replace("DCM-", "") for d in healthy_ids)
        lines.append(f"HEALTHY DEVICES ({len(healthy_ids)}): DCM-{ids_str} — no errors")

    for uid in unknown_ids:
        lines.append(f"{uid}: UNKNOWN — no log data")

    return "\n".join(lines)


def _format_device_block(device_id, logs, errors, warnings, conn, telem):
    status = conn.get("status", "OFFLINE")
    header_detail = _build_header_detail(status, conn)
    lines = [f"DEVICE {device_id} [{header_detail}]"]

    if errors:
        deduped = _deduplicate_messages(errors)
        lines.append(f"  ERRORS ({len(errors)}, {len(deduped)} pattern{'s' if len(deduped) != 1 else ''}):")
        for entry in deduped:
            lines.append(f"    {entry}")

    if warnings:
        sorted_warnings = sorted(warnings, key=lambda x: x["timestamp"])
        lines.append(f"  WARNINGS ({len(warnings)}):")
        for w in sorted_warnings:
            ts_short = _short_time(w["timestamp"])
            lines.append(f"    {ts_short} {w['message']}")

    telem_line = _format_telemetry_inline(telem)
    if telem_line:
        lines.append(f"  {telem_line}")

    return "\n".join(lines)


def _build_header_detail(status, conn):
    if status == "OFFLINE":
        last_seen = conn.get("lastSeen", "unknown")
        return f"OFFLINE | last seen {last_seen}"
    elif status == "ONLINE":
        uptime = conn.get("uptimeHours", 0)
        return f"ONLINE | uptime:{uptime}h"
    return f"{status}"


def _deduplicate_messages(log_entries):
    sorted_entries = sorted(log_entries, key=lambda x: x["timestamp"])
    pattern_map = defaultdict(list)
    for entry in sorted_entries:
        pattern = _normalize_message(entry["message"])
        pattern_map[pattern].append(entry)

    result = []
    for pattern, entries in pattern_map.items():
        timestamps = [_short_time(e["timestamp"]) for e in entries]
        count = len(entries)
        msg = entries[0]["message"]
        if len(msg) > 80:
            msg = msg[:77] + "..."

        if count > 1:
            ts_str = ",".join(timestamps)
            freq = _compute_frequency(entries)
            freq_str = f" {freq}" if freq else ""
            result.append(f"[×{count}] \"{msg}\" ({ts_str}{freq_str})")
        else:
            result.append(f"[×1] \"{msg}\" ({timestamps[0]})")

    return result


def _normalize_message(message):
    normalized = re.sub(r'\d+\.?\d*', 'N', message)
    normalized = re.sub(r'[0-9a-f]{8,}', 'ID', normalized)
    return normalized[:80]


def _compute_frequency(entries):
    if len(entries) < 2:
        return None
    timestamps = []
    for e in entries:
        ts = datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00"))
        timestamps.append(ts)
    timestamps.sort()
    deltas = [(timestamps[i+1] - timestamps[i]).total_seconds() for i in range(len(timestamps)-1)]
    avg_delta = sum(deltas) / len(deltas)
    max_delta = max(deltas)
    min_delta = min(deltas)
    if max_delta - min_delta < avg_delta * 0.5:
        minutes = round(avg_delta / 60)
        if minutes > 0:
            return f"~every {minutes}min"
    return None


def _short_time(timestamp_str):
    try:
        ts = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        return ts.strftime("%H:%M")
    except (ValueError, AttributeError):
        return timestamp_str


def _format_telemetry_inline(telem):
    if not telem or not telem.get("metrics"):
        return "TELEMETRY: NONE"

    tel_status = telem.get("telemetryStatus", "RED")
    state_metric = next((m for m in telem["metrics"] if m["metric"] == "telemetry_state"), None)

    if not state_metric or not state_metric.get("values"):
        return f"TELEMETRY: {tel_status} (no data)"

    values = state_metric["values"]
    if not values:
        return f"TELEMETRY: {tel_status} (no data)"
    latest = values[-1]
    if isinstance(latest, dict):
        latency = latest.get("latencyMinutes", "?")
        msgs = latest.get("messageCount", "?")
        state = latest.get("state", tel_status)
        return f"TELEMETRY: {state} (latency:{latency}min, msgs:{msgs}, {len(values)} samples)"
    return f"TELEMETRY: {tel_status} (latest: {latest}, {len(values)} samples)"
