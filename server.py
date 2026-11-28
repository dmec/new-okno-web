import json, os, random, re, socket, struct, subprocess, threading, time
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import psutil

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = 8765


def load_config():
    with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def ps(cmd, timeout=15):
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
    )
    return r.stdout.strip()


def check_host(h):
    ip, port = h["ip"], h.get("port")
    t0 = time.time()
    up = False
    if port:
        try:
            with socket.create_connection((ip, port), timeout=1.5):
                up = True
        except OSError:
            pass
    else:
        r = subprocess.run(["ping", "-n", "1", "-w", "1000", ip], capture_output=True)
        up = r.returncode == 0
    return {**h, "up": up, "ms": round((time.time() - t0) * 1000) if up else None}


def get_hosts():
    hosts = [{**h, "index": i} for i, h in enumerate(load_config()["hosts"])]
    w = get_wifi()
    names = {d["ip"]: d["name"] for d in w.get("devices", []) if d["name"] not in ("", "?", "Unknown")}
    for h in hosts:
        if h.get("auto_name", True) and h["ip"] in names and (h["name"].startswith("Устройство") or h.get("use_router_name")):
            h["name"] = names[h["ip"]]
    with ThreadPoolExecutor(max_workers=16) as ex:
        return list(ex.map(check_host, hosts))


_wifi_cache = {"t": 0, "v": None}


def get_wifi():
    if _wifi_cache["v"] and time.time() - _wifi_cache["t"] < 20:
        return _wifi_cache["v"]
    v = _get_wifi()
    if "error" not in v:
        _wifi_cache.update(t=time.time(), v=v)
    return v


def _get_wifi():
    cfg = load_config()["router"]
    if not cfg.get("password"):
        return {"error": "Впиши пароль роутера в config.json (router.password)"}
    try:
        from tplinkrouterc6u import TplinkRouterProvider
        client = TplinkRouterProvider.get_client(cfg["host"], cfg["password"], cfg.get("username", "admin"))
        client.authorize()
        status = client.get_status()
        client.logout()
        devs = []
        for d in status.devices:
            devs.append({
                "name": d.hostname or "?",
                "ip": str(d.ipaddr),
                "mac": str(d.macaddr),
                "band": d.type.value if hasattr(d.type, "value") else str(d.type),
            })
        return {"devices": devs, "wifi_2g": status.wifi_clients_total if hasattr(status, "wifi_clients_total") else None}
    except Exception as e:
        return {"error": f"Роутер: {e}"}


_last = {"t": time.time(), "c": psutil.net_io_counters()}


def get_traffic():
    now, c = time.time(), psutil.net_io_counters()
    dt = max(now - _last["t"], 0.001)
    res = {
        "down": (c.bytes_recv - _last["c"].bytes_recv) * 8 / dt,
        "up": (c.bytes_sent - _last["c"].bytes_sent) * 8 / dt,
    }
    _last["t"], _last["c"] = now, c
    return res


_servers_cache = {"v": None}


def list_servers():
    if _servers_cache["v"]:
        return _servers_cache["v"]
    import speedtest
    s = speedtest.Speedtest(secure=True)
    s.get_servers()
    items = [x for lst in s.servers.values() for x in lst]
    items.sort(key=lambda x: x["d"])
    res = [{"id": x["id"], "name": f"{x['sponsor']} — {x['name']}, {x['country']}", "km": round(x["d"])} for x in items[:25]]
    _servers_cache["v"] = res
    return res


