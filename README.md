# Tendrix for Home Assistant

A Home Assistant custom integration for Tendrix Grove Hubs, installable via HACS. Talks only to the hub's local API; all control goes through Cambium and Heartwood, so Tendrix safety limits always apply.

Part of **Tendrix**. The specification, development plan and decisions are in
the main repository: [https://github.com/urwithajit9/tendrix](https://github.com/urwithajit9/tendrix).

## Status

Phase 4 — `docs/plan/phase-4-apps.md` **P4-T11**: first version. Zone moisture
sensors, leak and lockout binary sensors, and a `tendrix.water_now` action.
Not yet: mDNS discovery, mode `select`, Hold `switch` (APP-060, APP-061).

## Install

HACS → Custom repositories → add this repository as an *Integration*, install
**Tendrix**, restart Home Assistant. Or copy `custom_components/tendrix/` into
your configuration's `custom_components/`.

Then *Settings → Devices & services → Add integration → Tendrix*, and enter:

| Field | Where it comes from |
|---|---|
| Host, port | The hub's address on your network; port `8443` (HUB-060) |
| Site id | `site_id` in the hub's `/etc/tendrix/site.toml` |
| Pairing token | `trowel pair` on the hub (shown once; revoke with `trowel pair --revoke`) |
| Certificate fingerprint | `openssl x509 -inform der -in /var/lib/tendrix/api/hub-api.cert.der -noout -fingerprint -sha256` on the hub |

The hub's certificate is self-signed, so it is **pinned**: if the hub ever
presents another certificate, the integration refuses to talk to it and never
sends the token.

## Entities

One device per hub, polled every 30 s with `GET /local/v1/sites/{site}`.

| Entity | From | Notes |
|---|---|---|
| `sensor.<hub name>_<zone name>_moisture` | `zones[].state.moisture_pct` | `unknown` when the hub marks the reading stale |
| `binary_sensor.<hub name>_leak` | `safety.wet_sensors`, `safety.locked_out.kind == "leak"` | `unknown` until the hub has heard from Heartwood |
| `binary_sensor.<hub name>_lockout` | `safety.locked_out` | `unknown` until the hub has heard from Heartwood |

**`tendrix.water_now`** (target: a zone moisture sensor, `duration_s` 60–900)
posts to `POST /local/v1/sites/{site}/zones/{zone}/water`. The hub hands it to
Cambium, which asks Heartwood; Heartwood applies every limit and may refuse.
This integration has no other way to open a valve, and clearing a lockout is
deliberately not offered (SAF-021: a person has to go and look).

## Development

```sh
uv sync            # .venv with Home Assistant and pytest-homeassistant-custom-component
uv run pytest
```

## Layout

```
tendrix-ha/
├── custom_components/tendrix/   the integration (config flow, entities)
├── tests/                       pytest-homeassistant-custom-component
├── hacs.json
└── pyproject.toml               test dependencies (uv)
```

## Stack

Python, Home Assistant integration framework, `aiohttp` client for the hub local API (`/local/v1`). Spec: `docs/spec/08-apps.md` §8.3 (APP-060…062).

## Shared code

No code dependency on the main repository; it uses the hub's local REST API (OpenAPI published by `hub-api`).

## License

Apache License 2.0, see [LICENSE](LICENSE).
