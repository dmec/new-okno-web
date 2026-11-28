import json, os, subprocess, requests

BASE = os.path.dirname(os.path.abspath(__file__))
AI_FILE = os.path.join(BASE, "ai.json")
READ = {}
load_config = None

PRESETS = [
    {"name": "GitHub Models", "base_url": "https://models.github.ai/inference", "model": "openai/gpt-4.1", "key": ""},
    {"name": "OpenAI", "base_url": "https://api.openai.com/v1", "model": "gpt-4.1-mini", "key": ""},
    {"name": "DeepSeek", "base_url": "https://api.deepseek.com", "model": "deepseek-chat", "key": ""},
    {"name": "Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.5-flash", "key": ""},
    {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "model": "openai/gpt-4o-mini", "key": ""},
    {"name": "Ollama (локально)", "base_url": "http://localhost:11434/v1", "model": "llama3.1", "key": ""},
]

SYSTEM = ("Ты ИИ-ассистент панели NetPanel (домашняя сеть, роутер TP-Link Archer AX55). Отвечай по-русски, кратко. "
          "Используй инструменты для данных о сети и управления роутером. Для изменяющих действий вызывай инструмент: "
          "пользователь сам подтвердит его кнопкой. Никогда не выдумывай пароли и не проси пароль роутера в чате. "
          "Если пользователь просит новый пароль Wi-Fi без указания значения, спроси его.")

BANDS = ["host_2g", "host_5g", "guest_2g", "guest_5g", "iot_2g", "iot_5g"]
TOOLS = [
    {"name": "network_status", "description": "Статус локальных хостов (онлайн/офлайн, пинг)", "parameters": {"type": "object", "properties": {}}},
    {"name": "lan_devices", "description": "Устройства в локальной сети (IP, MAC, производитель, имя)", "parameters": {"type": "object", "properties": {}}},
    {"name": "last_speedtest", "description": "Результат последнего теста скорости", "parameters": {"type": "object", "properties": {}}},
    {"name": "top_sites", "description": "Топ сайтов по времени из истории браузера", "parameters": {"type": "object", "properties": {"days": {"type": "integer"}}}},
    {"name": "router_info", "description": "Роутер: прошивка, клиенты Wi-Fi, статус VPN-клиента", "parameters": {"type": "object", "properties": {}}},
    {"name": "set_wifi", "description": "Изменить Wi-Fi на роутере: включить/выключить, имя сети, пароль",
     "parameters": {"type": "object", "properties": {"band": {"type": "string", "enum": BANDS}, "enable": {"type": "boolean"},
                                                      "ssid": {"type": "string"}, "password": {"type": "string"}}, "required": ["band"]}},
    {"name": "block_device", "description": "Заблокировать устройство на роутере по MAC", "parameters": {"type": "object", "properties": {"mac": {"type": "string"}}, "required": ["mac"]}},
    {"name": "unblock_device", "description": "Разблокировать устройство на роутере по MAC", "parameters": {"type": "object", "properties": {"mac": {"type": "string"}}, "required": ["mac"]}},
    {"name": "vpn_client", "description": "Включить/выключить VPN-клиент на роутере", "parameters": {"type": "object", "properties": {"enable": {"type": "boolean"}}, "required": ["enable"]}},
    {"name": "pi_info", "description": "Raspberry Pi по SSH: температура, аптайм, загрузка, память, диск", "parameters": {"type": "object", "properties": {}}},
    {"name": "pi_run", "description": "Выполнить shell-команду на Raspberry Pi по SSH", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "router_reboot", "description": "Перезагрузить роутер", "parameters": {"type": "object", "properties": {}}},
]
WRITE = {"pi_run", "set_wifi", "block_device", "unblock_device", "vpn_client", "router_reboot"}


def init(cfg_loader, read_tools):
    global load_config
    load_config = cfg_loader
    READ.update(read_tools)


def load_ai():
    if os.path.isfile(AI_FILE):
        try:
            with open(AI_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"providers": [], "active": 0}


def public_ai():
    d = load_ai()
    return {"providers": [{"name": p["name"], "base_url": p["base_url"], "model": p["model"], "has_key": bool(p.get("key"))}
                          for p in d["providers"]], "active": d.get("active", 0), "presets": PRESETS}


def save_ai(body):
    old = {p["name"]: p.get("key", "") for p in load_ai()["providers"]}
    provs = []
    for p in body.get("providers", []):
        provs.append({"name": str(p["name"])[:40], "base_url": str(p["base_url"]).rstrip("/"), "model": str(p["model"]),
                      "key": p.get("key") or old.get(p["name"], "")})
    with open(AI_FILE, "w", encoding="utf-8") as f:
        json.dump({"providers": provs, "active": int(body.get("active", 0))}, f, ensure_ascii=False)
    return {"ok": True}


def _key(p):
    if p.get("key"):
        return p["key"]
    if p["name"].startswith("GitHub"):
        try:
            return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:
            return ""
    return ""


def _router():
    from tplinkrouterc6u import TplinkRouterProvider
    cfg = load_config()["router"]
    if not cfg.get("password"):
        raise RuntimeError("Пароль роутера не задан в config.json (router.password)")
    c = TplinkRouterProvider.get_client(cfg["host"], cfg["password"], cfg.get("username", "admin"))
    c.authorize()
    return c


def _conn(band):
    from tplinkrouterc6u import Connection
    return Connection(band)