def tcp_ms(host, port=443, tries=3):
    times = []
    for _ in range(tries):
        try:
            t0 = time.perf_counter()
            with socket.create_connection((host, port), timeout=2):
                times.append((time.perf_counter() - t0) * 1000)
        except OSError:
            pass
    return round(sorted(times)[len(times) // 2]) if times else None


def ping_services():
    groups = load_config().get("ping_targets", {})
    flat = [(g, t) for g, lst in groups.items() for t in lst]
    with ThreadPoolExecutor(max_workers=16) as ex:
        ms = list(ex.map(lambda gt: tcp_ms(gt[1]["host"], gt[1].get("port", 443)), flat))
    out = {}
    for (g, t), m in zip(flat, ms):
        out.setdefault(g, []).append({"name": t["name"], "host": t["host"], "ms": m})
    return out


import sqlite3, shutil, tempfile, glob
import ai
from urllib.parse import urlparse, parse_qs

BROWSERS = {
    "Chrome": r"%LOCALAPPDATA%\Google\Chrome\User Data",
    "Edge": r"%LOCALAPPDATA%\Microsoft\Edge\User Data",
    "Brave": r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data",
    "Yandex": r"%LOCALAPPDATA%\Yandex\YandexBrowser\User Data",
    "Opera": r"%APPDATA%\Opera Software\Opera Stable",
    "Opera GX": r"%APPDATA%\Opera Software\Opera GX Stable",
}


def top_sites(days=7):
    days = max(1, min(int(days), 365))
    since = int((time.time() + 11644473600 - days * 86400) * 1_000_000)
    agg = {}
    found = []
    for bname, root in BROWSERS.items():
        root = os.path.expandvars(root)
        files = glob.glob(os.path.join(root, "*", "History")) + glob.glob(os.path.join(root, "History"))
        for hf in files:
            tmp = os.path.join(tempfile.gettempdir(), "np_hist.db")
            try:
                shutil.copy2(hf, tmp)
                con = sqlite3.connect(tmp)
                rows = con.execute(
                    "SELECT u.url, v.visit_duration FROM visits v JOIN urls u ON u.id=v.url WHERE v.visit_time>?", (since,)).fetchall()
                con.close()
            except Exception:
                continue
            found.append(bname)
            for url, dur in rows:
                host = (urlparse(url).hostname or "").lower()
                if host.startswith("www."):
                    host = host[4:]
                if not host or "." not in host:
                    continue
                a = agg.setdefault(host, [0, 0])
                a[0] += 1
                a[1] += dur or 0
    items = [{"site": h, "visits": v[0], "minutes": round(v[1] / 60_000_000, 1)} for h, v in agg.items()]
    items.sort(key=lambda x: (x["minutes"], x["visits"]), reverse=True)
    return {"days": days, "browsers": sorted(set(found)), "items": items[:30]}

OUI_FILE = os.path.join(BASE, "oui_cache.json")
try:
    oui = json.load(open(OUI_FILE, encoding="utf-8"))
except Exception:
    oui = {}
_oui_queue = set()


def _oui_worker():
    import urllib.request
    while True:
        if _oui_queue:
            mac = _oui_queue.pop()
            pre = mac[:8]
            try:
                with urllib.request.urlopen(f"https://api.macvendors.com/{mac}", timeout=5) as r:
                    oui[pre] = r.read().decode("utf-8", "ignore")[:40]
            except Exception as e:
                if "404" in str(e):
                    oui[pre] = ""
            json.dump(oui, open(OUI_FILE, "w", encoding="utf-8"), ensure_ascii=False)
        time.sleep(1.2)


def ping_ip(ip):
    subprocess.run(["ping", "-n", "1", "-w", "600", ip], capture_output=True)


def lan_scan():
    cfg = ps("(Get-NetIPConfiguration | ? {$_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up'} | select -First 1).IPv4Address.IPAddress")
    prefix = ".".join(cfg.split(".")[:3])
    with ThreadPoolExecutor(max_workers=64) as ex:
        list(ex.map(ping_ip, [f"{prefix}.{i}" for i in range(1, 255)]))
    out = subprocess.run(["arp", "-a"], capture_output=True, text=True, errors="replace").stdout
    devs = []
    for m in re.finditer(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f]{2}(?:-[0-9a-f]{2}){5})", out, re.I):
        ip, mac = m.group(1), m.group(2).upper().replace("-", ":")
        if not ip.startswith(prefix + ".") or ip.endswith(".255") or mac == "FF:FF:FF:FF:FF:FF":
            continue
        devs.append({"ip": ip, "mac": mac})
    devs.append({"ip": cfg, "mac": "", "self": True})
    devs.sort(key=lambda d: int(d["ip"].split(".")[3]))

    def name_of(ip):
        try:
            return socket.gethostbyaddr(ip)[0].split(".")[0]
        except OSError:
            return ""
    with ThreadPoolExecutor(max_workers=32) as ex:
        names = list(ex.map(name_of, [d["ip"] for d in devs]))
    wifi = get_wifi()
    bands = {d["mac"].upper(): d["band"] for d in wifi.get("devices", [])} if "error" not in wifi else {}
    known = {h["ip"]: h["name"] for h in load_config()["hosts"]}
    for d, n in zip(devs, names):
        d["name"] = known.get(d["ip"]) or n or ("Этот ПК" if d.get("self") else "")
        pre = d["mac"][:8]
        private = bool(d["mac"]) and d["mac"][1] in "26AE"
        d["private"] = private
        d["vendor"] = "Приватный MAC (телефон/планшет)" if private else oui.get(pre, "")
        if d["mac"] and not private and pre not in oui:
            _oui_queue.add(d["mac"])
        d["band"] = bands.get(d["mac"], "")
    return {"devices": devs, "router_info": bool(bands)}


speed = {"state": "idle"}


def dns_query_tcp(host):
    try:
        t0 = time.perf_counter()
        with socket.create_connection((host, 8080), timeout=2):
            return (time.perf_counter() - t0) * 1000
    except OSError:
        return None


def run_speedtest(server_id=None):
    speed.clear()
    speed["state"] = "running"
    speed["phase"] = "ping"
    try:
        import speedtest
        s = speedtest.Speedtest(secure=True)
        if server_id:
            s.get_servers([int(server_id)])
        s.get_best_server()
        speed["server"] = s.results.server.get("sponsor", "") + ", " + s.results.server.get("name", "")
        speed["ping"] = round(s.results.ping)
        pings = [dns_query_tcp(s.results.server["host"].split(":")[0]) for _ in range(6)]
        pings = [p for p in pings if p is not None]
        speed["jitter"] = round(sum(abs(a - b) for a, b in zip(pings, pings[1:])) / max(len(pings) - 1, 1), 1) if len(pings) > 1 else 0
        speed["phase"] = "download"
        speed["down"] = s.download() / 1e6
        speed["phase"] = "upload"
        speed["up"] = s.upload() / 1e6
        speed["phase"] = "done"
        speed["state"] = "done"
    except Exception as e:
        speed["state"] = "error"
        speed["error"] = str(e)


def get_dns():
    out = ps(
        "$a=Get-NetIPConfiguration | ? {$_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up'} | select -First 1;"
        "$d=(Get-DnsClientServerAddress -InterfaceIndex $a.InterfaceIndex -AddressFamily IPv4).ServerAddresses;"
        "@{adapter=$a.InterfaceAlias; servers=@($d)} | ConvertTo-Json -Compress"
    )
    try:
        return json.loads(out)
    except Exception:
        return {"adapter": "?", "servers": []}


def dns_now():
    pc = get_dns()
    gw = ps("(Get-NetIPConfiguration | ? {$_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up'} | select -First 1).IPv4DefaultGateway.NextHop").strip()
    # DNS, который роутер реально выдаёт наружу: резолвим через шлюз и сравниваем
    router_ok = bool(gw) and dns_query(gw, "google.com") is not None
    return {"pc": pc.get("servers", []), "adapter": pc.get("adapter"), "router": gw, "router_dns_ok": router_ok,
            "pc_uses_router": gw in (pc.get("servers") or [])}


def dns_query(server, domain, timeout=1.5):
    qid = random.randint(0, 65535)
    q = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    for part in domain.split("."):
        q += bytes([len(part)]) + part.encode()
    q += b"\x00" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        t0 = time.perf_counter()
        s.sendto(q, (server, 53))
        data, _ = s.recvfrom(512)
        if data[:2] != struct.pack(">H", qid):
            return None
        return (time.perf_counter() - t0) * 1000
    except OSError:
        return None
    finally:
        s.close()


DOMAINS = ["google.com", "youtube.com", "steampowered.com", "github.com", "ya.ru"]


GAME_DOMAINS = {
    "dota": ["dota2.com", "api.steampowered.com", "steamcommunity.com", "cdn.cloudflare.steamstatic.com", "steamcdn-a.akamaihd.net", "valvesoftware.com"],
    "cs": ["counter-strike.net", "api.steampowered.com", "steamcommunity.com", "cache1-hel1.steamcontent.com", "steamcdn-a.akamaihd.net", "valvesoftware.com"],
}


def bench_one(p, domains=DOMAINS):
    server = p["servers"][0]
    times = [t for t in (dns_query(server, d) for d in domains) if t is not None]
    return {
        "name": p["name"], "servers": p["servers"],
        "ms": round(sum(times) / len(times), 1) if times else None,
        "ok": len(times), "total": len(domains),
    }


def bench_dns(mode=""):
    domains = GAME_DOMAINS.get(mode, DOMAINS)
    cur = get_dns().get("servers") or []
    presets = list(load_config()["dns_presets"])
    if cur and not any(cur[0] == p["servers"][0] for p in presets):
        presets.append({"name": "Текущий (ПК)", "servers": cur})
    with ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(lambda p: bench_one(p, domains), presets))
    res.sort(key=lambda r: (r["ms"] is None, r["ms"] or 0))
    return res


