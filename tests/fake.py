"""Simulated switch with the page layout of a GT-4T2XS-120P."""

from hashlib import md5

from aiohttp import web

USER, PASSWORD = "admin", "geheim"
LOGIN = '<script>\nwindow.top.location.replace("/login.cgi");\n</script>'


class FakeSwitch:
    """State and pages."""

    UNIQUE_ID = "02:00:00:00:00:01"

    def __init__(self):
        self.password = PASSWORD
        self.sessions = set()
        self.broken = self.ignore_writes = self.saved = False
        self.vlans = {1: "", 10: "mgmt", 20: "iot", 30: "guest"}
        self.ports = {
            1: [1, None],
            2: [10, {1, 10, 20, 30}],
            3: [20, None],
            4: [30, None],
            5: [1, {1, 10, 20, 30}],
        }
        self.poe = {1: True, 2: True, 3: True, 4: False}
        self.tx = 5

    def assignment(self):
        return {n: (u, set(t or ()) - {u}) for n, (u, t) in self.ports.items()}

    def app(self):
        app = web.Application()
        app.router.add_route("*", "/{page}", self.handle)
        return app

    async def handle(self, request):
        if self.broken:
            return web.Response(status=500)
        page, form = request.match_info["page"], await request.post()
        token = md5(f"{USER}{self.password}".encode()).hexdigest()
        html = lambda text: web.Response(text=text, content_type="text/html")
        if page == "login.cgi":
            if form.get("Response") == token and form.get("password") == self.password:
                self.sessions.add(token)
            return html(LOGIN)
        cookie = request.cookies.get("admin")
        if cookie != token or cookie not in self.sessions:
            return html(LOGIN)
        view = request.query.get("page")
        if form and not self.ignore_writes:
            self.write(page, view, form)
        return html(getattr(self, "p_" + page.split(".")[0])(view))

    def write(self, page, view, form):
        ports = [int(k[4:]) + 1 for k in form if k.startswith("port")]
        if page == "pse_port.cgi":
            assert form["cmd"] == "poe"
            for port in ports:
                self.poe[port] = form["state"] == "1"
        elif page == "save.cgi":
            self.saved = True
        elif view == "static":
            self.vlans[int(form["vid"])] = form["name"]
        elif view == "getRmvVlanEntry":
            for key in form:
                del self.vlans[int(key.removeprefix("remove_"))]
        elif view == "port_based":
            for port in ports:
                if form["vlan_type"] == "0":
                    self.ports[port] = [int(form["vlan_access"]), None]
                else:
                    tagged = {int(k[4:]) for k in form if k.startswith("VLAN")}
                    self.ports[port] = [int(form["vlan_trunk"]), tagged]

    def p_info(self, _):
        rows = "".join(
            f"<tr>\n\t\t<td>Port {n}</td>\n\t\t<td>{a}</td>\n\t\t<td>{b}</td>\n\t\t<td>{c}</td>\n\t\t<td>Off</td>\n\t</tr>"
            for n, a, b, c in (
                (1, "Link Up", "Full Duplex", "2500M"),
                (2, "Link Up", "Full Duplex", "1000M"),
                (3, "Link Down", "Auto", "Auto"),
                (4, "Link Up", "Half Duplex", "100M"),
                (5, "Link Up", "Full Duplex", "10G"),
            )
        )
        return f"""<table class="infotbl" id="infotbl">
	<tr>
		<th style="text-align:center">Device Name:</td>
		<td><input type="text" size="18" name="devName" value="switch&amp;1" maxlength="32"> <input type="submit" value="Modify" id="infosub"></td>
		<th style="width:138px;text-align:center">Sys Uptime:</td>
		<td>49Day0Hour43Minute56Second</td>
	</tr>
	<tr>
		<th id='deviceType' style="text-align:center">Device Model:</td>
		<td>GT-4T2XS-120P</td>
		<th id='firewareVer' style="text-align:center">Firmware Version:</td>
		<td>V200.1.32</td>
	</tr>
	<tr>
		<th style="text-align:center">MAC Address:</td>
		<td>{self.UNIQUE_ID.upper()}</td>
	</tr>
</table><p>Port Status</p><table>{rows}</table>"""

    def p_port(self, view):
        assert view == "stats"
        return "<table>" + "".join(
            f"<tr> <td>Port {n}</td> <td>{'Disable' if n == 3 else 'Enable'}</td> <td>x</td> <td id=port{n - 1}-txgood>0-10</td> <td id=port{n - 1}-rxgood>0-20</td> <td id=port{n - 1}-txgoodByte>1-{self.tx}</td> <td id=port{n - 1}-rxgoodByte>0-7</td> </tr>"
            for n in self.ports
        )

    def p_pse_port(self, _):
        head = '<table> <tr> <td style="width:138px"> <label for=port0>Port 1</label> </td> <td> <select name="state"> <option value="1">Enable </select> </td> </tr> </table>'
        rows = "".join(
            f"<tr> <td>Port {n}</td> <td>{'On' if on else 'Off'} </td> "
            + (
                "<td>On </td> <td>Class4</td> <td>7.682</td> <td>46</td> <td>167</td> </tr>"
                if n < 3
                else "<td>Off </td> <td>-</td> <td>-</td> <td>-</td> <td>-</td> </tr>"
            )
            for n, on in self.poe.items()
        )
        return f"{head}<table>{rows}</table>"

    def p_transceiver(self, _):
        return """<table class="infotbl" id="infotbl2"> </tr> <th>Port:</td> <td>Port 5</td> </tr>
<tr> <th>Temperature(C):</td> <td id=temp2>54-64</td> </tr> </table>"""

    def p_save(self, _):
        return "<html></html>"

    def p_vlan(self, view):
        if view == "port_based":
            rows = "".join(
                f"<tr> <td>Port {n}</td> <td>Access</td> <td>{u}</td> <td>-</td> <td>-</td> </tr>"
                if t is None
                else f"<tr> <td>Port {n}</td> <td>Trunk</td> <td>-</td> <td>{u}</td> <td class=vlancontent> {','.join(map(str, sorted(t)))} </td> </tr>"
                for n, (u, t) in self.ports.items()
            )
            return f'<input type="hidden" id="vlanState" value="1"><table>{rows}</table>'
        return "<table><tr> <th>Select</th> <th>No.</th> <th>VLAN ID</th> <th>VLAN Name</th> </tr>" + "".join(
            f"<tr> <td><input type=\"checkbox\" name=\"remove_{v}\"></td> <td>{i}</td> <td>{v}</td> <td>{name}</td> </tr>"
            for i, (v, name) in enumerate(self.vlans.items(), 1)
        )
