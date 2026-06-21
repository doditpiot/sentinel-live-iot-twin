# Development notes

**Author:** HAMAILI Ahmed-Imad

## Local workflow

Create a virtual environment and install the only runtime dependency:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Run the dashboard:

```bash
python serve.py
```

Run the tests:

```bash
python -m unittest discover -s tests -v
```

Run the repository validator:

```bash
python tools/validate_project.py
```

## Code layout

The runtime is split into small modules:

- `mqtt_packet.py` handles packet encoding and decoding.
- `mqtt_broker.py` accepts TCP clients and routes MQTT messages.
- `mqtt_client.py` publishes and subscribes to MQTT topics.
- `stomp.py` handles STOMP frames, server subscriptions and clients.
- `detector.py` keeps the scoring model isolated from transport code.
- `runner.py` owns the active machine list and publishes periodic telemetry.
- `gateway.py` connects MQTT telemetry to scoring and STOMP alerts.
- `web.py` serves static files, REST controls and the SSE dashboard stream.
- `system.py` wires the complete runtime together.

## Validation checks

`tools/validate_project.py` checks:

- required repository files
- forbidden generated-text wording
- package author metadata
- Python syntax compilation
- unit and integration tests

The script is also used by the GitHub Actions workflow in `.github/workflows/tests.yml`.
