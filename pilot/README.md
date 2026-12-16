# ICSP water monitoring pilot

## Sales demo

Open `docs/ICSP-Demo.html` in a browser. Choose **Low oxygen**, send the handoff and record a simulated operator choice. The browser replays four results produced by the Python implementation.

## Local A2A transport demo

From the root, use Python 3.11 and run:

```sh
python -m pip install -r demo_a2a/requirements.txt
python demo_a2a/run_demo.py --audit demo-audit.jsonl
```

The demo exchanges 720 synthetic hourly observations between two agents over HTTP on loopback, validates five failure scenarios and reports the number of automatic actions. Use `--interactive` for manual review. The ordinary run records simulated reviews and uses a local Tier-2 stub. The audit flag writes a new file and refuses an existing path.

## Parallel run at a station

Keep the station’s existing monitoring process in service. Export observations and existing alerts to CSV on the same hourly grid. For a first evaluation, agree the time window and acceptable limits for missed positives and review burden with the station operator before collecting the comparison sample.

```sh
python pilot/run_water_pilot.py pilot/synthetic_station.csv --station SYNTHETIC-DEMO --start 2026-12-01T00:00:00Z --end 2026-12-02T00:00:00Z --audit shadow-audit.jsonl
```

Replace the input and station name with the partner’s export and identifier. Pass an inclusive start and exclusive end. Each row must have an hourly timestamp with a UTC offset and the sensor columns shown in the sample. Leave unavailable observations blank. Set `baseline_alert` to `0` or `1` only when the existing system’s actual alert status is known. Supply `p_event`, `p_basis`, and a versioned `model` name if a score is available. A calibrated or reweighted score also requires the documented `base_rate`. With no probability the standard router can still process and escalate observations.

The CLI emits a summary and can write a per-hour JSONL audit. Proposed actions and missing observations go into the audit with review status pending. Apply any operator decision in the existing workflow. The pilot CLI has no control interface.

### Measurement rules

- A positive hour has a dissolved oxygen reading below 5 mg/L in the following 12 hourly observations. Include 12 trailing hours beyond the analysis window. A gap in that horizon leaves the hour unscored.
- Record the full route distribution and the percentage of all hours routed to `PASS`. Report both labeled PASS hours and positive hours routed to PASS. Adjacent positive hours may reflect the same episode.
- Use the paired counters for comparisons where the baseline alert status and event label are both known. Report ICSP proposals, existing-system alerts, positive hours routed to PASS and positive hours with no existing-system alert. A deep-inspection route consumes review capacity, so report it separately.
- Review the registry, policy, model provenance and alarm criteria with the partner before treating the metrics as operational evidence. Freeze the versions and use a prospective or otherwise untouched sample.
- A dry run with synthetic data verifies the workflow. A real pilot requires a station export, baseline alarm history and a partner who can confirm the operating procedure and review the results.

## Archived Hackberry rerun

For station USGS-073802512, `--archive-hackberry` accepts the archived hourly export with the columns above, derives probabilities from the frozen repository model and preserves the archive's hourly clock. No missing readings are imputed. The rerun uses policy @2 and the existing stateful router. The 2026 archive overlaps project experiments, so this is a retrospective analysis.

```sh
python pilot/run_water_pilot.py hackberry_073802512_hourly.csv --station USGS-073802512 --archive-hackberry --start 2026-01-01T00:00:00Z --end 2026-11-26T00:00:00Z
```

