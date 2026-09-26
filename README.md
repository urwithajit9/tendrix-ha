# Tendrix for Home Assistant

A Home Assistant custom integration for Tendrix Grove Hubs, installable via HACS. Talks only to the hub's local API; all control goes through Cambium and Heartwood, so Tendrix safety limits always apply.

Part of **Tendrix**. The specification, development plan and decisions are in
the main repository: [https://github.com/urwithajit9/tendrix](https://github.com/urwithajit9/tendrix) (private).

## Status

Not started. Phase 4 — `docs/plan/phase-4-apps.md` **P4-T11**. Needs the hub local API (P1-T12) first.

## Layout (planned)

```
tendrix-ha/
├── custom_components/tendrix/   the integration (config flow, entities)
├── tests/                       pytest-homeassistant-custom-component
└── hacs.json
```

## Stack

Python, Home Assistant integration framework, `aiohttp` client for the hub local API (`/local/v1`). Spec: `docs/spec/08-apps.md` §8.3 (APP-060…062).

## Shared code

No code dependency on the main repository; it uses the hub's local REST API (OpenAPI published by `hub-api`).
