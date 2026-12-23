"""Vercel entry point: runs the Django API as a serverless function.

The React build is served by Vercel as static files. Requests to /api/* are
sent here (see vercel.json).
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.wsgi import get_wsgi_application  # noqa: E402

app = get_wsgi_application()
