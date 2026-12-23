from django.test import SimpleTestCase

from planner.services.risk import RAIN, SNOW, WIND, RiskLevel, Weather, assess, intensity


def weather(wind=0.0, rain=0.0, snow=0.0):
    return Weather(wind_mph=wind, gust_mph=None, rain_in_hr=rain, snow_in_hr=snow)


class ThresholdTests(SimpleTestCase):
    def test_wind_bands(self):
        cases = [
            (0, RiskLevel.LOW),
            (24.9, RiskLevel.LOW),
            (25, RiskLevel.MODERATE),
            (34.9, RiskLevel.MODERATE),
            (35, RiskLevel.HIGH),
            (44.9, RiskLevel.HIGH),
            (45, RiskLevel.SEVERE),
            (54.9, RiskLevel.SEVERE),
            (55, RiskLevel.NO_TRAVEL),
            (80, RiskLevel.NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(wind=value):
                self.assertEqual(WIND.classify(value), expected)

    def test_rain_bands(self):
        cases = [
            (0.09, RiskLevel.LOW),
            (0.10, RiskLevel.MODERATE),
            (0.25, RiskLevel.HIGH),
            (0.50, RiskLevel.SEVERE),
            (1.00, RiskLevel.SEVERE),
            (1.01, RiskLevel.NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(rain=value):
                self.assertEqual(RAIN.classify(value), expected)

    def test_snow_bands(self):
        cases = [
            (0.4, RiskLevel.LOW),
            (0.5, RiskLevel.MODERATE),
            (1.0, RiskLevel.HIGH),
            (2.0, RiskLevel.SEVERE),
            (3.0, RiskLevel.SEVERE),
            (3.1, RiskLevel.NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(snow=value):
                self.assertEqual(SNOW.classify(value), expected)


class LoadRuleTests(SimpleTestCase):
    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(assess(weather(wind=55), load_lb=0).level, RiskLevel.NO_TRAVEL)

    def test_45_to_54_mph_is_no_travel_above_30000_lb(self):
        self.assertEqual(assess(weather(wind=50), load_lb=30_001).level, RiskLevel.NO_TRAVEL)
        self.assertTrue(assess(weather(wind=50), load_lb=30_001).load_rule_applied)

    def test_45_to_54_mph_stays_severe_at_30000_lb(self):
        result = assess(weather(wind=50), load_lb=30_000)
        self.assertEqual(result.level, RiskLevel.SEVERE)
        self.assertFalse(result.load_rule_applied)

    def test_35_to_44_mph_is_severe_above_40000_lb(self):
        self.assertEqual(assess(weather(wind=40), load_lb=40_001).level, RiskLevel.SEVERE)

    def test_35_to_44_mph_stays_high_at_40000_lb(self):
        self.assertEqual(assess(weather(wind=40), load_lb=40_000).level, RiskLevel.HIGH)

    def test_load_does_not_change_calm_weather(self):
        self.assertEqual(assess(weather(wind=20), load_lb=80_000).level, RiskLevel.LOW)


class AssessmentTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        result = assess(weather(wind=26, rain=0.6, snow=0.1), load_lb=10_000)
        self.assertEqual(result.level, RiskLevel.SEVERE)
        self.assertEqual(result.wind, RiskLevel.MODERATE)
        self.assertEqual(result.rain, RiskLevel.SEVERE)
        self.assertEqual(result.snow, RiskLevel.LOW)

    def test_reasons_name_only_the_conditions_above_low(self):
        result = assess(weather(wind=10, rain=0.3), load_lb=10_000)
        self.assertEqual(result.reasons, ["Rain 0.30 in/hr"])

    def test_calm_weather_has_no_reasons(self):
        self.assertEqual(assess(weather(), load_lb=10_000).reasons, [])


class IntensityTests(SimpleTestCase):
    def test_band_edges_map_to_quarters(self):
        self.assertEqual(intensity(weather(wind=0), 0), 0.0)
        self.assertEqual(intensity(weather(wind=25), 0), 0.25)
        self.assertEqual(intensity(weather(wind=35), 0), 0.5)
        self.assertEqual(intensity(weather(wind=45), 0), 0.75)
        self.assertEqual(intensity(weather(wind=55), 0), 1.0)

    def test_is_linear_inside_a_band(self):
        self.assertEqual(intensity(weather(wind=12.5), 0), 0.125)
        self.assertEqual(intensity(weather(snow=1.5), 0), 0.625)

    def test_load_rule_raises_the_floor(self):
        self.assertEqual(intensity(weather(wind=46), 35_000), 1.0)
        self.assertEqual(intensity(weather(wind=36), 45_000), 0.75)
