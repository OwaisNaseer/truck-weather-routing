from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from .serializers import PlanRequestSerializer
from .services import geocoding
from .services.errors import PlanningError, UpstreamError
from .services.geocoding import Place
from .services.planner import build_plan


def api_exception_handler(exc, context):
    """Turn service errors into JSON answers the frontend can show to the user."""
    if isinstance(exc, PlanningError):
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    if isinstance(exc, UpstreamError):
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    return exception_handler(exc, context)


def _place(data: dict) -> Place:
    if data.get("lat") is not None:
        return Place(label=data["query"], lat=data["lat"], lon=data["lon"])
    return geocoding.resolve(data["query"])


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})


class GeocodeView(APIView):
    """Place suggestions for the origin and destination inputs."""

    def get(self, request):
        query = request.query_params.get("q", "")
        return Response({"results": [p.as_dict() for p in geocoding.search(query)]})


class PlanView(APIView):
    """Plan a trip: three routes with weather risk, a recommendation and heatmap data."""

    def post(self, request):
        serializer = PlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        plan = build_plan(
            origin=_place(data["origin"]),
            destination=_place(data["destination"]),
            departure=data["departure_time"],
            load_lb=data["load_weight_lb"],
            interval_miles=data["sample_interval_miles"],
        )
        return Response(plan)
