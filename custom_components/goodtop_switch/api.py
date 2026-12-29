"""Client for the web interface of Goodtop switches."""

from __future__ import annotations

import asyncio
from hashlib import md5
from html import unescape
import re

import aiohttp

from .models import (
    Port,
    SwitchAuthError,
    SwitchData,
    SwitchError,
    parse_vlan_list,
)

_TIMEOUT = aiohttp.ClientTimeout(total=15)
_SPEED = {"10M": 10, "100M": 100, "1000M": 1000, "2500M": 2500, "5G": 5000, "10G": 10000}


class SwitchClient:
    """Reads and changes a switch through its web pages."""

    NEEDS_SAVE = True
    NEEDS_MEMBER = False
    hint = ""

    def __init__(self, host: str, username: str, password: str) -> None:
        """Initialize."""
        self._base = f"http://{host}"
        self._username = username
        self._password = password
        # The web interface identifies a user by this value in a cookie.
        self._token = md5(
            f"{username}{password}".encode(), usedforsecurity=False
        ).hexdigest()
        self._session: aiohttp.ClientSession | None = None
        self.vlan_page: str | None = None

    async def close(self) -> None:
        """Close the connection."""
        if self._session:
            await self._session.close()
            self._session = None

    async def _raw(self, path: str, data: dict[str, str] | None) -> str:
        if self._session is None:
            self._session = aiohttp.ClientSession(
                cookie_jar=aiohttp.DummyCookieJar(), timeout=_TIMEOUT
            )
        try:
            async with self._session.request(
                "GET" if data is None else "POST",
                f"{self._base}/{path}",
                data=data,
                headers={"Cookie": f"admin={self._token}", "Referer": self._base},
            ) as response:
                body = await response.read()
                if response.status != 200:
                    raise SwitchError(f"{path}: HTTP {response.status}")
                return body.decode("utf-8", "replace")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SwitchError(f"{path}: {err or type(err).__name__}") from err

    async def _page(self, path: str, data: dict[str, str] | None = None) -> str:
        """Load a page and log in when the switch asks for it."""
        page = await self._raw(path, data)
        if not _is_login(page):
            return page
        await self._raw(
            "login.cgi",
            {
                "username": self._username,
                "password": self._password,
                "Response": self._token,
                "language": "EN",
            },
        )
        page = await self._raw(path, data)
        if _is_login(page):
            raise SwitchAuthError("login rejected")
        return page

    async def fetch(self, *, vlans: bool) -> SwitchData:
        """Read the switch."""
        data = parse_info(await self._page("info.cgi"))
        parse_statistics(await self._page("port.cgi?page=stats"), data)
        parse_poe(await self._page("pse_port.cgi"), data)
        parse_modules(await self._page("transceiver.cgi"), data)
        if vlans:
            names = await self._page("vlan.cgi?page=static")
            self.vlan_page = await self._page("vlan.cgi?page=port_based")
            parse_vlans(names, self.vlan_page, data)
        return data

    async def set_port_vlan(
        self, port: Port, untagged: int, tagged: frozenset[int]
    ) -> None:
        """Make the port an access port, or a trunk if it has tagged VLANs."""
        form = {f"port{port.number - 1}": "on"}
        if tagged:
            form |= {"vlan_type": "1", "vlan_trunk": str(untagged)}
            form |= {f"VLAN{vlan}": "on" for vlan in sorted({untagged, *tagged})}
        else:
            form |= {"vlan_type": "0", "vlan_access": str(untagged)}
        await self._page("vlan.cgi?page=port_based", form)

    async def create_vlan(
        self, vlan_id: int, name: str, ports: frozenset[int]
    ) -> None:
        """Create a VLAN."""
        await self._page(
            "vlan.cgi?page=static", {"vid": str(vlan_id), "name": name[:14]}
        )

    async def delete_vlan(self, vlan_id: int) -> None:
        """Delete a VLAN."""
        await self._page("vlan.cgi?page=getRmvVlanEntry", {f"remove_{vlan_id}": "on"})

    async def set_poe(self, number: int, on: bool) -> None:
        """Switch PoE of a port."""
        await self._page(
            "pse_port.cgi",
            {f"port{number - 1}": "on", "state": "1" if on else "0", "cmd": "poe"},
        )

    async def save(self) -> None:
        """Store the running configuration."""
        await self._page("save.cgi", {"cmd": "save"})


def _is_login(page: str) -> bool:
    return 'location.replace("/login.cgi")' in page or 'action="login.cgi"' in page


