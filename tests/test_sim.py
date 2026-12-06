import math

from sim import lora
from sim.experiments import PUBLISHED_AIRTIME, aloha_run, store_carry_forward
from sim.network import Sim
from sim.scenario import add_traffic, build, random_report, summary


def test_airtime_matches_published_values_within_one_percent():
    for _, sf, size, published, _ in PUBLISHED_AIRTIME:
        assert abs(lora.airtime(size, sf) * 1000 - published) / published < 0.01


def test_our_frame_airtime_at_sf10():
    assert abs(lora.airtime(20, 10) - 0.3707) < 0.001


def test_collision_model_matches_pure_aloha():
    assert abs(aloha_run(0.5, capture=False) - math.exp(-1.0)) < 0.05


def test_no_node_ever_exceeds_one_percent_duty_cycle_even_when_congested():
    sim = build(60, seed=4, reports_per_node=4, window_s=900)
    sim.run(3 * 3600)
    assert sim.worst_duty() <= 0.01 + 1e-9


def test_gateway_never_stores_a_report_twice():
    sim = build(50, seed=2, reports_per_node=2, window_s=1200)
    sim.run(2 * 3600)
    assert sim.duplicates > 0
    assert len(sim.store.messages) == len(sim.delivered)
    assert len({(m["device"], m["seq"]) for m in sim.store.messages}) == len(sim.store.messages)


def test_red_overtakes_older_green_on_a_congested_chain():
    sim = Sim([(0, 0), (220, 0), (440, 0)], seed=1, fading_db=0.0)
    for seq in range(20):
        sim.at(10 + seq * 0.5, sim.originate, 2, {**random_report(__import__("random").Random(seq), 2), "seq": seq})
    sim.at(25, sim.originate, 2, {**random_report(__import__("random").Random(99), 0), "seq": 20})
    sim.run(6 * 3600)
    red_at = sim.delivered[(2, 20)][0]
    greens = [sim.delivered[(2, s)][0] for s in range(20) if (2, s) in sim.delivered]
    assert sum(t > red_at for t in greens) >= 15


def test_traffic_reroutes_when_a_relay_dies():
    sim = build(40, seed=5, reports_per_node=0, window_s=60)
    sim.run(300)
    victim = max(range(1, 40), key=lambda i: (sim.hop_distance()[i], i))
    sim.nodes[sim.nodes[victim].parent].fail()
    add_traffic(sim, 1, 60, seed=5, start_s=sim.now + 10, nodes=[victim])
    sim.run(sim.now + 3600)
    assert summary(sim)["delivered"] == 1


def test_store_carry_forward_delivers_after_relays_return():
    result = store_carry_forward()
    assert result["delivered_s"] is not None and result["delivered_s"] >= result["relays_offline_until_s"]
