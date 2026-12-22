"""Shared fixtures: a hub's answers in the exact shapes of `tendrix-wire` (HUB-062)."""

import copy

import pytest

HOST = "tendrix.local"
PORT = 8443
SITE = "home-1"
TOKEN = "a-test-token-that-is-long-enough-to-be-real"
FINGERPRINT = "AB:" * 31 + "AB"
BASE = f"https://{HOST}:{PORT}/local/v1"
SITE_URL = f"{BASE}/sites/{SITE}"

CONFIG = {
    "host": HOST,
    "port": PORT,
    "site": SITE,
    "token": TOKEN,
    "fingerprint": FINGERPRINT,
}


def _zone(zone_id: int, name: str, moisture: float | None, stale: bool) -> dict:
    return {
        "id": zone_id,
        "name": name,
        "profile_key": "zz_plant",
        "valve": zone_id,
        "mode": "auto",
        "outdoor": False,
        "windows": [{"start_hour": 6, "end_hour": 9}],
        "pulse_s": 60,
        "soak_s": 600,
        "max_daily_s": 600,
        "stale_after_s": 7200,
        "rain_skip_mm": 0.0,
        "heat_boost_at_c": 35.0,
        "heat_boost_pct": 0.0,
        "fallback": False,
        "state": {
            "moisture_pct": moisture,
            "moisture_at": None if moisture is None else 1_765_000_000,
            "moisture_stale": stale,
            "watering_now": False,
            "in_cycle": False,
            "approved": False,
            "watered_today_s": 0,
            "last_watering_end": None,
        },
    }


SITE_BODY = {
    "id": SITE,
    "name": "Home",
    "lat": 35.68,
    "lon": 139.65,
    "utc_offset_s": 19800,
    "hold_until": None,
    "away": False,
    "zones": [
        _zone(1, "Dry", 18.5, False),
        _zone(2, "Moderate", 31.0, True),
    ],
    "devices": [],
    "safety": {
        "locked_out": None,
        "supply_on": False,
        "open_valves": [],
        "wet_sensors": [],
        "faulted_valves": [],
        "at": 1_765_000_100,
    },
}


@pytest.fixture
def site_body() -> dict:
    return copy.deepcopy(SITE_BODY)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
