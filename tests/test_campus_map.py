import app
import campus_map
import planner_core as pc


def state():
    s = app.StationState()
    s._seed_orders()
    return s


def test_every_graph_place_has_a_pin():
    s = state()
    assert set(s.route_graph.nodes()) <= set(campus_map.PLACES)


def test_map_shows_parcels_trip_and_no_phones():
    s = state()
    data = campus_map.map_data(s, pc.courier_trip(s.snapshot()))
    assert sum(p["count"] for p in data["places"]) == len([p for p in s.parcels.values()
                                                          if p.status in ("pending", "notified")])
    stops = {p["name"]: p["stop"] for p in data["places"] if p["stop"]}
    assert stops == {"Dorm 1": 1, "Dorm 3": 2, "Library": 3}
    html = campus_map.map_html(data)
    assert "leaflet" in html and "****" not in html          # masked phones never reach the map


def test_closed_road_is_red_and_cut_off_stop_marked():
    s = state()
    s.close_road("Cafeteria", "Library")
    s.close_road("Library", "Gym")
    data = campus_map.map_data(s, pc.courier_trip(s.snapshot()))
    assert len(data["closed_roads"]) == 2
    lib = next(p for p in data["places"] if p["name"] == "Library")
    assert lib["cut_off"] and lib["stop"] is None


def test_wait_colours():
    assert campus_map._wait_colour(1) == "#22c55e"
    assert campus_map._wait_colour(3) == "#f59e0b"
    assert campus_map._wait_colour(8) == "#ef4444"
