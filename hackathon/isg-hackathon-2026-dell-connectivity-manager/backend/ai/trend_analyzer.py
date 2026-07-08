import math


METRIC_KEYS = ["onlineCount", "offlineCount", "telemetryGreen", "telemetryOrange", "telemetryRed"]


def compute_trend_stats(range_type="daily"):
    from routers.reports import get_trend_data
    data = get_trend_data(range=range_type)

    if not data:
        return {"stats": {}, "anomalies": [], "correlations": []}

    stats = {}
    for key in METRIC_KEYS:
        values = [d[key] for d in data]
        stats[key] = _compute_stats(key, values, data)

    anomalies = _detect_anomalies(data, stats)
    correlations = _detect_correlations(data)

    return {
        "stats": stats,
        "anomalies": anomalies,
        "correlations": correlations,
    }


def _compute_stats(key, values, data):
    n = len(values)
    if n == 0:
        return {"avg": 0, "min": 0, "max": 0, "delta": 0, "stddev": 0}

    avg = sum(values) / n
    min_val = min(values)
    max_val = max(values)
    delta = values[-1] - values[0]

    variance = sum((v - avg) ** 2 for v in values) / n
    stddev = math.sqrt(variance)

    min_date = data[values.index(min_val)]["date"]
    max_date = data[values.index(max_val)]["date"]

    return {
        "avg": round(avg, 2),
        "min": min_val,
        "minDate": min_date,
        "max": max_val,
        "maxDate": max_date,
        "delta": round(delta, 2),
        "stddev": round(stddev, 2),
        "latest": values[-1],
    }


def _detect_anomalies(data, stats):
    anomalies = []
    for key in METRIC_KEYS:
        s = stats[key]
        avg = s["avg"]
        stddev = s["stddev"]
        if stddev == 0:
            continue
        for entry in data:
            value = entry[key]
            deviation = abs(value - avg)
            if deviation > 2 * stddev:
                sigma = round(deviation / stddev, 1)
                direction = "above" if value > avg else "below"
                anomalies.append({
                    "date": entry["date"],
                    "metric": key,
                    "value": value,
                    "avg": round(avg, 2),
                    "sigma": sigma,
                    "direction": direction,
                })
    return anomalies


def _detect_correlations(data):
    correlations = []
    if len(data) < 3:
        return correlations

    for i in range(1, len(data)):
        prev = data[i - 1]
        curr = data[i]

        offline_change = curr["offlineCount"] - prev["offlineCount"]
        red_change = curr["telemetryRed"] - prev["telemetryRed"]

        if offline_change >= 2 and red_change >= 2:
            correlations.append({
                "date": curr["date"],
                "type": "connectivity_telemetry_drop",
                "description": f"Connectivity and telemetry degraded together: offline +{offline_change}, telemetry red +{red_change}",
            })

        online_change = curr["onlineCount"] - prev["onlineCount"]
        green_change = curr["telemetryGreen"] - prev["telemetryGreen"]

        if online_change >= 2 and green_change >= 2:
            correlations.append({
                "date": curr["date"],
                "type": "connectivity_telemetry_recovery",
                "description": f"Connectivity and telemetry recovered together: online +{online_change}, telemetry green +{green_change}",
            })

    return correlations
