# API reference

**Author:** HAMAILI Ahmed-Imad

The HTTP API is used by the browser dashboard and can also be called from a terminal while the runtime is active.

Default base URL:

```text
http://127.0.0.1:8000
```

## `GET /api/meta`

Returns the current runtime metadata.

Example response:

```json
{
  "machines": ["m1", "m2", "m3"],
  "threshold": 8.48,
  "faulting": [],
  "normal": {
    "temperature": 45,
    "vibration": 0.3
  },
  "protocols": {
    "mqtt": {
      "port": 1883,
      "topic": "factory/+/telemetry"
    },
    "stomp": {
      "port": 61613,
      "destination": "/topic/alerts"
    }
  }
}
```

## `POST /api/machines`

Adds a machine to the telemetry publishing loop.

```bash
curl -X POST http://127.0.0.1:8000/api/machines \
  -H "Content-Type: application/json" \
  -d '{"machine":"m4"}'
```

Accepted ids must start with a letter and may contain letters, digits, `_` or `-`.

## `DELETE /api/machines/<id>`

Removes a machine from the telemetry publishing loop.

```bash
curl -X DELETE http://127.0.0.1:8000/api/machines/m4
```

Removing a machine also clears any active fault attached to that id.

## `POST /api/inject`

Switches a machine to the fault profile.

```bash
curl -X POST http://127.0.0.1:8000/api/inject \
  -H "Content-Type: application/json" \
  -d '{"machine":"m2"}'
```

The following readings produce higher temperature and vibration values. The gateway keeps scoring the stream and emits STOMP alerts when the score crosses the threshold.

## `POST /api/clear`

Returns a machine to the healthy profile.

```bash
curl -X POST http://127.0.0.1:8000/api/clear \
  -H "Content-Type: application/json" \
  -d '{"machine":"m2"}'
```

## `GET /events`

Server-Sent Events endpoint consumed by the dashboard.

Event types:

| Type | Purpose |
| --- | --- |
| `meta` | Machine list, threshold, faulting machines and protocol metadata. |
| `telemetry` | Live machine values and latest score. |
| `trace` | Internal protocol activity shown in the trace panel. |
| `alert` | Operator alert raised from the STOMP path. |
