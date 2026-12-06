import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import DBSCAN

from protocol.codebook import PEOPLE, PRIORITY

EPS_M = 150.0
WINDOW_MIN = 30.0
WALK_M_PER_MIN = 50.0
SEVERITY_WEIGHT = [3.0, 1.5, 1.0]
TEAMS_PATH = Path(__file__).resolve().parent / "teams.json"
METRES_PER_DEGREE = 111_320.0


def to_metres(lat, lon, lat0, lon0):
    return ((lon - lon0) * METRES_PER_DEGREE * math.cos(math.radians(lat0)), (lat - lat0) * METRES_PER_DEGREE)


def cluster(messages: list[dict]) -> list[dict]:
    if not messages:
        return []
    lat0, lon0 = messages[0]["lat"], messages[0]["lon"]
    points = [(*to_metres(m["lat"], m["lon"], lat0, lon0), m["received_at"] / 60 * EPS_M / WINDOW_MIN)
              for m in messages]
    labels = DBSCAN(eps=EPS_M, min_samples=1).fit(np.array(points)).labels_
    incidents = []
    for label in sorted(set(labels)):
        members = [m for m, lab in zip(messages, labels) if lab == label]
        worst = min(m["priority"] for m in members)
        weight = SEVERITY_WEIGHT[worst] * math.sqrt(len(members))
        incidents.append({
            "id": len(incidents),
            "lat": sum(m["lat"] for m in members) / len(members),
            "lon": sum(m["lon"] for m in members) / len(members),
            "priority": worst,
            "priority_label": PRIORITY[worst],
            "reports": len(members),
            "people": [PEOPLE[m["people"]] for m in members],
            "devices": sorted({m["device"] for m in members}),
            "weight": round(weight, 2),
        })
    incidents.sort(key=lambda i: (i["priority"], -i["reports"]))
    for k, inc in enumerate(incidents):
        inc["id"] = k
    return incidents


def travel_minutes(team: dict, incident: dict) -> float:
    x, y = to_metres(incident["lat"], incident["lon"], team["lat"], team["lon"])
    return math.hypot(x, y) / WALK_M_PER_MIN


def assign(incidents: list[dict], teams: list[dict]) -> list[dict]:
    if not incidents or not teams:
        return []
    cost = np.array([[travel_minutes(t, i) / i["weight"] for i in incidents] for t in teams])
    rows, cols = linear_sum_assignment(cost)
    return [{"team": teams[r]["name"], "incident": incidents[c]["id"],
             "priority_label": incidents[c]["priority_label"],
             "minutes": round(travel_minutes(teams[r], incidents[c]), 1),
             "cost": round(float(cost[r, c]), 2)}
            for r, c in sorted(zip(rows, cols), key=lambda rc: incidents[rc[1]]["id"])]


def load_teams() -> list[dict]:
    return json.loads(TEAMS_PATH.read_text(encoding="utf-8"))
