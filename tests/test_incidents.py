from gateway.incidents import assign, cluster, travel_minutes

BASE = {"device": 1, "seq": 0, "people": 2, "priority": 1, "received_at": 0.0, "lat": 30.4165, "lon": 77.968}


def report(**kw):
    return {**BASE, **kw}


def test_nearby_reports_form_one_incident_and_far_ones_stay_separate():
    msgs = [report(device=1), report(device=2, lat=30.41655), report(device=3, lat=30.4265)]
    incidents = cluster(msgs)
    assert sorted(i["reports"] for i in incidents) == [1, 2]


def test_same_place_but_hours_apart_is_a_new_incident():
    msgs = [report(device=1, received_at=0), report(device=2, received_at=3 * 3600)]
    assert len(cluster(msgs)) == 2


def test_incident_takes_its_worst_priority_and_red_is_listed_first():
    msgs = [report(device=1, priority=2), report(device=2, priority=0, lat=30.41651),
            report(device=3, priority=1, lat=30.4365)]
    incidents = cluster(msgs)
    assert incidents[0]["priority_label"] == "RED" and incidents[0]["reports"] == 2


def test_hungarian_sends_the_only_team_to_the_red_incident_even_if_slightly_further():
    red = report(device=1, priority=0, lat=30.4200)
    green = report(device=2, priority=2, lat=30.4130)
    incidents = cluster([red, green])
    team = {"name": "T", "lat": 30.4160, "lon": 77.968}
    assert travel_minutes(team, incidents[1]) < travel_minutes(team, incidents[0])
    plan = assign(incidents, [team])
    assert plan[0]["priority_label"] == "RED"


def test_each_team_gets_a_different_incident():
    msgs = [report(device=d, lat=30.41 + d * 0.01) for d in range(4)]
    teams = [{"name": n, "lat": 30.41, "lon": 77.968} for n in "ABC"]
    plan = assign(cluster(msgs), teams)
    assert len(plan) == 3 and len({p["incident"] for p in plan}) == 3
