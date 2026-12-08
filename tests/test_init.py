"""Entities in a test Home Assistant against a mocked hub (APP-061, APP-062)."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_ON, STATE_OFF, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tendrix.const import DOMAIN

from .conftest import BASE, CONFIG, SITE, SITE_URL, TOKEN

MOISTURE_DRY = "sensor.home_dry_moisture"
MOISTURE_MODERATE = "sensor.home_moderate_moisture"
LEAK = "binary_sensor.home_leak"
LOCKOUT = "binary_sensor.home_lockout"


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG, unique_id=SITE, title="Home")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_zone_moisture_sensors_appear(hass, aioclient_mock, site_body):
    aioclient_mock.get(SITE_URL, json=site_body)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    dry = hass.states.get(MOISTURE_DRY)
    assert dry is not None
    assert float(dry.state) == 18.5
    assert dry.attributes["unit_of_measurement"] == "%"
    assert dry.attributes["device_class"] == "moisture"


async def test_a_stale_reading_is_not_shown_as_current(hass, aioclient_mock, site_body):
    """DEC-011: a reading older than stale_after_s is greyed out, never shown as now."""
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert hass.states.get(MOISTURE_MODERATE).state == STATE_UNKNOWN


async def test_every_request_carries_the_bearer_token(hass, aioclient_mock, site_body):
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert aioclient_mock.call_count >= 1
    for _method, url, _data, headers in aioclient_mock.mock_calls:
        assert str(url).startswith(BASE)  # APP-062: the local API and nothing else
        assert headers["Authorization"] == f"Bearer {TOKEN}"


async def test_leak_and_lockout_are_off_when_heartwood_says_so(hass, aioclient_mock, site_body):
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert hass.states.get(LEAK).state == STATE_OFF
    assert hass.states.get(LOCKOUT).state == STATE_OFF


async def test_a_leak_lockout_turns_both_on(hass, aioclient_mock, site_body):
    site_body["safety"]["locked_out"] = {"kind": "leak", "sensor": 7}
    site_body["safety"]["wet_sensors"] = [7]
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert hass.states.get(LEAK).state == STATE_ON
    assert hass.states.get(LOCKOUT).state == STATE_ON


async def test_a_non_leak_lockout_is_a_lockout_but_not_a_leak(hass, aioclient_mock, site_body):
    site_body["safety"]["locked_out"] = {"kind": "no_flow", "valve": 1}
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert hass.states.get(LEAK).state == STATE_OFF
    assert hass.states.get(LOCKOUT).state == STATE_ON


async def test_a_wet_sensor_is_a_leak_before_any_lockout(hass, aioclient_mock, site_body):
    site_body["safety"]["wet_sensors"] = [3]
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert hass.states.get(LEAK).state == STATE_ON


async def test_not_having_heard_from_heartwood_is_unknown_not_safe(hass, aioclient_mock, site_body):
    """live.rs: until a SafetyState arrives, `at` is null — 'not knowing is not the same as safe'."""
    site_body["safety"]["at"] = None
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert hass.states.get(LEAK).state == STATE_UNKNOWN
    assert hass.states.get(LOCKOUT).state == STATE_UNKNOWN


async def test_an_unreachable_hub_retries_setup(hass, aioclient_mock):
    aioclient_mock.get(SITE_URL, status=500)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_water_now_asks_the_hub_and_nothing_else(hass, aioclient_mock, site_body):
    """PRD-011 via the hub's /water route, which goes to Cambium then Heartwood (SAF-033, HUB-081)."""
    aioclient_mock.get(SITE_URL, json=site_body)
    water_url = f"{SITE_URL}/zones/1/water"
    aioclient_mock.post(water_url, status=202, json={"command_id": "c-1", "at": 1})
    await _setup(hass)

    await hass.services.async_call(
        DOMAIN,
        "water_now",
        {"entity_id": MOISTURE_DRY, "duration_s": 120},
        blocking=True,
    )
    posts = [c for c in aioclient_mock.mock_calls if c[0].lower() == "post"]
    assert len(posts) == 1
    assert str(posts[0][1]) == water_url
    assert posts[0][2] == {"duration_s": 120}


@pytest.mark.parametrize("duration", [59, 901])
async def test_water_now_outside_one_to_fifteen_minutes_is_refused_locally(
    hass, aioclient_mock, site_body, duration
):
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    with pytest.raises(Exception):
        await hass.services.async_call(
            DOMAIN,
            "water_now",
            {"entity_id": MOISTURE_DRY, "duration_s": duration},
            blocking=True,
        )
    assert not [c for c in aioclient_mock.mock_calls if c[0].lower() == "post"]


async def test_a_refusal_from_the_hub_is_shown_to_the_person(hass, aioclient_mock, site_body):
    aioclient_mock.get(SITE_URL, json=site_body)
    aioclient_mock.post(
        f"{SITE_URL}/zones/1/water",
        status=400,
        json={"title": "Bad Request", "status": 400, "detail": "locked out"},
    )
    await _setup(hass)
    with pytest.raises(HomeAssistantError, match="locked out"):
        await hass.services.async_call(
            DOMAIN,
            "water_now",
            {"entity_id": MOISTURE_DRY, "duration_s": 120},
            blocking=True,
        )


async def test_no_entity_can_open_a_valve_directly(hass, aioclient_mock, site_body):
    """SAF-033 / APP-062: the only control is the hub's water route; no switch or valve entity."""
    aioclient_mock.get(SITE_URL, json=site_body)
    await _setup(hass)
    assert not hass.states.async_entity_ids("switch")
    assert not hass.states.async_entity_ids("valve")
