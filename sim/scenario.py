import math
import random
import statistics

from protocol.codebook import CANNOT_MOVE, INJURY
from sim import lora
from sim.network import INF, Sim

PRIORITY_MIX = (0.3, 0.4, 0.3)
TARGET_DEGREE = 9.0


def field(n: int, seed: int, sf: int = 10, degree: float = TARGET_DEGREE):
    rng = random.Random(seed * 7919 + n)
    reach = lora.max_range_m(sf)
    side = math.sqrt(n * math.pi * reach**2 / degree)
    for _ in range(500):
        positions = [(side / 2, side / 2)] + [(rng.uniform(0, side), rng.uniform(0, side)) for _ in range(n - 1)]
        if connected(positions, sf):
            return positions
    raise RuntimeError("could not place a connected network")


def connected(positions, sf) -> bool:
    reach = lora.max_range_m(sf)
    seen, frontier = {0}, [0]
    while frontier:
        a = frontier.pop()
        for b in range(len(positions)):
            if b not in seen and math.dist(positions[a], positions[b]) <= reach:
                seen.add(b)
                frontier.append(b)
    return len(seen) == len(positions)


def random_report(rng, priority: int) -> dict:
    injury = rng.choice([code for code, (_, base) in enumerate(INJURY) if base == priority])
    mobility = rng.choice([m for m in range(4) if m != CANNOT_MOVE])
    return {"priority": priority, "injury": injury, "mobility": mobility, "people": rng.randrange(8),
            "hazard": rng.randrange(8), "needs": rng.randrange(8)}


def add_traffic(sim: Sim, reports_per_node: int, window_s: float, seed: int, start_s: float = 60.0,
                mix=PRIORITY_MIX, nodes=None):
    rng = random.Random(seed)
    nodes = nodes if nodes is not None else range(1, len(sim.nodes))
    for nid in nodes:
        for seq in range(reports_per_node):
            priority = rng.choices(range(3), weights=mix)[0]
            msg = {**random_report(rng, priority), "seq": seq}
            sim.at(start_s + rng.uniform(0, window_s), sim.originate, nid, msg)


def build(n: int, seed: int, reports_per_node: int, window_s: float, **sim_args) -> Sim:
    sim = Sim(field(n, seed, sim_args.get("sf", 10)), seed=seed, **sim_args)
    add_traffic(sim, reports_per_node, window_s, seed)
    return sim


def percentile(values, q):
    if not values:
        return float("nan")
    values = sorted(values)
    k = (len(values) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def summary(sim: Sim) -> dict:
    hops_from_gw = sim.hop_distance()
    out = {"created": len(sim.created), "delivered": len(sim.delivered)}
    out["delivery_ratio"] = out["delivered"] / max(1, out["created"])
    for p, name in enumerate(["RED", "YELLOW", "GREEN"]):
        keys = [k for k, (_, pr, _) in sim.created.items() if pr == p]
        lat = [sim.delivered[k][0] - sim.created[k][0] for k in keys if k in sim.delivered]
        out[f"{name}_n"] = len(keys)
        out[f"{name}_delivery"] = len(lat) / max(1, len(keys))
        out[f"{name}_p50_s"] = percentile(lat, 0.5)
        out[f"{name}_p95_s"] = percentile(lat, 0.95)
        out[f"{name}_mean_s"] = statistics.fmean(lat) if lat else float("nan")
    by_hops = {}
    for k, (_, _, origin) in sim.created.items():
        h = hops_from_gw[origin]
        if h == INF:
            continue
        got, total = by_hops.get(h, (0, 0))
        by_hops[h] = (got + (k in sim.delivered), total + 1)
    out["delivery_by_hops"] = {h: got / total for h, (got, total) in sorted(by_hops.items())}
    out["count_by_hops"] = {h: total for h, (_, total) in sorted(by_hops.items())}
    out["max_hops"] = max((h for h in hops_from_gw if h != INF), default=0)
    out["tx"] = dict(sim.tx_count)
    out["airtime_s"] = {k: round(v, 2) for k, v in sim.airtime_by_kind.items()}
    out["collisions"] = sim.collisions
    out["duplicates"] = sim.duplicates
    out["link_failures"] = sim.link_failures
    out["dropped"] = len(sim.dropped)
    out["worst_duty"] = sim.worst_duty()
    return out