def _rows(page: str) -> list[list[str]]:
    """Return the text of all table rows; the pages are not valid HTML."""
    return [
        [
            unescape(re.sub(r"<[^>]+>", "", cell)).strip()
            for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        ]
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S)
    ]


def _port_rows(page: str) -> dict[int, list[str]]:
    return {
        int(match[1]): row
        for row in _rows(page)
        if row and (match := re.fullmatch(r"Port (\d+)", row[0]))
    }


def _pair(text: str, base: int) -> int | None:
    """Large numbers arrive as ``high-low``."""
    match = re.fullmatch(r"(\d+)-(\d+)", text.strip())
    return int(match[1]) * base + int(match[2]) if match else None


def _float(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def parse_info(page: str) -> SwitchData:
    """Parse ``info.cgi``."""
    cells = [cell for row in _rows(page) for cell in row]
    facts = {
        cell.rstrip(":"): cells[index + 1]
        for index, cell in enumerate(cells[:-1])
        if cell.endswith(":")
    }
    mac = facts.get("MAC Address", "").lower()
    if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
        raise SwitchError("info.cgi has an unknown layout")
    name = re.search(r'name="devName" value="([^"]*)"', page)
    uptime = re.fullmatch(
        r"(\d+)Day(\d+)Hour(\d+)Minute(\d+)Second", facts.get("Sys Uptime", "")
    )
    data = SwitchData(
        unique_id=mac,
        mac=mac,
        name=unescape(name[1]) if name else "",
        model=facts.get("Device Model", "Goodtop"),
        firmware=facts.get("Firmware Version"),
    )
    if uptime:
        days, hours, minutes, seconds = map(int, uptime.groups())
        data.uptime = ((days * 24 + hours) * 60 + minutes) * 60 + seconds
    for number, row in _port_rows(page).items():
        data.ports[number] = Port(
            number=number,
            link=row[1] == "Link Up",
            full_duplex=row[2] == "Full Duplex",
            speed=_SPEED.get(row[3]),
        )
    if not data.ports:
        raise SwitchError("info.cgi lists no ports")
    return data


def parse_statistics(page: str, data: SwitchData) -> None:
    """Parse ``port.cgi?page=stats``."""
    for number, row in _port_rows(page).items():
        if (port := data.ports.get(number)) and len(row) >= 7:
            port.enabled = row[1] == "Enable"
            port.tx_packets, port.rx_packets, port.tx_bytes, port.rx_bytes = (
                _pair(cell, 2**32) for cell in row[3:7]
            )


def parse_poe(page: str, data: SwitchData) -> None:
    """Parse the status table of ``pse_port.cgi``."""
    total = None
    for number, row in _port_rows(page).items():
        if (port := data.ports.get(number)) and len(row) >= 7:
            port.poe_enabled = row[1] == "On"
            port.poe_active = row[2] == "On"
            port.poe_power = _float(row[4]) or 0.0
            total = (total or 0.0) + port.poe_power
    data.poe_power = None if total is None else round(total, 3)


def parse_modules(page: str, data: SwitchData) -> None:
    """Parse ``transceiver.cgi``: one table per SFP slot."""
    for table in re.findall(r"<table\b.*?</table>", page, re.S):
        number = re.search(r"<td>Port (\d+)</td>", table)
        value = re.search(r"<td id=temp\d*>(\d+-\d+)</td>", table)
        if number and value and (port := data.ports.get(int(number[1]))):
            port.module_temperature = round(_pair(value[1], 256) / 256, 1)


def parse_vlans(names: str, ports: str, data: SwitchData) -> None:
    """Parse ``vlan.cgi?page=static`` and ``vlan.cgi?page=port_based``."""
    state = re.search(r'id="vlanState" value="(\d)"', ports)
    if state and state[1] == "0":
        data.vlans = None
        return
    data.vlans = {
        int(row[2]): row[3]
        for row in _rows(names)
        if len(row) == 4 and row[1].isdigit() and row[2].isdigit()
    }
    for number, row in _port_rows(ports).items():
        if (port := data.ports.get(number)) is None or len(row) < 5:
            continue
        if row[1] == "Trunk":
            port.untagged_vlan = int(row[3]) if row[3].isdigit() else None
            port.tagged_vlans = parse_vlan_list(row[4]) - {port.untagged_vlan}
        else:
            port.untagged_vlan = int(row[2]) if row[2].isdigit() else None
            port.tagged_vlans = frozenset()
