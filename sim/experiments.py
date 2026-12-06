import json
import math
import random
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from protocol.frame import FRAME_BYTES
from sim import lora
from sim.network import HEADER_BYTES, Sim
from sim.scenario import add_traffic, build, field, percentile, random_report, summary

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
SIZES = [10, 25, 50, 100, 200]
SEEDS = [1, 2, 3]
PRIORITY_NAMES = ["RED", "YELLOW", "GREEN"]
TRIAGE_COLORS = {"RED": "#dc3c3d", "YELLOW": "#d28e05", "GREEN": "#008a17"}
TRIAGE_MARKERS = {"RED": "o", "YELLOW": "s", "GREEN": "^"}
SERIES = ["#257de0", "#f47230", "#00b894"]
MIN_REPORTS_PER_BAR = 10
LOCATION_AND_ID_TEXT_BYTES = 28
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"

PUBLISHED_AIRTIME = [
    ("SF7, 23 B", 7, 23, 61.7, "The Things Network airtime calculator"),
    ("SF7, 10 B", 7, 10, 41.0, "Mobilefish LoRa tutorial (Semtech formula)"),
    ("SF12, 10 B", 12, 10, 991.0, "Mobilefish LoRa tutorial (Semtech formula)"),
]


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, color=INK, fontsize=12, loc="left")
    ax.set_xlabel(xlabel, color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")
    ax.tick_params(colors=MUTED)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(RESULTS / name, dpi=160)
    plt.close(fig)


def free_text_bytes() -> int:
    path = RESULTS / "nlp_metrics.json"
    if path.exists():
        return int(json.loads(path.read_text(encoding="utf-8"))["median_text_bytes"])
    return 105


def gate2_airtime() -> list[dict]:
    rows = []
    for label, sf, size, published, source in PUBLISHED_AIRTIME:
        ours = lora.airtime(size, sf) * 1000
        rows.append({"case": label, "published_ms": published, "ours_ms": round(ours, 1),
                     "error_pct": round(abs(ours - published) / published * 100, 2), "source": source})
    return rows


def aloha_run(load_g: float, capture: bool, seed: int = 1, n: int = 60, packets: int = 2500) -> float:
    rng = random.Random(seed)
    positions = [(0.0, 0.0)] + [(rng.uniform(-80, 80), rng.uniform(-80, 80)) for _ in range(n - 1)]
    sim = Sim(positions, seed=seed, ack=False, lbt=False, capture=capture, fading_db=0.0, duty=1.0,
              routing=False)
    t_air = lora.airtime(HEADER_BYTES + FRAME_BYTES, sim.sf)
    rate = load_g / t_air
    t, count = 0.0, 0
    seqs = [0] * n
    while count < packets:
        t += rng.expovariate(rate)
        nid = rng.randrange(1, n)
        msg = {**random_report(rng, 1), "seq": seqs[nid] % 256}
        seqs[nid] += 1
        sim.at(t, sim.originate, nid, msg)
        count += 1
    sim.run(t + 10)
    return len(sim.delivered) / max(1, len(sim.created))


def gate2_aloha() -> list[dict]:
    rows = []
    for g in [0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0]:
        rows.append({"G": g, "theory": round(math.exp(-2 * g), 4),
                     "sim_no_capture": round(statistics.fmean(aloha_run(g, False, s) for s in SEEDS), 4),
                     "sim_capture": round(statistics.fmean(aloha_run(g, True, s) for s in SEEDS), 4)})
    return rows


def run(n, seed, reports, window, horizon, **kw) -> dict:
    sim = build(n, seed, reports, window, **kw)
    sim.run(horizon)
    out = summary(sim)
    out["n"], out["seed"] = n, seed
    out["vanished"] = vanished(sim)
    return out


def vanished(sim) -> int:
    dropped = {k for k, _ in sim.dropped}
    held = {it[2] for nd in sim.nodes for it in nd.queue} | {nd.waiting[1] for nd in sim.nodes if nd.waiting}
    return sum(1 for k in sim.created if k not in sim.delivered and k not in dropped and k not in held)


def scale() -> list[dict]:
    return [run(n, s, reports=1, window=3600, horizon=3 * 3600) for n in SIZES for s in SEEDS]


def mean_of(rows, key):
    values = [r[key] for r in rows if not math.isnan(r[key])]
    return statistics.fmean(values) if values else float("nan")


def priority_vs_fifo() -> dict:
    out = {}
    for mode, prio in (("priority", True), ("fifo", False)):
        out[mode] = [run(100, s, reports=3, window=1800, horizon=4 * 3600, priority=prio) for s in SEEDS]
    return out


def ablation(text_bytes: int) -> dict:
    variants = {
        "free text + FIFO": {"priority": False, "payload_bytes": text_bytes},
        "16-byte frame + FIFO": {"priority": False},
        "16-byte frame + priority": {"priority": True},
    }
    return {name: [run(100, s, reports=3, window=1800, horizon=4 * 3600, **kw) for s in SEEDS]
            for name, kw in variants.items()}


def resilience() -> dict:
    rows = {"no failures": [], "10 busiest relays fail at 20 min": []}
    for seed in SEEDS:
        for label, kill in (("no failures", False), ("10 busiest relays fail at 20 min", True)):
            sim = build(100, seed, 1, 3600)
            if kill:
                sim.run(1200)
                children = {}
                for node in sim.nodes[1:]:
                    if node.parent:
                        children[node.parent] = children.get(node.parent, 0) + 1
                for nid, _ in sorted(children.items(), key=lambda kv: -kv[1])[:10]:
                    sim.nodes[nid].fail()
            sim.run(3 * 3600)
            out = summary(sim)
            out["seed"] = seed
            rows[label].append(out)
    return rows


def store_carry_forward(seed: int = 3) -> dict:
    positions = field(40, seed)
    probe = Sim(positions, seed=seed)
    hops = probe.hop_distance()
    victim = max(range(1, len(positions)), key=lambda i: (hops[i], i))
    cut = [b for b in probe.neighbours[victim] if b != 0]
    sim = Sim(positions, seed=seed, offline=cut)
    sim.at(60, sim.originate, victim, {**random_report(random.Random(seed), 0), "seq": 0})
    for nid in cut:
        sim.at(1800, sim.nodes[nid].boot)
    sim.run(3 * 3600)
    key = (victim % 1024, 0)
    delivered = sim.delivered.get(key)
    return {"victim": victim, "relays_offline_until_s": 1800, "created_s": 60,
            "delivered_s": round(delivered[0], 1) if delivered else None,
            "hops": delivered[1] if delivered else None, "contacts": sim.contacts}


def plot_aloha(rows):
    fig, ax = plt.subplots(figsize=(6.4, 4))
    g = [r["G"] for r in rows]
    ax.plot(g, [r["theory"] for r in rows], color=MUTED, linewidth=2, linestyle="--", label="Pure ALOHA theory e^(-2G)")
    ax.plot(g, [r["sim_no_capture"] for r in rows], color=SERIES[0], linewidth=2, marker="o", markersize=6,
            label="Simulator, no capture")
    ax.plot(g, [r["sim_capture"] for r in rows], color=SERIES[1], linewidth=2, marker="s", markersize=6,
            label="Simulator, 6 dB capture")
    style(ax, "Gate 2: single-hop delivery vs offered load", "Offered load G (Erlang)", "Delivered fraction")
    ax.set_ylim(0, 1.02)
    ax.legend(frameon=False, labelcolor=INK)
    save(fig, "gate2_aloha.png")


def plot_scale(rows):
    fig, ax = plt.subplots(figsize=(6.4, 4))
    for name in PRIORITY_NAMES:
        ys = [statistics.fmean(r[f"{name}_delivery"] for r in rows if r["n"] == n) * 100 for n in SIZES]
        ax.plot(SIZES, ys, color=TRIAGE_COLORS[name], marker=TRIAGE_MARKERS[name], markersize=6, linewidth=2,
                label=name)
    style(ax, "Delivery ratio vs network size (1 report/node/hour)", "Nodes", "Delivered within 3 h (%)")
    ax.set_xscale("log")
    ax.set_xticks(SIZES, [str(s) for s in SIZES])
    ax.set_ylim(0, 105)
    ax.legend(frameon=False, labelcolor=INK)
    save(fig, "scale_delivery.png")

    fig, ax = plt.subplots(figsize=(6.4, 4))
    for name in PRIORITY_NAMES:
        ys = [mean_of([r for r in rows if r["n"] == n], f"{name}_p50_s") for n in SIZES]
        ax.plot(SIZES, ys, color=TRIAGE_COLORS[name], marker=TRIAGE_MARKERS[name], markersize=6, linewidth=2,
                label=name)
    style(ax, "Median end-to-end latency vs network size", "Nodes", "Median latency (s)")
    ax.set_xscale("log")
    ax.set_xticks(SIZES, [str(s) for s in SIZES])
    ax.legend(frameon=False, labelcolor=INK)
    save(fig, "scale_latency.png")

    by_hops = {}
    for r in rows:
        for h, ratio in r["delivery_by_hops"].items():
            count = r["count_by_hops"][h]
            got, total = by_hops.get(h, (0.0, 0))
            by_hops[h] = (got + ratio * count, total + count)
    hops = [h for h in sorted(by_hops) if by_hops[h][1] >= MIN_REPORTS_PER_BAR]
    fig, ax = plt.subplots(figsize=(6.4, 4))
    bars = ax.bar([str(h) for h in hops], [by_hops[h][0] / by_hops[h][1] * 100 for h in hops], color=SERIES[0],
                  width=0.6)
    ax.bar_label(bars, labels=[f"n={by_hops[h][1]}" for h in hops], color=MUTED, fontsize=7, padding=2)
    ax.axhline(90, color=MUTED, linestyle="--", linewidth=1.5, label="90% target")
    ax.legend(frameon=False, labelcolor=INK, loc="lower right")
    style(ax, "Delivery by distance from the gateway (all sizes)", "Hops from gateway (shortest path)",
          "Delivered (%)")
    ax.set_ylim(0, 105)
    save(fig, "delivery_by_hops.png")
    return {h: {"delivered": round(by_hops[h][0] / by_hops[h][1], 4), "reports": by_hops[h][1]}
            for h in sorted(by_hops)}


def plot_priority(result):
    fig, ax = plt.subplots(figsize=(6.4, 4))
    width = 0.38
    xs = range(len(PRIORITY_NAMES))
    for k, (mode, color) in enumerate((("fifo", SERIES[1]), ("priority", SERIES[0]))):
        ys = [mean_of(result[mode], f"{name}_p50_s") / 60 for name in PRIORITY_NAMES]
        bars = ax.bar([x + (k - 0.5) * width for x in xs], ys, width=width - 0.03, color=color,
                      label="Priority queue" if mode == "priority" else "First-in first-out")
        ax.bar_label(bars, fmt="%.0f", color=INK, fontsize=8, padding=2)
    ax.set_xticks(list(xs), PRIORITY_NAMES)
    style(ax, "Median latency under congestion (100 nodes, 3 reports each)", "Triage class",
          "Median latency (min)")
    ax.legend(frameon=False, labelcolor=INK)
    save(fig, "priority_vs_fifo.png")


def plot_ablation(result):
    names = list(result)
    fig, ax = plt.subplots(figsize=(6.8, 4))
    red = [mean_of(result[n], "RED_p50_s") / 60 for n in names]
    bars = ax.bar(names, red, color=SERIES[:3], width=0.6)
    ax.bar_label(bars, fmt="%.0f min", color=INK, fontsize=9, padding=2)
    style(ax, "Ablation: median RED latency under congestion", "", "Median RED latency (min)")
    save(fig, "ablation_red_latency.png")


def agg(rows, key):
    return round(mean_of(rows, key), 4)


def main():
    RESULTS.mkdir(exist_ok=True)
    text_bytes = free_text_bytes()
    results = {"free_text_bytes": text_bytes,
               "airtime_frame_ms": round(lora.airtime(HEADER_BYTES + FRAME_BYTES) * 1000, 1),
               "airtime_free_text_ms": round(lora.airtime(HEADER_BYTES + text_bytes) * 1000, 1)}
    results["airtime_reduction"] = round(results["airtime_free_text_ms"] / results["airtime_frame_ms"], 2)
    with_location = HEADER_BYTES + text_bytes + LOCATION_AND_ID_TEXT_BYTES
    results["airtime_free_text_with_location_ms"] = round(lora.airtime(with_location) * 1000, 1)
    results["airtime_reduction_with_location"] = round(lora.airtime(with_location) / lora.airtime(
        HEADER_BYTES + FRAME_BYTES), 2)
    results["airtime_reduction_vs_200B"] = round(lora.airtime(HEADER_BYTES + 200) / lora.airtime(
        HEADER_BYTES + FRAME_BYTES), 2)
    results["gate2_airtime"] = gate2_airtime()
    aloha = gate2_aloha()
    results["gate2_aloha"] = aloha
    results["gate2_aloha_max_abs_error"] = round(max(abs(r["theory"] - r["sim_no_capture"]) for r in aloha), 4)
    plot_aloha(aloha)

    rows = scale()
    results["scale"] = [{k: r[k] for k in ("n", "seed", "delivery_ratio", "RED_delivery", "YELLOW_delivery",
                                           "GREEN_delivery", "RED_p50_s", "GREEN_p50_s", "RED_p95_s", "max_hops",
                                           "worst_duty", "vanished", "dropped", "tx", "airtime_s")}
                        for r in rows]
    results["scale_summary"] = {n: {"delivery": agg([r for r in rows if r["n"] == n], "delivery_ratio"),
                                    "RED_p50_s": agg([r for r in rows if r["n"] == n], "RED_p50_s"),
                                    "GREEN_p50_s": agg([r for r in rows if r["n"] == n], "GREEN_p50_s"),
                                    "max_hops": max(r["max_hops"] for r in rows if r["n"] == n)}
                                for n in SIZES}
    results["delivery_by_hops"] = plot_scale(rows)
    results["worst_duty_any_node"] = max(r["worst_duty"] for r in rows)

    prio = priority_vs_fifo()
    results["priority_vs_fifo"] = {mode: {"delivery": agg(v, "delivery_ratio"),
                                          **{f"{p}_p50_s": agg(v, f"{p}_p50_s") for p in PRIORITY_NAMES},
                                          **{f"{p}_p95_s": agg(v, f"{p}_p95_s") for p in PRIORITY_NAMES}}
                                   for mode, v in prio.items()}
    plot_priority(prio)

    abl = ablation(text_bytes)
    results["ablation"] = {name: {"delivery": agg(v, "delivery_ratio"), "RED_delivery": agg(v, "RED_delivery"),
                                  "RED_p50_s": agg(v, "RED_p50_s"), "RED_p95_s": agg(v, "RED_p95_s"),
                                  "GREEN_p50_s": agg(v, "GREEN_p50_s"),
                                  "data_airtime_s": round(statistics.fmean(r["airtime_s"]["DATA"] for r in v), 1)}
                           for name, v in abl.items()}
    plot_ablation(abl)

    res = resilience()
    results["resilience"] = {label: {"delivery": agg(v, "delivery_ratio"), "RED_delivery": agg(v, "RED_delivery")}
                             for label, v in res.items()}
    results["store_carry_forward"] = store_carry_forward()
    (RESULTS / "sim_metrics.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    r = main()
    print(json.dumps({k: v for k, v in r.items() if k not in ("scale",)}, indent=1))