def launch(kind, index):
    cfg = load_config()
    if kind in ("pikey", "vnc"):
        h = next((x for x in cfg["hosts"] if x.get("ssh_user")), None)
        if not h:
            return {"error": "нет хоста с ssh_user"}
        if kind == "vnc":
            exe = next((p for p in (r"C:\Program Files\RealVNC\VNC Viewer\vncviewer.exe", r"C:\Program Files (x86)\RealVNC\VNC Viewer\vncviewer.exe",
                                    r"C:\Program Files\TightVNC\tvnviewer.exe") if os.path.isfile(p)), None)
            if not exe:
                return {"error": "VNC Viewer не найден. Установи RealVNC Viewer (winget install RealVNC.VNCViewer)"}
            subprocess.Popen([exe, h["ip"]])
        else:
            cmd = (f"type %USERPROFILE%\\.ssh\\id_ed25519.pub | ssh -F NUL {h['ssh_user']}@{h['ip']} "
                   f"\"mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys\" && echo OK && pause")
            subprocess.Popen(["cmd", "/c", "start", "cmd", "/k", cmd])
        return {"ok": True}
    if kind in ("ssh", "rdp", "web"):
        h = cfg["hosts"][index]
        ip = h["ip"]
        if kind == "ssh":
            user = h.get("ssh_user")
            target = f"{user}@{ip}" if user else ip
            subprocess.Popen(["cmd", "/c", "start", "cmd", "/k", "ssh", target])
        elif kind == "rdp":
            subprocess.Popen(["mstsc", f"/v:{ip}"])
        else:
            os.startfile(f"http://{ip}")
    elif kind == "anydesk":
        a = cfg["anydesk"][index]
        exe = next((p for p in (
            r"C:\Program Files (x86)\AnyDesk\AnyDesk.exe", r"C:\Program Files\AnyDesk\AnyDesk.exe",
            os.path.expandvars(r"%APPDATA%\AnyDesk\AnyDesk.exe")) if os.path.isfile(p)), None)
        if not exe:
            return {"error": "AnyDesk не найден"}
        subprocess.Popen([exe, a["id"]] if a.get("id") else [exe])
    elif kind == "vpn":
        v = cfg["vpn"][index]
        if v["type"] == "rasdial":
            r = subprocess.run(["rasdial", v["target"]], capture_output=True, text=True, errors="replace")
            return {"result": (r.stdout or r.stderr).strip()[-200:]}
        if v["type"] == "wireguard":
            subprocess.run(["powershell", "-NoProfile", "-Command",
                f"Start-Process 'C:\\Program Files\\WireGuard\\wireguard.exe' -Verb RunAs -ArgumentList '/installtunnelservice','{v['target']}'"])
    else:
        return {"error": "bad kind"}
    return {"ok": True}


