from django.test import SimpleTestCase

from planner.services.recommend import build_segments, explain, rank, summarize
from planner.services.risk import RiskLevel as R


def summary(levels, hours, step=25):
    miles = [i * step for i in range(len(levels))]
    return summarize(build_segments(miles, levels), hours * 3600)


class SegmentTests(SimpleTestCase):
    def test_segment_takes_the_worse_end(self):
        segments = build_segments([0, 25, 50], [R.LOW, R.SEVERE, R.LOW])
        self.assertEqual([s.level for s in segments], [R.SEVERE, R.SEVERE])

    def test_segment_without_forecast_is_unknown(self):
        segments = build_segments([0, 25, 50], [R.LOW, R.LOW, None])
        self.assertEqual([s.level for s in segments], [R.LOW, None])


class SummaryTests(SimpleTestCase):
    def test_miles_and_average(self):
        result = summary([R.LOW, R.LOW, R.HIGH, R.LOW, R.LOW], hours=2)
        self.assertEqual(result.high_miles, 50)
        self.assertEqual(result.miles_by_level[R.LOW], 50)
        self.assertEqual(result.average_risk, 1.0)  # (50 * 2 + 50 * 0) / 100
        self.assertEqual(result.max_level, R.HIGH)

    def test_unknown_miles_are_left_out_of_the_average(self):
        result = summary([R.MODERATE, R.MODERATE, None], hours=1)
        self.assertEqual(result.unknown_miles, 25)
        self.assertEqual(result.average_risk, 1.0)


class RankingTests(SimpleTestCase):
    def test_fewest_severe_miles_beats_a_faster_route(self):
        summaries = {
            "A": summary([R.LOW, R.SEVERE, R.LOW], hours=5),
            "B": summary([R.LOW, R.HIGH, R.LOW], hours=6),
        }
        self.assertEqual(rank(summaries), ["B", "A"])

    def test_fewest_high_miles_is_the_second_rule(self):
        summaries = {
            "A": summary([R.LOW, R.HIGH, R.HIGH, R.LOW], hours=5),
            "B": summary([R.LOW, R.HIGH, R.LOW, R.LOW], hours=6),
        }
        self.assertEqual(rank(summaries), ["B", "A"])

    def test_lowest_average_risk_is_the_third_rule(self):
        summaries = {
            "A": summary([R.LOW, R.MODERATE, R.LOW], hours=5),
            "B": summary([R.LOW, R.LOW, R.LOW], hours=6),
        }
        self.assertEqual(rank(summaries), ["B", "A"])

    def test_shortest_time_breaks_a_tie(self):
        summaries = {
            "A": summary([R.LOW, R.LOW, R.LOW], hours=6),
            "B": summary([R.LOW, R.LOW, R.LOW], hours=5),
        }
        self.assertEqual(rank(summaries), ["B", "A"])

    def test_no_travel_is_worse_than_severe(self):
        summaries = {
            "A": summary([R.LOW, R.NO_TRAVEL, R.LOW, R.LOW, R.LOW], hours=5),
            "B": summary([R.LOW, R.SEVERE, R.SEVERE, R.SEVERE, R.LOW], hours=6),
        }
        self.assertEqual(rank(summaries), ["B", "A"])


class ExplanationTests(SimpleTestCase):
    def test_names_the_deciding_rule_and_the_time_cost(self):
        summaries = {
            "A": summary([R.LOW, R.SEVERE, R.LOW], hours=5),
            "B": summary([R.LOW, R.LOW, R.LOW], hours=6),
        }
        result = explain(rank(summaries), summaries)
        self.assertEqual(result["route_id"], "B")
        self.assertIn("0 Severe miles against 50 on Route A", result["reasons"])
        self.assertIn("1 h longer than the fastest option (Route A)", result["reasons"])
        self.assertIsNone(result["advisory"])

    def test_warns_when_the_best_route_still_has_no_travel_miles(self):
        summaries = {
            "A": summary([R.NO_TRAVEL, R.LOW], hours=5),
            "B": summary([R.NO_TRAVEL, R.NO_TRAVEL, R.LOW], hours=6),
        }
        result = explain(rank(summaries), summaries)
        self.assertEqual(result["route_id"], "A")
        self.assertIn("No Travel", result["advisory"])
