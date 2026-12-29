"""Values that only this model delivers."""

from homeassistant.helpers import entity_registry as er

from custom_components.goodtop_switch.models import parse_vlan_list


async def test_values(hass, entry, fake):
    """Counters, PoE and SFP modules."""
    data = entry.runtime_data.data
    assert (data.name, data.model, data.firmware) == (
        "switch&1",
        "GT-4T2XS-120P",
        "V200.1.32",
    )
    assert data.uptime == 49 * 86400 + 43 * 60 + 56
    assert data.ports[5].speed == 10000
    assert data.ports[4].full_duplex is False
    assert data.ports[1].tx_bytes == 2**32 + 5
    assert data.ports[3].enabled is False
    assert data.ports[5].module_temperature == 54.2
    assert data.ports[5].poe_enabled is None
    assert data.poe_power == 15.364
    assert data.ports[2].tagged_vlans == {1, 20, 30}


async def test_rate(hass, entry, fake):
    """The rate follows from two readings; a reset gives no value."""
    coordinator = entry.runtime_data
    fake.tx = 5_000_005
    coordinator._read_at -= 10
    await coordinator.async_refresh()
    assert 3.9 < coordinator.data.ports[1].tx_rate < 4.0
    fake.tx = 1
    await coordinator.async_refresh()
    assert coordinator.data.ports[1].tx_rate is None


async def test_poe_and_save(hass, entry, fake):
    """PoE switch and save button work."""
    entity = er.async_get(hass).async_get_entity_id(
        "switch", "goodtop_switch", f"{fake.UNIQUE_ID}_port_3_poe"
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": entity}, blocking=True
    )
    assert fake.poe[3] is False
    await entry.runtime_data.async_save()
    assert fake.saved


def test_vlan_list():
    """Ranges are expanded."""
    assert parse_vlan_list(" 1,10,99-101 ") == {1, 10, 99, 100, 101}
