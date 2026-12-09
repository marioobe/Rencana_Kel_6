SNAPSHOT_COLUMNS = (
    ("cpm_duration", "cpm_duration"),
    ("optimistic_a", "optimistic_a"),
    ("most_likely_m", "most_likely_m"),
    ("pessimistic_b", "pessimistic_b"),
)


def effective_activities(activities, overrides):
    """Apply scenario overrides to copies; the input baseline is never modified."""
    result = []
    for activity in activities:
        item = dict(activity)
        override = overrides.get(str(activity["id"]), {})
        for field, override_field in (
            ("cpm_duration", "cpm_duration_override"),
            ("optimistic_a", "a_override"),
            ("most_likely_m", "m_override"),
            ("pessimistic_b", "b_override"),
        ):
            value = override.get(override_field)
            if value is not None:
                item[field] = value
        result.append(item)
    return result


def snapshot_activities(activities, snapshots):
    """Apply frozen scenario snapshots to copies of the current activities.

    Only durations and PERT estimates are frozen. Names, order and predecessors
    still follow the project structure so a renamed activity keeps its label.
    Activities added after the scenario was saved keep their baseline values.
    """
    result = []
    for activity in activities:
        item = dict(activity)
        snapshot = snapshots.get(activity["id"])
        if snapshot:
            for field, _column in SNAPSHOT_COLUMNS:
                item[field] = snapshot[field]
        result.append(item)
    return result


def compare_results(baseline, scenario):
    base_t = baseline["timings"]
    scenario_t = scenario["timings"]
    keys = [key for key in base_t if key in scenario_t]
    base_critical = set(baseline["critical_activities"])
    scenario_critical = set(scenario["critical_activities"])
    base_paths = {tuple(path) for path in baseline.get("critical_paths", [])}
    scenario_paths = {tuple(path) for path in scenario.get("critical_paths", [])}
    activities = [
        {
            "id": key,
            "es_delta": scenario_t[key]["es"] - base_t[key]["es"],
            "ef_delta": scenario_t[key]["ef"] - base_t[key]["ef"],
            "ls_delta": scenario_t[key]["ls"] - base_t[key]["ls"],
            "lf_delta": scenario_t[key]["lf"] - base_t[key]["lf"],
            "slack_delta": scenario_t[key]["slack"] - base_t[key]["slack"],
            "became_critical": key in scenario_critical - base_critical,
            "stopped_critical": key in base_critical - scenario_critical,
        }
        for key in keys
    ]
    return {
        "duration_delta": scenario["duration"] - baseline["duration"],
        "activities": activities,
        "activity_sets_differ": set(base_t) != set(scenario_t),
        "missing_in_baseline": sorted(set(scenario_t) - set(base_t)),
        "missing_in_scenario": sorted(set(base_t) - set(scenario_t)),
        "became_critical": sorted(scenario_critical - base_critical),
        "stopped_critical": sorted(base_critical - scenario_critical),
        "critical_count_delta": len(scenario_critical) - len(base_critical),
        "critical_paths_changed": base_paths != scenario_paths,
        "critical_paths_added": [list(path) for path in scenario_paths - base_paths],
        "critical_paths_removed": [list(path) for path in base_paths - scenario_paths],
        "most_influential": max(
            activities, key=lambda item: abs(item["slack_delta"]), default=None
        ),
    }