def vpn_off(index):
    v = load_config()["vpn"][index]
    if v["type"] == "rasdial":
        r = subprocess.run(["rasdial", v["target"], "/disconnect"], capture_output=True, text=True, errors="replace")
        return {"result": (r.stdout or r.stderr).strip()[-200:]}
    name = os.path.splitext(os.path.basename(v["target"]))[0]
    subprocess.run(["powershell", "-NoProfile", "-Command",
        f"Start-Process 'C:\\Program Files\\WireGuard\\wireguard.exe' -Verb RunAs -ArgumentList '/uninstalltunnelservice','{name}'"])
    return {"ok": True}


history = {"t": [], "down": [], "up": [], "ping": []}
events = []
_prev_status = {}


def get_mac(ip):
    out = ps(f"(Get-NetNeighbor -IPAddress {ip} -AddressFamily IPv4 -ErrorAction SilentlyContinue | select -First 1).LinkLayerAddress")
    return out.replace("-", ":") if out else None


def wol(index):
    h = load_config()["hosts"][index]
    mac = h.get("mac") or get_mac(h["ip"])
    if not mac:
        return {"error": "MAC неизвестен: впиши \"mac\" в config.json"}
    raw = bytes.fromhex(mac.replace(":", "").replace("-", ""))
    pkt = b"\xff" * 6 + raw * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.sendto(pkt, ("255.255.255.255", 9))
    s.close()
    return {"ok": True, "mac": mac}


