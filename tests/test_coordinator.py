"""Odporność odświeżania na urwane odpowiedzi sterownika."""

from unittest.mock import patch

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from custom_components.esterownik.const import DOMAIN

from .conftest import HOST, fixture

STATUS = "aabbccddeeff_0_pl_status"
VALUES = f"http://{HOST}/syncvalues.cgi"


def _state(hass):
    eid = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, STATUS)
    return hass.states.get(eid).state


async def _setup(hass, entry):
    with patch("custom_components.esterownik.coordinator.RETRY_DELAY", 0):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


def _values(aioclient_mock, *, fail: bool):
    """Podmienia odpowiedź syncvalues.cgi na urwaną albo poprawną."""
    aioclient_mock.mock_calls.clear()
    aioclient_mock._mocks = [m for m in aioclient_mock._mocks if str(m._url) != VALUES]
    if fail:
        error = aiohttp.ClientPayloadError("Response payload is not completed")
        aioclient_mock.get(VALUES, exc=error)
    else:
        aioclient_mock.get(VALUES, text=fixture("pello", "syncvalues.txt"))


async def _refresh(hass, entry):
    with patch("custom_components.esterownik.coordinator.RETRY_DELAY", 0):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()


async def test_retry_once_then_tolerate(hass, entry, mock_pello):
    await _setup(hass, entry)
    coordinator = entry.runtime_data
    assert _state(hass) == "STOP"

    _values(mock_pello, fail=True)
    await _refresh(hass, entry)
    # dwie próby w jednym cyklu: odczyt i ponowienie
    assert mock_pello.call_count == 2
    assert coordinator.last_update_success
    assert _state(hass) == "STOP"

    await _refresh(hass, entry)
    assert coordinator.last_update_success
    assert _state(hass) == "STOP"

    # trzeci nieudany cykl z rzędu: encje niedostępne
    await _refresh(hass, entry)
    assert not coordinator.last_update_success
    assert _state(hass) == "unavailable"

    _values(mock_pello, fail=False)
    await _refresh(hass, entry)
    assert coordinator.last_update_success
    assert _state(hass) == "STOP"

    # licznik wyzerowany: znów dwa cykle tolerancji
    _values(mock_pello, fail=True)
    await _refresh(hass, entry)
    assert _state(hass) == "STOP"


async def test_timeout_message_names_error(hass, entry, mock_pello):
    """Przekroczenie czasu nie ma opisu, więc w komunikacie musi być typ błędu."""
    await _setup(hass, entry)
    mock_pello._mocks = [m for m in mock_pello._mocks if str(m._url) != VALUES]
    mock_pello.get(VALUES, exc=TimeoutError())
    client = entry.runtime_data.client
    try:
        await client.async_get_snapshot()
    except Exception as err:  # noqa: BLE001
        assert str(err) == "syncvalues.cgi: TimeoutError"
    else:
        raise AssertionError("brak wyjątku")