def pi_ssh(command):
    h = next((x for x in load_config()["hosts"] if x.get("ssh_user")), None)
    if not h:
        raise RuntimeError("В config.json нет хоста с ssh_user")
    r = subprocess.run(["ssh", "-F", "NUL", "-i", os.path.expanduser("~/.ssh/id_ed25519"), "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "-o", "StrictHostKeyChecking=accept-new",
                        f"{h['ssh_user']}@{h['ip']}", command], capture_output=True, text=True, errors="replace", timeout=60)
    out = (r.stdout + r.stderr).strip()
    if r.returncode == 255:
        raise RuntimeError("SSH не подключился (нужен вход по ключу): " + out[-200:])
    return {"code": r.returncode, "output": out[-3000:]}


PI_INFO = "vcgencmd measure_temp; uptime; free -h | head -2; df -h / | tail -1"


def describe(tool, a):
    if tool == "pi_run":
        return "Raspberry Pi: " + str(a.get("command"))[:200]
    if tool == "set_wifi":
        parts = []
        if a.get("enable") is not None:
            parts.append("включить" if a["enable"] else "выключить")
        if a.get("ssid"):
            parts.append(f"имя → «{a['ssid']}»")
        if a.get("password"):
            parts.append("новый пароль (скрыт)")
        return f"Wi-Fi {a.get('band')}: " + (", ".join(parts) or "без изменений")
    return {"block_device": f"Заблокировать {a.get('mac')}", "unblock_device": f"Разблокировать {a.get('mac')}",
            "vpn_client": "VPN-клиент: " + ("включить" if a.get("enable") else "выключить"),
            "router_reboot": "Перезагрузить роутер"}.get(tool, tool)


def exec_write(tool, a):
    c = _router()
    try:
        if tool == "set_wifi":
            kw = {}
            if a.get("enable") is not None:
                kw["enable"] = bool(a["enable"])
            if a.get("ssid"):
                kw["ssid"] = a["ssid"]
            if a.get("password"):
                if len(a["password"]) < 8:
                    raise RuntimeError("Пароль Wi-Fi должен быть от 8 символов")
                kw["psk_key"] = a["password"]
            c.set_wifi(_conn(a["band"]), **kw)
        elif tool == "block_device":
            c.block_device(a["mac"])
        elif tool == "unblock_device":
            c.unblock_device(a["mac"])
        elif tool == "vpn_client":
            c.set_vpn_client(bool(a["enable"]))
        elif tool == "router_reboot":
            c.reboot()
            return {"ok": True, "msg": "Роутер перезагружается"}
        else:
            raise RuntimeError("неизвестное действие")
    finally:
        try:
            c.logout()
        except Exception:
            pass
    return {"ok": True, "msg": "Готово"}


def _router_info():
    c = _router()
    try:
        st = c.get_status()
        out = {"wifi_clients": getattr(st, "wifi_clients_total", None), "clients": [
            {"name": d.hostname, "ip": str(d.ipaddr), "mac": str(d.macaddr), "band": getattr(d.type, "value", str(d.type))} for d in st.devices]}
        for k, f in (("firmware", lambda: c.get_firmware()), ("vpn_client", lambda: c.get_vpn_client_status())):
            try:
                out[k] = str(f())
            except Exception as e:
                out[k] = f"недоступно: {e}"
        return out
    finally:
        try:
            c.logout()
        except Exception:
            pass


def run_read(name, a):
    if name == "router_info":
        return _router_info()
    if name == "pi_info":
        return pi_ssh(PI_INFO)
    if name == "top_sites":
        return READ["top_sites"](a.get("days", 7))
    return READ[name]()


def chat(provider_idx, history):
    d = load_ai()
    if not d["providers"]:
        return {"error": "Добавь ИИ в настройках вкладки «ИИ»"}
    p = d["providers"][min(max(provider_idx, 0), len(d["providers"]) - 1)]
    key = _key(p)
    if not key and "localhost" not in p["base_url"]:
        return {"error": f"Для «{p['name']}» не задан ключ"}
    msgs = [{"role": "system", "content": SYSTEM}] + [{"role": m["role"], "content": m["content"]} for m in history[-20:]]
    tools = [{"type": "function", "function": t} for t in TOOLS]
    pending = []
    for _ in range(6):
        try:
            r = requests.post(p["base_url"] + "/chat/completions", timeout=90,
                              headers={"Authorization": f"Bearer {key}"} if key else {},
                              json={"model": p["model"], "messages": msgs, "tools": tools})
        except Exception as e:
            return {"error": f"Сеть: {e}"}
        if r.status_code != 200:
            return {"error": f"{p['name']} {r.status_code}: {r.text[:300]}"}
        try:
            m = r.json()["choices"][0]["message"]
        except Exception:
            return {"error": f"{p['name']}: сервис вернул не ИИ-ответ («{r.text[:80]}»). Вероятно, доступ заблокирован из твоей сети/региона — выбери другой ИИ (Gemini, DeepSeek, OpenRouter) или включи VPN."}
        calls = m.get("tool_calls")
        if not calls:
            return {"reply": m.get("content") or "", "pending": pending}
        msgs.append({"role": "assistant", "content": m.get("content"), "tool_calls": calls})
        for tc in calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                args = {}
            if name in WRITE:
                pending.append({"tool": name, "args": args, "desc": describe(name, args)})
                res = "Действие ожидает подтверждения пользователя кнопкой. Сообщи, что нужно подтвердить."
            else:
                try:
                    res = json.dumps(run_read(name, args), ensure_ascii=False, default=str)[:6000]
                except Exception as e:
                    res = f"Ошибка: {e}"
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": res})
    return {"reply": "Слишком много шагов, уточни запрос.", "pending": pending}


