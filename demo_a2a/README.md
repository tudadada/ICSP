# ICSP local A2A demo

From the repository root with Python 3.11:

```sh
python -m pip install -r demo_a2a/requirements.txt
python demo_a2a/run_demo.py --audit demo-audit.jsonl
```

Agent A generates 720 repeatable synthetic hourly measurements and sends
ICSP v0.9 messages over local HTTP JSON-RPC. Agent B serves an Agent Card,
validates and routes the messages, and checks five failure scenarios.
There are no live sensors or external model calls. Add `--interactive` to
record operator decisions manually. The default review mode is simulated.
The audit option creates a new file. Without that option the run leaves
the repository's archived audit log alone.

For the offline sales demo, open [ICSP-Demo.html](../docs/ICSP-Demo.html).
For historical evaluation or a station export, see [the water pilot guide](../pilot/README.md).
