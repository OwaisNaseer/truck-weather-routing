"""End-to-end test of POST /api/plan/ with the routing and weather APIs replaced by fakes."""

from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from planner.services.errors import PlanningError
from planner.services.geocoding import Place, resolve
from planner.services.path import RoutePath
from planner.services.routing import RouteOption
from planner.services.weather import HourlyForecast, floor_hour

HOURS = 80


def fake_routes(origin, destination):
    """Two straight 100-mile routes: a fast one along 40.0 N and a slower one along 41.0 N."""

    def route(name, lat, hours):
        coords = [(-100.0 + i * 0.4, lat) for i in range(6)]
        return RouteOption(name=name, path=RoutePath(coords, [20.0] * 5, [hours * 720.0] * 5))

    return [route("South Road", 40.0, hours=2), route("North Road", 41.0, hours=3)]


def fake_forecasts(cells, start, end):
    """Severe wind (50 mph) everywhere south of 40.5 N, calm north of it."""
    forecasts = {}
    for lat, lon in cells:
        wind = 50.0 if lat < 40.5 else 5.0
        forecasts[(lat, lon)] = HourlyForecast(
            start=floor_hour(start),
            wind_mph=[wind] * HOURS,
            gust_mph=[wind] * HOURS,
            rain_in=[0.0] * HOURS,
            snow_in=[0.0] * HOURS,
        )
    return forecasts


def body(**overrides):
    data = {
        "origin": {"query": "Start", "lat": 40.0, "lon": -100.0},
        "destination": {"query": "End", "lat": 40.0, "lon": -98.0},
        "departure_time": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_weight_lb": 20000,
        "sample_interval_miles": 25,
    }
    data.update(overrides)
    return data


@patch("planner.services.planner.weather.fetch_forecasts", side_effect=fake_forecasts)
@patch("planner.services.planner.routing.find_route_options", side_effect=fake_routes)
class PlanEndpointTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_recommends_the_calm_route_even_though_it_is_slower(self, *_):
        response = self.client.post("/api/plan/", body(), format="json")
        self.assertEqual(response.status_code, 200)
        plan = response.json()

        routes = {r["id"]: r for r in plan["routes"]}
        self.assertEqual(routes["A"]["name"], "South Road")
        self.assertEqual(routes["A"]["summary"]["severe_miles"], 100.0)
        self.assertEqual(routes["B"]["summary"]["severe_miles"], 0.0)
        self.assertEqual(plan["recommendation"]["route_id"], "B")
        self.assertTrue(routes["B"]["recommended"])
        self.assertEqual(routes["B"]["rank"], 1)

    def test_checkpoints_follow_the_sampling_interval_and_carry_etas(self, *_):
        plan = self.client.post("/api/plan/", body(sample_interval_miles=50), format="json").json()
        checkpoints = plan["routes"][0]["checkpoints"]
        self.assertEqual([c["mile"] for c in checkpoints], [0, 50, 100])
        self.assertEqual(checkpoints[1]["weather"]["wind_mph"], 50.0)
        self.assertEqual(checkpoints[1]["risk"]["label"], "Severe")
        self.assertLess(checkpoints[0]["eta"], checkpoints[2]["eta"])
        self.assertEqual(checkpoints[2]["eta"], plan["routes"][0]["arrival_time"])

    def test_load_rule_turns_severe_wind_into_no_travel(self, *_):
        plan = self.client.post("/api/plan/", body(load_weight_lb=35000), format="json").json()
        south = plan["routes"][0]
        self.assertEqual(south["summary"]["no_travel_miles"], 100.0)
        self.assertTrue(south["checkpoints"][0]["risk"]["load_rule_applied"])

    def test_heatmap_has_one_value_per_hour_for_every_point(self, *_):
        plan = self.client.post("/api/plan/", body(), format="json").json()
        heatmap = plan["heatmap"]
        self.assertEqual(heatmap["hours"], 48)
        self.assertTrue(heatmap["points"])
        self.assertTrue(all(len(p["values"]) == 49 for p in heatmap["points"]))
        self.assertEqual({p["values"][0] for p in heatmap["points"]}, {0.05, 0.875})

    def test_rejects_invalid_input(self, *_):
        response = self.client.post(
            "/api/plan/",
            body(load_weight_lb=-1, sample_interval_miles=7, departure_time="2020-01-01T00:00:00Z"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            set(response.json()), {"load_weight_lb", "sample_interval_miles", "departure_time"}
        )


class PlanErrorTests(SimpleTestCase):
    @patch(
        "planner.services.planner.routing.find_route_options",
        side_effect=PlanningError("No drivable route was found between these two places."),
    )
    def test_unroutable_trip_is_a_422_with_a_message(self, _):
        response = APIClient().post("/api/plan/", body(), format="json")
        self.assertEqual(response.status_code, 422)
        self.assertIn("No drivable route", response.json()["detail"])


class ResolveTests(SimpleTestCase):
    def test_prefers_the_city_named_like_the_query(self):
        results = [
            Place("London Music Ltd, London, England", 51.5, -0.19, name="London Music Ltd", kind="house"),
            Place("London, England, United Kingdom", 51.5, -0.12, name="London", kind="city"),
        ]
        with patch("planner.services.geocoding.search", return_value=results):
            self.assertEqual(resolve("London, UK").label, "London, England, United Kingdom")

    def test_falls_back_to_the_first_result(self):
        results = [Place("12 Main Street, Springfield", 39.8, -89.6, name="", kind="house")]
        with patch("planner.services.geocoding.search", return_value=results):
            self.assertEqual(resolve("12 Main Street Springfield").lat, 39.8)

    def test_unknown_place_raises(self):
        with patch("planner.services.geocoding.search", return_value=[]):
            with self.assertRaises(PlanningError):
                resolve("nowhere at all")
