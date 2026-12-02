"""Formularz konfiguracji."""

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.esterownik.const import DOMAIN

from .conftest import HOST, fixture

USER = {"host": HOST, "username": "root", "password": "secret"}


async def test_user_flow_and_duplicate(hass, mock_pello):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "aabbccddeeff"
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_invalid_auth(hass, aioclient_mock):
    aioclient_mock.get(f"http://{HOST}/info.cgi", status=401)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["errors"] == {"base": "invalid_auth"}


async def test_cannot_connect(hass, aioclient_mock):
    aioclient_mock.get(f"http://{HOST}/info.cgi", status=500)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options(hass, entry, mock_pello):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 60}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 60


async def test_host_pasted_from_browser(hass, mock_pello):
    """Adres skopiowany z przeglądarki (ze schematem i ukośnikiem) też działa."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER, "host": f" http://{HOST}/ "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["host"] == HOST


async def test_cannot_connect_logs_reason(hass, aioclient_mock, caplog):
    aioclient_mock.get(f"http://{HOST}/info.cgi", status=404)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["errors"] == {"base": "cannot_connect"}
    assert f"Nie udało się połączyć ze sterownikiem {HOST}: info.cgi: HTTP 404" in caplog.text


async def test_ecoal_b_mac_from_syncvalues(hass, aioclient_mock):
    """eCoal_B nie podaje MAC w info.cgi; integracja bierze eth_mac z syncvalues.cgi."""
    info = fixture("ecoal", "info.xml").replace('mac="112233445566" ', "")
    assert "mac=" not in info
    aioclient_mock.get(f"http://{HOST}/info.cgi", text=info)
    aioclient_mock.get(f"http://{HOST}/syncvalues.cgi", text=fixture("ecoal", "syncvalues.txt"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "112233445566"


async def test_no_mac_anywhere(hass, aioclient_mock, caplog):
    info = fixture("ecoal", "info.xml").replace('mac="112233445566" ', "")
    values = fixture("ecoal", "syncvalues.txt").replace("eth_mac:112233445566;", "")
    aioclient_mock.get(f"http://{HOST}/info.cgi", text=info)
    aioclient_mock.get(f"http://{HOST}/syncvalues.cgi", text=values)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["errors"] == {"base": "cannot_connect"}
    assert "brak też eth_mac w syncvalues.cgi" in caplog.text
