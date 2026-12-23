from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

SAMPLE_INTERVALS = (10, 25, 50)
MAX_LOAD_LB = 200_000


class PlaceInputSerializer(serializers.Serializer):
    """A place typed by the user. lat/lon are sent when a suggestion was picked."""

    query = serializers.CharField(max_length=200, trim_whitespace=True)
    lat = serializers.FloatField(min_value=-90, max_value=90, required=False, allow_null=True)
    lon = serializers.FloatField(min_value=-180, max_value=180, required=False, allow_null=True)

    def validate(self, attrs):
        if (attrs.get("lat") is None) != (attrs.get("lon") is None):
            raise serializers.ValidationError("Send both lat and lon, or neither.")
        return attrs


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceInputSerializer()
    destination = PlaceInputSerializer()
    departure_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    sample_interval_miles = serializers.ChoiceField(choices=SAMPLE_INTERVALS, default=25)

    def validate_departure_time(self, value):
        now = timezone.now()
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure time is in the past.")
        latest = now + timedelta(days=settings.MAX_DEPARTURE_DAYS_AHEAD)
        if value > latest:
            raise serializers.ValidationError(
                f"Departure must be within {settings.MAX_DEPARTURE_DAYS_AHEAD} days, "
                "because the weather forecast does not go further."
            )
        return value
