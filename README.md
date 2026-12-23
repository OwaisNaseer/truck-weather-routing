# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver pick the safest route. The driver enters origin, destination, departure time and load weight. The app builds three route options, checks the forecast along each one at the time the truck will actually be there, scores the risk, and recommends the best route.

- **Live app:** https://truck-weather-routing-ten.vercel.app
- **Walkthrough video:** _add Loom link_

## What it does

- Builds **3 route options** between two places.
- Samples weather every **10 / 25 / 50 miles** (user choice), using the truck's **estimated arrival time** at each checkpoint.
- Classifies each checkpoint as Low, Moderate, High, Severe or No Travel using the wind, rain, snow and load rules from the brief.
- Recommends a route in this order: fewest Severe miles, fewest High miles, lowest average risk, shortest travel time.
- Shows all routes on a map, coloured by risk, with checkpoints, ETAs and a summary for each route.
- Shows a **weather heatmap along the trip corridor** with a **0-48 hour forecast slider** (and a play button).

## Run it locally

You need Python 3.11+ and Node 20+. No API keys are needed.

```bash
# 1. Backend (port 8000)
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver

# 2. Frontend (port 5173), in a second terminal
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The form is prefilled with Chicago to Denver, so one click gives a result.

Run the tests:

```bash
cd backend
python manage.py test
```

## How it works

```
React (Vite, TypeScript, MapLibre GL)
        |  POST /api/plan/      GET /api/geocode/?q=
        v
Django REST Framework  ->  planner/services
        |-- geocoding.py   Photon (place search)
        |-- routing.py     OSRM (routes)
        |-- weather.py     Open-Meteo (hourly forecast)
        |-- path.py        miles and drive time along a route
        |-- risk.py        the risk and load rules
        |-- recommend.py   route totals, ranking, explanation
        `-- planner.py     puts the steps together
```

One request to `POST /api/plan/` returns everything the page needs: routes, checkpoints, coloured segments, the recommendation and the heatmap data. The app has no database because it stores nothing.

### 1. Routes

OSRM returns the fastest route and sometimes one alternative. To always offer three, the backend also asks for routes through detour points placed left and right of the direct line. A detour is dropped if it is more than 60% slower than the fastest route or if it shares more than 80% of its roads with a route already chosen.

### 2. Checkpoints and ETAs

OSRM gives distance and drive time for every small piece of the route. The backend adds these up, so for any mile on the route it knows the position and the drive time to reach it. A checkpoint is placed at the start, every N miles, and at the destination. Its ETA is the departure time plus the drive time to that mile.

### 3. Weather and risk

For each checkpoint the backend reads the forecast hour nearest to the ETA and applies these rules:

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25-34 | 35-44 | 45-54 | >= 55 |
| Rain (in/hr) | < 0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | > 3.0 |

Load rules:

- 55 mph or more: No Travel for any load
- 45-54 mph and more than 30,000 lb: No Travel
- 35-44 mph and more than 40,000 lb: Severe

The checkpoint's risk is the worst of wind, rain and snow after the load rules.

### 4. Recommendation

The road between two checkpoints takes the worse risk of its two ends. From that the backend counts Severe miles, High miles and the average risk (0 = Low to 4 = No Travel, weighted by miles), then sorts the routes by the order in the brief. The page shows the reason in plain words, for example "0 Severe miles against 50 on Route C" and how much longer the safer route takes.

### 5. Heatmap

The backend places evenly spaced points along all three routes and sends a 0-1 risk value for each point for every hour from departure to 48 hours later. On the map this is one MapLibre heatmap layer. Moving the slider only changes which hour the layer reads, so there is no new request and no redraw of the data. This keeps the slider smooth.

## Assumptions and decisions

These points were not fixed by the brief, so I chose and documented them.

- **Band edges.** The table lists some values in two bands (0.25 in/hr is the end of Moderate and the start of High). A value on an edge goes to the higher band. No Travel for rain and snow starts above the limit (> 1.00, > 3.0), as written.
- **No Travel in the ranking.** The brief ranks by Severe miles first. No Travel is worse than Severe, so No Travel miles are compared before Severe miles. If even the best route has No Travel miles, the page tells the driver to delay the trip.
- **Wind speed.** Risk uses sustained wind at 10 m. Gusts are shown in the checkpoint popup but do not change the risk.
- **Rain and snow rates.** Open-Meteo gives the amount for each hour, which is used directly as in/hr. Rain is steady rain plus showers.
- **Truck speed.** The public OSRM server only has a car profile, so drive times are multiplied by 1.15 (`TRUCK_DURATION_FACTOR`). Driver rest breaks are not modelled.
- **Weather grid.** Checkpoints are snapped to a 0.1 degree grid (about 7 miles) and checkpoints in the same cell share one forecast. If a trip needs more than 400 cells (for example New York to Los Angeles at 10 mile sampling), the grid gets coarser so the trip stays inside the free weather API limit. The grid size used is returned in the response as `weather_grid_degrees`.
- **Forecast range.** Departure can be up to 10 days ahead. If part of a trip is beyond the forecast, those checkpoints show "No forecast" and are left out of the score.
- **Times.** The page shows all times in the browser's time zone.

## Third-party services

All three are free and need no key.

| Use | Service |
|---|---|
| Routing | [OSRM](https://project-osrm.org/) public demo server |
| Place search | [Photon](https://photon.komoot.io/) |
| Weather | [Open-Meteo](https://open-meteo.com/) |
| Map tiles | [OpenFreeMap](https://openfreemap.org/) |

The public OSRM and Photon servers are for light use. For production, set `OSRM_BASE_URL` and `PHOTON_BASE_URL` to your own servers. Route, place and forecast answers are cached in memory for a short time.

## Deploy

**Vercel (used for the live app).** `vercel.json` builds the React app as static files and runs the Django API as a Python function (`api/index.py`). Import the repo in Vercel and deploy, no settings needed.

**Any server or Render.** Django can also serve the built React app itself (through WhiteNoise), so the whole app runs as one service:

```bash
cd frontend && npm ci && npm run build
cd ../backend && pip install -r requirements.txt
gunicorn config.wsgi --workers 2 --threads 4 --timeout 120
```

`render.yaml` does the same on Render. Environment variables are listed in `backend/.env.example`.

## What I would add with more time

- A truck routing profile (height, weight and hazmat limits) from a self-hosted OSRM or Valhalla server.
- Driver rest breaks in the ETA.
- "Best departure time" search: run the same scoring for the next 24 hours and suggest when to leave.
