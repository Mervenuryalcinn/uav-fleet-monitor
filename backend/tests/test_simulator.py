from app.simulator import FleetSimulator, distance_km


def test_distance_ankara_istanbul():
    assert 340 < distance_km(39.93, 32.85, 41.01, 28.97) < 360


def test_low_battery_triggers_return():
    sim = FleetSimulator(39.95, 32.85, count=1, seed=1)
    v = sim.vehicles["IHA-01"]
    v.battery_pct = 25.5
    codes = []
    for _ in range(20):
        codes += [e.code for e in sim.step(1.0)]
    assert "LOW_BATTERY" in codes
    assert v.status in {"returning", "charging"}


def test_mission_completes_then_patrols():
    sim = FleetSimulator(39.95, 32.85, count=1, seed=2)
    v = sim.vehicles["IHA-01"]
    v.battery_pct = 100
    sim.assign_mission("IHA-01", [(39.96, 32.86)])
    codes = []
    for _ in range(200):
        codes += [e.code for e in sim.step(1.0)]
        if "MISSION_DONE" in codes:
            break
    assert "MISSION_DONE" in codes
    assert v.status == "patrol"


def test_vehicle_moves():
    sim = FleetSimulator(39.95, 32.85, count=1, seed=3)
    v = sim.vehicles["IHA-01"]
    before = (v.lat, v.lon)
    sim.step(1.0)
    assert (v.lat, v.lon) != before