def monitor():
    while True:
        try:
            tr = get_traffic()
            ping = dns_query("1.1.1.1", "google.com", 1.0)
            history["t"].append(int(time.time()))
            history["down"].append(round(tr["down"] / 1e6, 2))
            history["up"].append(round(tr["up"] / 1e6, 2))
            history["ping"].append(round(ping, 1) if ping else None)
            for k in history:
                del history[k][:-720]
            if int(time.time()) % 15 < 5:
                for h in get_hosts():
                    was = _prev_status.get(h["ip"])
                    if was is not None and was != h["up"]:
                        events.append({"t": int(time.time()), "msg": f"{h['name']} ({h['ip']}): {'в сети' if h['up'] else 'ПРОПАЛ'}", "up": h["up"]})
                        del events[:-100]
                    _prev_status[h["ip"]] = h["up"]
        except Exception:
            pass
        time.sleep(5)


IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def set_dns(servers):
    adapter = get_dns().get("adapter")
    if not adapter or adapter == "?":
        return {"error": "Адаптер не найден"}
    if servers:
        if not all(IP_RE.match(s) for s in servers):
            return {"error": "Неверный IP"}
        inner = f"Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ServerAddresses {','.join(servers)}"
    else:
        inner = f"Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ResetServerAddresses"
    inner += "; Clear-DnsClientCache"
    subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile','-Command',\"{inner}\""],
        capture_output=True,
    )
    return get_dns()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = self.path.split("?")[0]
        routes = {
            "/api/hosts": get_hosts, "/api/wifi": get_wifi, "/api/traffic": get_traffic,
            "/api/dns": get_dns, "/api/speedtest": lambda: speed,
            "/api/presets": lambda: load_config()["dns_presets"],
            "/api/dnsbench": lambda: bench_dns(parse_qs(urlparse(self.path).query).get("mode", [""])[0]),
            "/api/dnsnow": dns_now,
            "/api/history": lambda: history,
            "/api/servers": list_servers,
            "/api/lan": lan_scan,
            "/api/ai": ai.public_ai,
            "/api/top": lambda: top_sites(parse_qs(urlparse(self.path).query).get("days", ["7"])[0]),
            "/api/pingtest": ping_services,
            "/api/events": lambda: events,
            "/api/settings": lambda: json.load(open(os.path.join(BASE, "settings.json"), encoding="utf-8")) if os.path.isfile(os.path.join(BASE, "settings.json")) else {},
            "/api/theme": lambda: json.load(open(os.path.join(BASE, "theme.json"), encoding="utf-8")) if os.path.isfile(os.path.join(BASE, "theme.json")) else {},
            "/api/connect": lambda: {"anydesk": load_config().get("anydesk", []), "vpn": load_config().get("vpn", [])},
        }
        if p in routes:
            return self.send_json(routes[p]())
        f = os.path.join(BASE, "static", "index.html" if p == "/" else p.lstrip("/"))
        if os.path.isfile(f) and os.path.abspath(f).startswith(os.path.join(BASE, "static")):
            body = open(f, "rb").read()
            self.send_response(200)
            mt = {"html": "text/html; charset=utf-8", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                  "gif": "image/gif", "webp": "image/webp", "bmp": "image/bmp"}.get(f.rsplit(".", 1)[-1].lower(), "application/octet-stream")
            self.send_header("Content-Type", mt)
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            self._post()
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def _post(self):
        p = self.path
        origin = self.headers.get("Origin", "")
        if origin and origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.send_error(403)
        n = int(self.headers.get("Content-Length") or 0)
        if p == "/api/bgupload":
            ext = (self.headers.get("X-Ext") or "png").lower()
            if ext not in ("png", "jpg", "jpeg", "gif", "webp", "bmp"):
                return self.send_json({"error": "bad type"}, 400)
            name = "custom_%d.%s" % (int(time.time()), ext)
            os.makedirs(os.path.join(BASE, "static", "bg"), exist_ok=True)
            with open(os.path.join(BASE, "static", "bg", name), "wb") as bf:
                bf.write(self.rfile.read(n))
            return self.send_json({"url": "/bg/" + name})
        body = json.loads(self.rfile.read(n) or b"{}")
        if p == "/api/speedtest":
            if speed.get("state") != "running":
                threading.Thread(target=run_speedtest, args=(body.get("server"),), daemon=True).start()
            return self.send_json({"state": "running"})
        if p == "/api/ai/save":
            return self.send_json(ai.save_ai(body))
        if p == "/api/ai/chat":
            return self.send_json(ai.chat(int(body.get("provider", 0)), body.get("messages", [])))
        if p == "/api/ai/exec":
            if body.get("tool") not in ai.WRITE:
                return self.send_error(400)
            try:
                return self.send_json(ai.exec_write(body["tool"], body.get("args", {})))
            except Exception as e:
                return self.send_json({"error": str(e)})
        if p == "/api/settings":
            with open(os.path.join(BASE, "settings.json"), "w", encoding="utf-8") as tf:
                json.dump(body, tf, ensure_ascii=False)
            return self.send_json({"ok": True})
        if p == "/api/theme":
            with open(os.path.join(BASE, "theme.json"), "w", encoding="utf-8") as tf:
                json.dump(body, tf)
            return self.send_json({"ok": True})
        if p == "/api/dns":
            return self.send_json(set_dns(body.get("servers") or []))
        if p == "/api/launch":
            return self.send_json(launch(body.get("kind"), int(body.get("index", 0))))
        if p == "/api/wol":
            return self.send_json(wol(int(body.get("index", 0))))
        if p == "/api/vpnoff":
            return self.send_json(vpn_off(int(body.get("index", 0))))
        self.send_error(404)


if __name__ == "__main__":
    ai.init(load_config, {"network_status": get_hosts, "lan_devices": lan_scan, "last_speedtest": lambda: speed, "top_sites": top_sites})
    print(f"NetPanel: http://127.0.0.1:{PORT}")
    threading.Thread(target=monitor, daemon=True).start()
    threading.Thread(target=_oui_worker, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()






