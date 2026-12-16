# Upstream evaluation

## First candidate: KISTERS KiWIS client

Repository: https://gitlab.com/kisters/time-series/kisters.water.time_series

Proposed contribution: a data-quality-aware downstream example that produces a station export without carrying suspect observations into an automated handoff. Each input dajson file supplies one hourly series. The site operator maps series to ICSP columns and explicitly supplies its accepted quality codes as strings. The converter keeps rejected or unknown quality codes in the audit and leaves these observations blank in the station CSV. Inputs must already be hourly and in the units of the station schema. No clock rounding or unit conversion is applied.

Run from ICSP-Water-Handoff with Python 3.11:

```sh
python upstream/kiwis/kiwis_to_station.py upstream/kiwis/manifest.json kiwis-demo-output
python app.py --csv kiwis-demo-output/station.csv --station KI-WATER-DEMO --start 2026-12-08T00:00:00Z --end 2026-12-08T02:00:00Z
```

The fixture is synthetic. A potential upstream merge request would be a small example or documentation change, subject to maintainer interest. The repository is on GitLab. No live station data or GitLab write access was established on Dec 8, 2026.

## A2A Events interoperability experiment

Repository: https://github.com/a2a-events/a2a-events

The standalone example uses the upstream in-memory publisher and subscriber to test delivery and replay of an unchanged ICSP observation. The fixture was validated using the local ICSP registry and policy. Python syntax was checked. The upstream runtime was unavailable locally.

The upstream project is on hold pending evidence of a real requirement for durable subscriptions. Keep this example local until a partner shows a concrete need for replay or fan-out. The GitHub integration returned 403 when checking collaborator permissions. No branch, fork, or PR was created.

