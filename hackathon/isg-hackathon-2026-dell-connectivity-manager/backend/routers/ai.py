import os
import json
from datetime import datetime, timezone

from fastapi import APIRouter

from ai.trend_analyzer import compute_trend_stats
from ai.log_preprocessor import format_fleet_logs

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/report-insights")
def ai_report_insights(request: dict):
    range_type = request.get("range", "daily")
    if range_type not in ("daily", "monthly", "yearly"):
        range_type = "daily"

    trend_stats = compute_trend_stats(range_type)
    log_digest = format_fleet_logs()

    llm_api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("AZURE_OPENAI_API_KEY")

    if llm_api_key:
        try:
            result = _call_llm(trend_stats, log_digest, range_type, llm_api_key)
            result["source"] = "llm"
            return result
        except Exception as e:
            fallback = _generate_rule_based_insights(trend_stats, range_type)
            fallback["source"] = "rule-based"
            fallback["fallbackReason"] = str(e)
            return fallback
    else:
        result = _generate_rule_based_insights(trend_stats, range_type)
        result["source"] = "rule-based"
        return result


def _call_llm(trend_stats, log_digest, range_type, api_key):
    try:
        from openai import OpenAI

        base_url = os.environ.get("AZURE_OPENAI_ENDPOINT")
        api_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-01")
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

        if base_url:
            client = OpenAI(
                api_key=api_key,
                base_url=f"{base_url}/openai/deployments/{model}",
                default_query={"api-version": api_version},
            )
        else:
            client = OpenAI(api_key=api_key)

        stats_json = json.dumps(trend_stats["stats"], indent=2)
        anomalies_json = json.dumps(trend_stats["anomalies"], indent=2)
        correlations_json = json.dumps(trend_stats["correlations"], indent=2)

        system_prompt = (
            "You are a fleet operations analyst for a device management platform. "
            "Analyze the provided fleet trend data and log digest. "
            "Return a JSON object with exactly these 5 keys: "
            "connectivityTrend, telemetryTrend, daily, monthly, yearly. "
            "Each key maps to an object with 'summary' (string, 1-2 sentences) and "
            "'details' (array of 2-4 insight strings). "
            "Be specific, reference numbers from the data, and highlight anomalies."
        )

        user_prompt = (
            f"Time range: {range_type}\n\n"
            f"=== TREND STATISTICS ===\n{stats_json}\n\n"
            f"=== ANOMALIES DETECTED ===\n{anomalies_json}\n\n"
            f"=== CORRELATIONS ===\n{correlations_json}\n\n"
            f"=== FLEET LOG DIGEST ===\n{log_digest}\n\n"
            "Provide your analysis as JSON."
        )

        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        parsed = json.loads(content)

        expected_keys = ["connectivityTrend", "telemetryTrend", "daily", "monthly", "yearly"]
        for key in expected_keys:
            if key not in parsed:
                parsed[key] = {"summary": "No insight available.", "details": []}

        parsed["generatedAt"] = datetime.now(timezone.utc).isoformat()
        return parsed

    except ImportError:
        raise Exception("openai package not installed")


def _generate_rule_based_insights(trend_stats, range_type):
    stats = trend_stats.get("stats", {})
    anomalies = trend_stats.get("anomalies", [])
    correlations = trend_stats.get("correlations", [])

    conn_details = []
    telem_details = []

    online_s = stats.get("onlineCount", {})
    offline_s = stats.get("offlineCount", {})
    if online_s:
        conn_details.append(f"Average online devices: {online_s.get('avg', 0)}, range: {online_s.get('min', 0)}–{online_s.get('max', 0)}")
        if online_s.get("delta", 0) > 0:
            conn_details.append(f"Online count trending up by {online_s['delta']} over the period")
        elif online_s.get("delta", 0) < 0:
            conn_details.append(f"Online count trending down by {abs(online_s['delta'])} over the period")
    if offline_s:
        conn_details.append(f"Average offline devices: {offline_s.get('avg', 0)}")

    green_s = stats.get("telemetryGreen", {})
    red_s = stats.get("telemetryRed", {})
    if green_s:
        telem_details.append(f"Average healthy telemetry devices: {green_s.get('avg', 0)}")
    if red_s and red_s.get("avg", 0) > 1:
        telem_details.append(f"Average devices with no telemetry: {red_s.get('avg', 0)} — investigate agent health")

    conn_anomalies = [a for a in anomalies if a["metric"] in ("onlineCount", "offlineCount")]
    telem_anomalies = [a for a in anomalies if a["metric"] in ("telemetryGreen", "telemetryOrange", "telemetryRed")]

    for a in conn_anomalies[:2]:
        conn_details.append(f"Anomaly on {a['date']}: {a['metric']} was {a['value']} ({a['sigma']}σ {a['direction']} average)")
    for a in telem_anomalies[:2]:
        telem_details.append(f"Anomaly on {a['date']}: {a['metric']} was {a['value']} ({a['sigma']}σ {a['direction']} average)")

    for c in correlations[:2]:
        conn_details.append(f"Correlation on {c['date']}: {c['description']}")

    conn_summary = f"Fleet connectivity is {'stable' if abs(online_s.get('delta', 0)) <= 1 else 'changing'} with avg {online_s.get('avg', 0)} online devices."
    telem_summary = f"Telemetry health shows avg {green_s.get('avg', 0)} healthy devices with {red_s.get('avg', 0)} devices reporting no data."

    period_details = [f"Analysis based on {range_type} data"]
    if anomalies:
        period_details.append(f"{len(anomalies)} anomalies detected across all metrics")
    if correlations:
        period_details.append(f"{len(correlations)} connectivity-telemetry correlations found")

    return {
        "connectivityTrend": {"summary": conn_summary, "details": conn_details},
        "telemetryTrend": {"summary": telem_summary, "details": telem_details},
        "daily": {"summary": f"Daily pattern analysis for the fleet.", "details": period_details if range_type == "daily" else ["Switch to daily view for detailed analysis"]},
        "monthly": {"summary": f"Monthly trend analysis.", "details": period_details if range_type == "monthly" else ["Switch to monthly view for aggregated analysis"]},
        "yearly": {"summary": f"Yearly trend overview.", "details": period_details if range_type == "yearly" else ["Switch to yearly view for long-term trends"]},
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }
