from django.test import SimpleTestCase

from planner.services.path import RoutePath, checkpoint_miles


def straight_path():
    # Three vertices, two 10-mile segments. The second segment is slower.
    return RoutePath(
        coords=[(-100.0, 40.0), (-100.0, 40.2), (-100.0, 40.4)],
        segment_miles=[10.0, 10.0],
        segment_seconds=[600.0, 1200.0],
    )


class RoutePathTests(SimpleTestCase):
    def test_totals(self):
        path = straight_path()
        self.assertEqual(path.total_miles, 20.0)
        self.assertEqual(path.total_seconds, 1800.0)

    def test_at_mile_interpolates_position_and_time(self):
        point = straight_path().at_mile(15.0)
        self.assertAlmostEqual(point.lat, 40.3)
        self.assertAlmostEqual(point.lon, -100.0)
        self.assertAlmostEqual(point.seconds, 1200.0)  # 600 + half of 1200

    def test_at_mile_clamps_to_the_route(self):
        path = straight_path()
        self.assertEqual(path.at_mile(-5).mile, 0.0)
        self.assertEqual(path.at_mile(99).mile, 20.0)
        self.assertAlmostEqual(path.at_mile(99).lat, 40.4)

    def test_slice_keeps_exact_ends(self):
        coords = straight_path().slice_coords(5.0, 15.0, min_step=0.01)
        self.assertEqual(coords[0], [-100.0, 40.1])
        self.assertEqual(coords[-1], [-100.0, 40.3])
        self.assertIn([-100.0, 40.2], coords)

    def test_rejects_mismatched_segment_data(self):
        with self.assertRaises(ValueError):
            RoutePath([(-100.0, 40.0), (-100.0, 40.2)], [1.0, 2.0], [1.0, 2.0])


class CheckpointMilesTests(SimpleTestCase):
    def test_start_every_interval_and_end(self):
        self.assertEqual(checkpoint_miles(60, 25), [0.0, 25, 50, 60])

    def test_exact_multiple_does_not_repeat_the_end(self):
        self.assertEqual(checkpoint_miles(50, 25), [0.0, 25, 50])

    def test_mark_just_before_the_end_is_skipped(self):
        self.assertEqual(checkpoint_miles(50.5, 25), [0.0, 25, 50.5])

    def test_trip_shorter_than_interval(self):
        self.assertEqual(checkpoint_miles(7, 10), [0.0, 7])
