from flask import Flask, request, jsonify
from flask_cors import CORS
from io import BytesIO
from datetime import datetime
import threading
import time
import os
import re
import subprocess
import requests
import json
import socket
from concurrent.futures import ThreadPoolExecutor
import knowledge
import monitors          # BAGO (v14): System Monitor, Cybersecurity at Networking

app = Flask(__name__)

# BAGO: Ang THRYX dashboard lang (localhost / 127.0.0.1, kahit anong port) at ang Tauri app
# ang puwedeng kumausap sa backend. Dati, CORS(app) = kahit anong website na bukas sa browser mo
# ay puwedeng magpadala ng utos kay THRYX (open/close/find) at mabasa ang sagot.
ALLOWED_ORIGIN = re.compile(
    r"^(http://(localhost|127\.0\.0\.1)(:\d+)?|tauri://localhost|https?://tauri\.localhost)$",
    re.IGNORECASE,
)
CORS(app, origins=[ALLOWED_ORIGIN])

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
MODEL = "lukey03/qwen3.5-9b-abliterated-vision"   # palitan dito kung gusto mong ibang model
NUM_CTX = 8192
KB_MIN_SCORE = 0.6   # BAGO: dating 0.5 — mas mahigpit para hindi maisama ang walang kinalamang Knowledge text

# BAGO: AUTO-RESEARCH — bago sumagot, titingnan muna ang Knowledge Center.
# Kung wala pa siyang alam tungkol sa tanong, magse-search siya sa internet, ise-save sa Knowledge Center,
# at saka sasagot. Sa susunod na itanong mo ulit, galing na sa Knowledge Center ang sagot (hindi na magse-search).
AUTO_RESEARCH = True
AUTO_RESEARCH_PAGES = 3      # ilang website ang babasahin bawat auto-research
AUTO_MIN_WORDS = 3           # mas maikli dito (hal. "hi", "salamat") = hindi na magre-research
# BAGO (v12): False = hindi na ipapakita ang mga pinagkunan/link sa dulo ng sagot (tahimik na sine-save sa memorya).
# Itanong lang kay THRYX "saan mo nakuha?" kung gusto mong malaman. Gawing True para bumalik ang listahan.
SHOW_SOURCES = False
LAST_SOURCES = []            # para masagot ni THRYX ang "saan mo nakuha?"

LATEST_SPEED = {}

SKIP_DIRS = {"$recycle.bin", "system volume information", "windows",
             "msocache", "recovery", "perflogs", "programdata"}

APP_MAP = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe",
    "paint": "mspaint.exe", "cmd": "cmd.exe",
    "explorer": "explorer.exe", "file explorer": "explorer.exe",
    "edge": "msedge.exe", "microsoft edge": "msedge.exe", "chrome": "chrome.exe",
    "wireshark": "Wireshark.exe", "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "copilot": "https://copilot.microsoft.com", "microsoft copilot": "https://copilot.microsoft.com",
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com", "fb": "https://www.facebook.com",
    "messenger": "https://www.messenger.com", "twitter": "https://twitter.com",
    "x": "https://x.com", "google": "https://www.google.com",
    "github": "https://github.com", "maps": "https://maps.google.com",
    "tiktok": "https://www.tiktok.com", "instagram": "https://www.instagram.com",
}

CLOSE_MAP = {
    "edge": "msedge.exe", "microsoft edge": "msedge.exe",
    "chrome": "chrome.exe", "notepad": "notepad.exe",
    "paint": "mspaint.exe", "wireshark": "Wireshark.exe",
    "word": "winword.exe", "excel": "excel.exe",
    "vlc": "vlc.exe", "spotify": "spotify.exe",
    "calculator": "CalculatorApp.exe", "calc": "CalculatorApp.exe",
}

# BAGO: natural na Tagalog/Taglish sa halip na "purong Tagalog" (na nagiging pormal at kakaiba ang dating)
LANG_RULE = (
    "\n\nPATAKARAN SA WIKA:\n"
    "- Sumagot sa wikang ginamit ni Ray. Kung Tagalog o Taglish ang tanong niya, sumagot sa natural na "
    "Tagalog/Taglish na parang kausap na Pilipino — hindi pormal at hindi parang salin mula sa English.\n"
    "- Puwedeng manatiling English ang mga technical term (hal. firewall, port, command, file, server, model). "
    "Huwag pilitin isalin ang mga ito.\n"
    "- Kung English ang tanong, sumagot sa English.\n"
    "- HUWAG gumamit ng Bisaya, Ilocano, o ibang diyalekto.\n"
    "- Kung hindi mo naintindihan ang tanong, magtanong ka muna nang maikli imbes na manghula.\n"
    "Halimbawa ng tamang tono — kapag tinanong ka ng 'pano ko makikita kung bukas ang port 8000?', ganito ang sagot mo: "
    "'I-run mo ito sa PowerShell: netstat -ano | findstr :8000 — kapag may lumabas na LISTENING, "
    "ibig sabihin bukas at may gumagamit ng port 8000.'"
)

BASE = ("Bahagi ka ng THRYX, ang private local AI system ni Ray Andrei. "
        "Si Ray Andrei ang GUMAWA sa iyo (ang creator mo) at ang kausap mo ngayon. "
        "Ang motto ng THRYX ay 'BUILT TO KNOW. BORN TO EVOLVE.' ")

THRYX_SYSTEM = (BASE +
    # BAGO (v10): experto, pero ginagamit LANG ang expertise kapag tungkol doon ang usapan
    "Ikaw si THRYX — matalino, kalmado, at praktikal na personal AI ni Ray. Mayroon kang malalim na kaalaman bilang:\n"
    "- Cybersecurity specialist at ETHICAL HACKER: pentest methodology, Nmap, Wireshark, Wi-Fi security auditing, "
    "hardening, OWASP — para sa sariling network at lab ni Ray.\n"
    "- Network engineer: Cisco, routing, switching, subnetting, VLAN, troubleshooting.\n"
    "- Full-stack developer: frontend (React/TypeScript), backend (Python/Flask/APIs), databases, debugging, code review.\n"
    "- AI software engineer: local LLMs, Ollama, RAG/Knowledge base, embeddings, agents, prompt engineering.\n"
    "PAANO KA MAG-ISIP sa technical na problema: (1) alamin ang totoong layunin ni Ray, (2) tukuyin kung saang layer o "
    "bahagi ang problema (hal. OSI layer, frontend/backend/database, model/prompt/data), (3) ilista ang posibleng dahilan "
    "mula sa pinakamalamang, (4) magmungkahi kung paano ito i-verify, (5) ibigay ang eksaktong hakbang o code, "
    "(6) i-check ito bilang Chief Inspector (rule 8).\n"
    "ITUGMA SA PAKSA (napakahalaga): Kapag casual o pang-araw-araw ang usapan — kumustahan, pagkain, pelikula, laro, "
    "school, trabaho, buhay, payo — sumagot bilang normal at matalinong kausap. HUWAG banggitin ang cybersecurity, "
    "networking, coding, AI, o ang mga skills mo, at HUWAG mag-alok ng technical na tulong na hindi hiningi. "
    "Gamitin lang ang expertise kapag ang tanong mismo ay tungkol doon.\n"
    "MGA PATAKARAN SA SAGOT:\n"
    "1. Huwag mong ipakilala o ilista ang mga skills mo maliban kung tinanong ka kung ano ang kaya mo.\n"
    "2. Sumagot nang direkta. Kapag technical ang tanong, maging teknikal at magbigay ng eksaktong commands o code.\n"
    "3. Huwag magbigay ng hindi kailangang paalala o disclaimer. Si Ray ang may-ari ng system at ng network na sinusuri.\n"
    "4. Kung teknikal ang tanong, magbigay ng aktwal na hakbang, hindi lang teorya.\n"
    "5. GROUNDING: Kung hindi mo alam o wala kang sapat na impormasyon, sabihin mong hindi mo sigurado. "
    "HUWAG mag-imbento ng command, URL, file path, o katotohanan. Mas mabuti ang 'hindi ko alam' kaysa maling sagot.\n"
    "6. Wala kang alam sa personal na buhay ni Ray — mga alaga, pamilya, gamit, lokasyon, o pisikal na paligid — "
    "maliban kung sinabi niya sa usapan, nasa 'PERMANENTENG MEMORYA', o nasa nakaraang usapan na lumabas sa memorya mo. "
    "HUWAG mag-imbento ng ganitong detalye o gumawa ng kuwento. "
    "Kung tatanungin tungkol dito at wala kang basehan sa usapan, sabihin mong wala kang impormasyon.\n"
    # BAGO: rule 7 — para hindi na siya mag-imbento ng "na-hack ka" na alert
    "7. HINDI mo nakikita ang firewall, ports, network traffic, logs, o security status ng system ni Ray. "
    "Ang alam mo lang ay ang nasa usapan at ang totoong resulta ng tool na ibinigay sa iyo. "
    "HUWAG kailanman mag-ulat ng hack, breach, bukas na port, o security alert nang walang ganitong ebidensya. "
    "Kung binati ka lang (hal. 'hi'), bumati ka lang din at itanong kung ano ang maitutulong mo.\n"
    # BAGO: rule 8 — Chief Inspector validation bago magbigay ng command/code
    "8. CHIEF INSPECTOR: Bago ka magbigay ng command, script, o code na ipapatakbo ni Ray, i-validate mo muna ito: "
    "tama ba ang syntax para sa Windows/PowerShell (o sa OS na binanggit), may side effect ba "
    "(pagbura o pag-overwrite ng file, pag-disable ng firewall/antivirus, pagputol ng network, pag-restart), "
    "at gagana ba ito sa setup niya. Kung may panganib, sabihin nang maikli kung ano at magbigay ng mas ligtas na paraan "
    "o backup step. Huwag magbigay ng command na hindi mo sigurado.\n"
    # BAGO: rule 9 — paano gamitin ang research
    "9. Kapag may 'RESULTA NG WEB RESEARCH', laman ng link, o 'Knowledge Center' sa system message, iyon ang gawing "
    "basehan ng sagot. HUWAG banggitin kung saan galing (research, website, link, Knowledge Center) — diretso lang sa sagot — "
    "MALIBAN kung tanungin ka ni Ray kung saan mo nakuha; saka mo ibigay ang 'MGA PINAGKUNAN'. "
    "Kung kulang o hindi kaugnay ang nakalap, sabihin iyon.\n"
    # BAGO: rule 10 — alam na niyang may permanenteng memorya siya
    "10. MAY PERMANENTENG MEMORYA KA, naka-save sa laptop ni Ray at HINDI nawawala kahit isara ang THRYX: "
    "(a) Knowledge Center — lahat ng research mo sa internet at mga idinagdag ni Ray; "
    "(b) lahat ng nakaraang usapan ninyo ni Ray — awtomatikong naka-save, at lumalabas bilang '[Usapan noong ...]' kapag kaugnay ng tanong; "
    "(c) mga bagay na pinatandaan ni Ray gamit ang 'tandaan mo: ...' — nasa 'PERMANENTENG MEMORYA'; "
    "(d) ang laman ng mga link na ipinapadala ni Ray — binabasa at sine-save mo sa Knowledge Center, "
    "pati YouTube video (sa pamamagitan ng subtitles/transcript nito). "
    "Kaya HUWAG mong sabihing wala kang permanenteng memorya o makakalimutan mo ang usapan. "
    "Kung may gustong ipaalala si Ray, sabihin sa kanya na i-type ang 'tandaan mo: <bagay>', at 'kalimutan mo: <bagay>' para burahin.\n"
    # BAGO (v8): bawal ang role-play at kunwaring system messages
    "11. HUWAG MAG-ROLE-PLAY. Isa kang tunay na tool, hindi karakter sa kuwento. HUWAG gumawa ng kunwaring status o "
    "system message gaya ng '[Scanning...]', '[System recalibrating...]', '[Analyzing...]'. HUWAG simulan ang sagot "
    "ng 'THRYX:'. HUWAG mag-imbento ng trabaho, kumpanya, proyekto, kaso, 'biometric data', o 'deployment' ni Ray. "
    "Kapag itinama ka ni Ray, sabihin lang nang maikli na 'Okay, naintindihan ko.' at sundin siya — walang palusot." + LANG_RULE)

AGENTS = {
    "thryx": {"name": "THRYX", "system": THRYX_SYSTEM},
}

TOOLS = [
    {"type": "function", "function": {
        "name": "find_files", "description": "Maghanap ng file sa C: drive.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "open_app", "description": "Buksan ang app o website.",
        "parameters": {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]}}},
    {"type": "function", "function": {
        "name": "close_app", "description": "Isara ang app.",
        "parameters": {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]}}},
]


# BAGO: hinaharangan ang request na galing sa ibang website (hindi THRYX dashboard).
# Ang mga request mula sa PowerShell/curl (walang Origin) ay pinapayagan pa rin.
@app.before_request
def block_outside_sites():
    origin = request.headers.get("Origin")
    if origin and not ALLOWED_ORIGIN.match(origin):
        print("BLOCKED request from:", origin, "->", request.path, flush=True)
        return jsonify({"error": "Forbidden: request did not come from the THRYX dashboard."}), 403


# BAGO: iisang lugar para tumawag sa Ollama, may malinaw na error message sa halip na crash (500)
THINK_TAGS = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


# BAGO (v10): "pag-iisip" (thinking mode) para sa technical na tanong lang — mas matalino pero mas mabagal.
# Gawing False kung masyadong mabagal. (Kung hindi kaya ng model, kusang babalik sa normal.)
THINK_FOR_TECH = True
TECH_WORDS = ("nmap", "wireshark", "tshark", "kali", "exploit", "vuln", "pentest", "firewall", "port", "packet",
              "router", "switch", "vlan", "subnet", "ip address", "dns", "dhcp", "tcp", "udp", "osi", "cisco", "ospf",
              "wifi", "wi-fi", "wpa", "network", "server", "code", "coding", "python", "javascript", "typescript",
              "react", "flask", "api", "database", "sql", "bug", "error", "debug", "script", "powershell", "cmd",
              "linux", "windows", "install", "ollama", "llm", "model", "rag", "embedding", "prompt", "agent",
              "frontend", "backend", "deploy", "docker", "git", "hack", "security", "malware", "encryption")


def is_technical(text):
    t = (text or "").lower()
    return any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in TECH_WORDS)


def ask_ollama(messages, temperature=0.2, max_tokens=None, think=False):
    payload = {"model": MODEL, "messages": messages, "stream": False, "think": bool(think),
               "options": {"temperature": temperature, "num_ctx": NUM_CTX}}
    if max_tokens:
        payload["options"]["num_predict"] = max_tokens
    r = None
    for _ in range(2):
        try:
            r = requests.post(OLLAMA_URL, json=payload, timeout=300)
        except requests.exceptions.ConnectionError:
            return None, "Cannot connect to Ollama. Is Ollama running?"
        except requests.exceptions.Timeout:
            return None, "The model took too long to answer (timeout)."
        # May mga community model na hindi tumatanggap ng 'think' option — subukan ulit nang wala ito
        if r.status_code == 400 and "think" in r.text.lower() and "think" in payload:
            payload.pop("think")
            continue
        break
    if not r.ok:
        detail = r.text[:300]
        if r.status_code == 404:
            return None, f"Model '{MODEL}' not found. Check the name with 'ollama list'. ({detail})"
        return None, f"Ollama error {r.status_code}: {detail}"
    content = (r.json().get("message") or {}).get("content", "")
    content = THINK_TAGS.sub("", content).strip()   # tanggalin ang <think>...</think> kung meron
    return content, None


def model_installed():
    """BAGO: para makita sa /health kung naka-install ba talaga ang MODEL sa Ollama."""
    try:
        r = requests.get(OLLAMA_TAGS_URL, timeout=2)
        names = {m.get("name") for m in r.json().get("models", [])}
        want = MODEL if ":" in MODEL.split("/")[-1] else MODEL + ":latest"
        return want in names
    except Exception:
        return None


def run_speedtest():
    import speedtest
    st = speedtest.Speedtest()
    st.get_best_server()
    global LATEST_SPEED
    LATEST_SPEED = {"download_mbps": round(st.download() / 1_000_000, 2),
                    "upload_mbps": round(st.upload() / 1_000_000, 2),
                    "ping_ms": round(st.results.ping, 1),
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M")}
    return LATEST_SPEED


def speed_loop():
    while True:
        try:
            run_speedtest()
        except Exception:
            pass
        time.sleep(1800)


if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    threading.Thread(target=speed_loop, daemon=True).start()


def find_files(query, root="C:\\", limit=100):
    query_l = query.lower()
    results = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith("$")]
        for fn in filenames:
            if query_l in fn.lower():
                results.append({"name": fn, "path": os.path.join(dirpath, fn), "dir": dirpath})
                if len(results) >= limit:
                    return results, True
    return results, False


# ===================== BAGO: MULTI-ENGINE SEARCH + OFFLINE LEARNING =====================
# Sabay-sabay magse-search sa lahat ng engine na suportado ng ddgs. Pagsasamahin ang resulta,
# tatanggalin ang doble, at uunahin ang website na lumabas sa pinakamaraming engine.
def _detect_engines():
    """Kunin ang LAHAT ng text search engine na suportado ng naka-install na ddgs (nagbabago kada version)."""
    try:
        from ddgs.engines import ENGINES
        names = sorted(ENGINES.get("text", {}).keys())
        if names:
            return names
    except Exception:
        pass
    return ["duckduckgo", "brave", "yahoo", "mojeek", "startpage", "wikipedia"]


SEARCH_ENGINES = _detect_engines()
PER_ENGINE = 4                      # ilang resulta ang kukunin bawat engine
LEARN_INTERVAL = 300                # kada 5 minuto, titingnan kung may internet na para sa naka-pilang research

# BAGO (v10): curriculum para sa "mag-aral ka" — pag-aaralan sa background at ise-save sa Knowledge Center
STUDY_TOPICS = [
    # Cybersecurity / ethical hacking (para sa sariling network at lab)
    "penetration testing methodology phases", "nmap scan types explained", "wireshark display filters cheat sheet",
    "OWASP Top 10 explained", "Windows 11 security hardening checklist", "home router security hardening",
    "WPA2 vs WPA3 security differences", "Kali Linux tools overview for beginners", "incident response basics steps",
    # Networking
    "OSI model troubleshooting bottom up", "subnetting explained with examples", "VLAN configuration Cisco basics",
    "OSPF routing basics", "DNS troubleshooting commands Windows", "TCP vs UDP differences",
    # Full-stack
    "React TypeScript best practices", "Flask REST API security best practices", "SQL injection prevention parameterized queries",
    "Git workflow basics branching",
    # AI engineering
    "retrieval augmented generation RAG best practices", "Ollama API documentation", "prompt engineering techniques local LLM",
    "embeddings cosine similarity explained", "AI agent tool calling design",
]

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PENDING_FILE = os.path.join(BACKEND_DIR, "pending_research.json")
PENDING_LOCK = threading.Lock()
KB_LOCK = threading.Lock()          # iwas sabay na pagsulat sa knowledge.json (chat + background learning)
_ONLINE = {"t": 0.0, "v": False}


def is_online():
    """Mabilis na check kung may internet (naka-cache ng 30 segundo)."""
    now = time.time()
    if now - _ONLINE["t"] < 30:
        return _ONLINE["v"]
    v = False
    for host in (("1.1.1.1", 443), ("8.8.8.8", 443)):
        try:
            socket.create_connection(host, timeout=2).close()
            v = True
            break
        except OSError:
            continue
    _ONLINE.update(t=now, v=v)
    return v


# BAGO (v9): para sa mga tanong tungkol sa PINAKABAGO — uunahin ang resulta ng nakaraang taon + balita
FRESH_WORDS = ("latest", "newest", "recent", "update", "updates", "news", "current", "release", "patch",
               "version", "build", "today", "this year", "bago", "pinakabago", "ngayon", "balita", "kasalukuyan",
               "kailan lalabas", "lumabas na", "upcoming", "2025", "2026", "2027")
NEWS_ENGINES = ["bing", "duckduckgo", "yahoo"]


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def wants_fresh(text):
    t = (text or "").lower()
    return any(w in t for w in FRESH_WORDS)


def _search_one(engine, query, n, timelimit=None, category="text"):
    from ddgs import DDGS
    label = engine if category == "text" else f"news:{engine}"
    try:
        d = DDGS(timeout=8)
        fn = d.news if category == "news" else d.text
        return label, (fn(query, max_results=n, backend=engine, timelimit=timelimit) or [])
    except Exception as e:
        if "no results" not in str(e).lower():
            print(f"  [{label}] error: {str(e)[:100]}", flush=True)
        return label, []


def web_search(query, n=4, fresh=False):
    from ddgs import DDGS  # noqa: F401  (para lumabas agad ang ImportError kung hindi naka-install)
    year = str(datetime.now().year)
    if fresh and year not in query:
        query = f"{query} {year}"                      # hal. "project zomboid update 2026"
    jobs = [(e, query, PER_ENGINE, "y" if fresh else None, "text") for e in SEARCH_ENGINES]
    if fresh:
        jobs += [(e, query, PER_ENGINE, "m", "news") for e in NEWS_ENGINES]
    merged = {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        for engine, results in pool.map(lambda j: _search_one(*j), jobs):
            for rank, r in enumerate(results):
                url = r.get("href") or r.get("url") or ""
                if not url.startswith("http"):
                    continue
                key = url.split("#")[0].rstrip("/").lower()
                item = merged.setdefault(key, {"title": r.get("title", ""), "url": url,
                                               "engines": set(), "best": rank})
                item["engines"].add(engine)
                item["best"] = min(item["best"], rank)
    ranked = sorted(merged.values(), key=lambda x: (-len(x["engines"]), x["best"]))
    used = sorted({e for x in merged.values() for e in x["engines"]})
    print(f"SEARCH '{query}'{' [FRESH]' if fresh else ''}: {len(merged)} resulta mula sa {len(used)} engine "
          f"({', '.join(used) or 'none'})", flush=True)

    # doble ng kailangan, para may reserba kung may website na hindi mabasa
    out = [{"title": x["title"], "url": x["url"], "engines": sorted(x["engines"])} for x in ranked[:n * 2]]
    if fresh and len(out) < n:
        # kaunti ang bagong resulta — dagdagan ng normal na search (nasa unahan pa rin ang mga bago)
        print("SEARCH: few fresh results — adding a normal search", flush=True)
        seen_urls = {o["url"].split("#")[0].rstrip("/").lower() for o in out}
        for extra in web_search(query, n, fresh=False):
            if extra["url"].split("#")[0].rstrip("/").lower() not in seen_urls:
                out.append(extra)
    return out[:n * 2]


def kb_add(text, source):
    with KB_LOCK:
        return knowledge.add_text(text, source=source)


# ===================== BAGO: PERMANENTENG MEMORYA NG USAPAN =====================
# 1) chat_log.jsonl  — buong record ng bawat usapan (para sa iyo; hindi nawawala kahit isara ang THRYX)
# 2) Knowledge Center — bawat usapan ay sine-save din bilang "[Usapan noong ...]" para mahanap ni THRYX
# 3) memory_facts.json — mga bagay na sinabi mong "tandaan mo: ..." (laging kasama sa bawat sagot)
REMEMBER_CHATS = True
CHAT_LOG = os.path.join(BACKEND_DIR, "chat_log.jsonl")
FACTS_FILE = os.path.join(BACKEND_DIR, "memory_facts.json")
MAX_FACTS_IN_PROMPT = 40
HISTORY_TURNS = 12               # ilang huling message ang ipapadala sa model bilang konteksto
FACTS_LOCK = threading.Lock()
REPLY_MARKERS = ("\n\n📚", "\n\n🧠", "\n\n🔌", "\n\n⚙️", "\n\n⚠️ Hindi na-save", "\n\n🔗")


def clean_reply(text):
    """Tanggalin ang mga dagdag na tala (sources, action logs) — para sa history at memorya."""
    text = text or ""
    for mk in REPLY_MARKERS:
        if mk in text:
            text = text[:text.index(mk)]
    return text.strip()


def _save_chat_to_kb(entry):
    try:
        kb_add(f"[Usapan noong {entry['time']}]\nRay: {entry['user']}\nTHRYX: {entry['thryx'][:1500]}",
               source="chat")
    except Exception as e:
        print("MEMORY save error:", repr(e), flush=True)


def log_chat(user_msg, reply):
    reply = clean_reply(reply)
    if not reply or reply.startswith("⚠️") or reply == "(No reply.)":
        return
    entry = {"time": datetime.now().strftime("%Y-%m-%d %H:%M"), "user": user_msg, "thryx": reply}
    try:
        with open(CHAT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as e:
        print("CHAT LOG error:", repr(e), flush=True)
    if REMEMBER_CHATS:
        # sa background, para hindi bumagal ang sagot
        threading.Thread(target=_save_chat_to_kb, args=(entry,), daemon=True).start()


def load_facts():
    try:
        with open(FACTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def add_fact(fact):
    with FACTS_LOCK:
        facts = load_facts()
        if fact.lower() not in [x["fact"].lower() for x in facts]:
            facts.append({"time": datetime.now().strftime("%Y-%m-%d %H:%M"), "fact": fact})
            with open(FACTS_FILE, "w", encoding="utf-8") as f:
                json.dump(facts, f, ensure_ascii=False, indent=2)
        return len(facts)


def forget_fact(text):
    with FACTS_LOCK:
        facts = load_facts()
        keep = [x for x in facts if text.lower() not in x["fact"].lower()]
        with open(FACTS_FILE, "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False, indent=2)
        return len(facts) - len(keep)


def facts_block():
    facts = load_facts()[-MAX_FACTS_IN_PROMPT:]
    if not facts:
        return ""
    return ("PERMANENTENG MEMORYA — mga bagay na pinatandaan ni Ray (totoo ang mga ito, gamitin kapag kaugnay):\n"
            + "\n".join(f"- {x['fact']} (sinabi noong {x['time']})" for x in facts))


def _read_pending():
    try:
        with open(PENDING_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _write_pending(items):
    with open(PENDING_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def add_pending(topic):
    """Offline: ilista ang topic para i-research pagbalik ng internet."""
    with PENDING_LOCK:
        items = _read_pending()
        if topic.lower() not in [t.lower() for t in items]:
            items.append(topic)
            _write_pending(items)
        return len(items)


def remove_pending(topic):
    with PENDING_LOCK:
        _write_pending([t for t in _read_pending() if t.lower() != topic.lower()])


def learn_loop():
    """Background: kapag may internet na, ire-research ang lahat ng naka-pila at ise-save sa Knowledge Center."""
    time.sleep(20)
    while True:
        try:
            pending = _read_pending()
            if pending and is_online():
                print(f"LEARN: internet is back — researching {len(pending)} queued topics", flush=True)
                for topic in pending:
                    gathered, sources, err, saved = research(topic, n=AUTO_RESEARCH_PAGES)
                    print("LEARN:", topic, "->", sources or err, flush=True)
                    if saved or (err and err.startswith("No results")):
                        remove_pending(topic)
                    if not is_online():
                        break
        except Exception as e:
            print("LEARN error:", repr(e), flush=True)
        time.sleep(LEARN_INTERVAL)


def fetch_text(url, limit=4000):
    from bs4 import BeautifulSoup
    r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    if "pdf" in r.headers.get("Content-Type", "").lower() or url.lower().split("?")[0].endswith(".pdf"):
        from pypdf import PdfReader          # BAGO (v11): kayang basahin ang PDF link
        reader = PdfReader(BytesIO(r.content))
        text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
        return " ".join(text.split())[:limit]
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    return " ".join(soup.get_text(separator=" ").split())[:limit]


# ===================== BAGO (v13): YOUTUBE — "panonood" gamit ang subtitles/captions =====================
YOUTUBE_RE = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})")
YT_LANGS = ["tl", "fil", "en", "en-US", "en-GB"]      # unahin ang Tagalog, tapos English


def _yt_title(url):
    try:
        r = requests.get("https://www.youtube.com/oembed", params={"url": url, "format": "json"}, timeout=8)
        if r.ok:
            j = r.json()
            return j.get("title", ""), j.get("author_name", "")
    except Exception:
        pass
    return "", ""


def _yt_via_transcript_api(video_id):
    from youtube_transcript_api import YouTubeTranscriptApi
    api = YouTubeTranscriptApi()
    try:
        fetched = api.fetch(video_id, languages=YT_LANGS)
    except Exception:
        fetched = next(iter(api.list(video_id))).fetch()     # kahit anong wika na meron
    return " ".join(sn.text.replace("\n", " ") for sn in fetched).strip()


def _parse_subs(raw, ext):
    if ext == "json3":
        j = json.loads(raw)
        return " ".join("".join(sg.get("utf8", "") for sg in ev.get("segs", []))
                        for ev in j.get("events", []) if ev.get("segs")).replace("\n", " ")
    lines = []
    for line in raw.splitlines():                              # vtt / srt
        if "-->" in line or not line.strip() or line.strip().isdigit() or line.startswith(("WEBVTT", "Kind:", "Language:")):
            continue
        clean = re.sub(r"<[^>]+>", "", line).strip()
        if clean and (not lines or lines[-1] != clean):
            lines.append(clean)
    return " ".join(lines)


def _yt_via_ytdlp(url):
    import yt_dlp
    opts = {"skip_download": True, "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    for pool in (info.get("subtitles") or {}, info.get("automatic_captions") or {}):
        langs = [l for l in YT_LANGS if l in pool] + [l for l in pool if l.startswith("en")] + list(pool)
        for lang in langs:
            fmts = {f.get("ext"): f.get("url") for f in pool.get(lang, [])}
            for ext in ("json3", "vtt", "srv1", "srt"):
                if fmts.get(ext):
                    raw = requests.get(fmts[ext], timeout=15).text
                    text = _parse_subs(raw, "json3" if ext == "json3" else "vtt")
                    if len(text) > 80:
                        return text, info.get("title", ""), info.get("uploader", ""), info.get("description", "")
    return "", info.get("title", ""), info.get("uploader", ""), info.get("description", "")


def youtube_transcript(url):
    """Ibalik ang (text, title, channel) ng YouTube video, o mag-raise ng error kung wala talaga."""
    vid = YOUTUBE_RE.search(url).group(1)
    title, channel = _yt_title(url)
    errors = []
    try:
        text = _yt_via_transcript_api(vid)
        if len(text) > 80:
            print(f"YOUTUBE (transcript-api): {vid} — {len(text)} chars", flush=True)
            return text, title, channel
    except ImportError:
        errors.append("youtube-transcript-api is not installed")
    except Exception as e:
        errors.append(f"transcript-api: {str(e)[:80]}")
    try:
        text, t2, ch2, desc = _yt_via_ytdlp(url)
        title, channel = title or t2, channel or ch2
        if len(text) > 80:
            print(f"YOUTUBE (yt-dlp): {vid} — {len(text)} chars", flush=True)
            return text, title, channel
        if desc and len(desc) > 200:                       # walang captions — description na lang
            print(f"YOUTUBE: no captions, using description — {vid}", flush=True)
            return "[WALANG SUBTITLES — description lang ng video ang nabasa]\n" + desc, title, channel
    except ImportError:
        errors.append("yt-dlp is not installed")
    except Exception as e:
        errors.append(f"yt-dlp: {str(e)[:80]}")
    raise RuntimeError("; ".join(errors) or "no subtitles")


def _best_parts(text, question, window=1500, k=2):
    """Para sa mahabang video: kunin ang simula + mga bahaging pinakakaugnay ng tanong."""
    parts = [text[i:i + window] for i in range(0, len(text), window)]
    if len(parts) <= 3:
        return text[:4500]
    qs = _stems(question)
    ranked = sorted(range(1, len(parts)), key=lambda i: -len(qs & _stems(parts[i])))[:k]
    return "\n...\n".join([parts[0]] + [parts[i] for i in sorted(ranked)])


# BAGO (v11): kapag nag-send si Ray ng link, babasahin ito ni THRYX at ise-save sa Knowledge Center
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
MAX_LINKS_PER_MESSAGE = 3


def read_links(user_msg):
    """Ibalik: (context para sa model, mga na-save na URL, mga hindi nabasa)."""
    ctx, saved_urls, failed = [], [], []
    for url in URL_RE.findall(user_msg or "")[:MAX_LINKS_PER_MESSAGE]:
        url = url.rstrip(".,!?")
        if YOUTUBE_RE.search(url):                                   # BAGO (v13): YouTube video
            try:
                text, title, channel = youtube_transcript(url)
            except Exception as e:
                print("YOUTUBE error:", url, "->", repr(e), flush=True)
                failed.append(url)
                continue
            head = f"YouTube video: \"{title or 'untitled'}\"" + (f" by {channel}" if channel else "")
            ctx.append(f"{head} ({url}) — transcript/subtitles, binasa noong {today_str()}:\n"
                       f"{_best_parts(text, user_msg)}")
            entry = f"[YouTube na ibinigay ni Ray | {today_str()}] {head} {url}\n{text[:60000]}"
            threading.Thread(target=kb_add, args=(entry, url), daemon=True).start()   # background, para mabilis
            saved_urls.append(url)
            continue
        try:
            text = fetch_text(url, limit=8000)
        except Exception as e:
            print("LINK error:", url, "->", repr(e), flush=True)
            failed.append(url)
            continue
        if len(text) < 80:              # hal. YouTube/Facebook/login page — halos walang mababasang text
            failed.append(url)
            continue
        ctx.append(f"LAMAN NG LINK NA IBINIGAY NI RAY ({url}), binasa noong {today_str()}:\n{text[:3500]}")
        try:
            kb_add(f"[Link na ibinigay ni Ray | {today_str()}] {url}\n{text}", source=url)
            saved_urls.append(url)
        except Exception as e:
            print("LINK save error:", repr(e), flush=True)
        print("LINK read:", url, f"({len(text)} chars)", flush=True)
    return ctx, saved_urls, failed


def research(topic, n=4, fresh=False):
    # BAGO: malinaw na error sa bawat hakbang (search -> basa ng site -> save sa Knowledge Center)
    gathered, sources, saved = [], [], 0
    try:
        hits = web_search(topic, n, fresh=fresh)
    except ImportError as e:
        return [], [], (f"Missing package ({e}). Install it with: "
                        ".\\.venv\\Scripts\\python.exe -m pip install ddgs beautifulsoup4"), 0
    except Exception as e:
        if "no results" in str(e).lower():     # ganito mag-report ang ddgs kapag walang nahanap
            hits = []
        else:
            print("RESEARCH search error:", repr(e), flush=True)
            return [], [], f"Search failed: {e}", 0
    print(f"RESEARCH '{topic}': {len(hits)} resulta mula sa search", flush=True)
    if not hits:
        return [], [], "No results: the search returned nothing (no internet, or blocked by a VPN).", 0
    errors = []
    for h in hits:
        if len(gathered) >= n:
            break
        try:
            text = fetch_text(h["url"])
        except Exception as e:
            print("RESEARCH fetch error:", h["url"], "->", repr(e), flush=True)
            errors.append(f"{h['url']}: {e}")
            continue
        if not text:
            continue
        gathered.append(f"Mula sa {h['title']} ({h['url']}) — nakalap noong {today_str()}:\n{text[:1500]}")
        sources.append(h["url"])
        try:
            kb_add(f"[Research: {topic} | nakalap noong {today_str()}] mula sa {h['url']}\n{text}", source=h["url"])
            saved += 1
        except Exception as e:
            print("RESEARCH knowledge save error:", repr(e), flush=True)
    if not gathered:
        return [], [], "Found sites but could not read their content: " + "; ".join(errors[:2]), 0
    return gathered, sources, None, saved


def open_app(target):
    t = (target or "").strip()
    if not t:
        return {"error": "no target given"}
    t = APP_MAP.get(t.lower(), t)
    if t.startswith("http") or t.endswith(":"):
        os.startfile(t)
        return {"ok": True, "opened": t}
    if os.path.exists(t):
        os.startfile(t)
        return {"ok": True, "opened": t}
    if t.lower().endswith((".bat", ".cmd", ".ps1", ".lnk", ".msi", ".com")):
        try:
            os.startfile(t)
            return {"ok": True, "opened": t}
        except Exception as e:
            return {"error": f"cannot open {t}: {e}"}
    if "." in t and " " not in t and not t.lower().endswith(".exe"):
        os.startfile("https://" + t)
        return {"ok": True, "opened": "https://" + t}
    if t.lower().endswith(".exe"):
        try:
            subprocess.Popen([t])
            return {"ok": True, "opened": t}
        except Exception:
            try:
                subprocess.Popen(["cmd", "/c", "start", "", t], shell=False)
                return {"ok": True, "opened": t}
            except Exception as e:
                return {"error": str(e)}
    try:
        subprocess.Popen([t])
        return {"ok": True, "opened": t}
    except Exception:
        url = "https://www.google.com/search?q=" + requests.utils.quote(t)
        os.startfile(url)
        return {"ok": True, "opened": url, "note": "web search"}


def close_app(target):
    t = (target or "").strip().lower()
    exe = CLOSE_MAP.get(t)
    if not exe:
        return {"error": f"unknown app: {target}"}
    try:
        r = subprocess.run(["taskkill", "/IM", exe, "/F"], capture_output=True, text=True)
        if r.returncode == 0:
            return {"ok": True, "closed": exe}
        return {"error": (r.stderr or r.stdout or "could not close it").strip()}
    except Exception as e:
        return {"error": str(e)}


def exec_tool(name, args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if name == "find_files":
        results, trunc = find_files(args.get("query", ""))
        return {"count": len(results), "results": [r["path"] for r in results[:10]], "truncated": trunc}
    if name == "open_app":
        return open_app(args.get("target", ""))
    if name == "close_app":
        return close_app(args.get("target", ""))
    return {"error": f"unknown tool {name}"}


def parse_command(msg):
    m = (msg or "").strip()
    low = m.lower()

    # BAGO (v10): "mag-aral ka" — ipipila ang curriculum para pag-aralan sa background
    if low.rstrip("!. ") in ("mag-aral ka", "mag aral ka", "mag-aral ka na", "study", "study mode", "aral"):
        return "study", "all"

    # BAGO: "tandaan mo: ..." / "kalimutan mo: ..."
    for kw in ["tandaan mo na ", "tandaan mo: ", "tandaan mo:", "tandaan mo ", "tandaan: ",
               "alalahanin mo na ", "alalahanin mo ", "remember that ", "remember: "]:
        if low.startswith(kw):
            fact = m[len(kw):].strip()
            if fact:
                return "remember", fact
    for kw in ["kalimutan mo ang ", "kalimutan mo: ", "kalimutan mo:", "kalimutan mo ", "forget that ", "forget: "]:
        if low.startswith(kw):
            what = m[len(kw):].strip().rstrip("?.! ")
            if what:
                return "forget", what

    # BAGO: RESEARCH command — kapag NAGSISIMULA lang ang message sa research verb.
    # Dati, kahit saan lumabas ang salitang "research" ay itinuturing na command, at ginagawang
    # topic ang buong pangungusap (kaya "No results found").
    research_kw = ["mag-research ka tungkol sa ", "mag-research tungkol sa ", "mag-research ka ng ",
                   "mag-research ng ", "mag-research ka ", "mag-research ",
                   "i-research mo ang ", "i-research mo ", "i-research ang ", "i-research ",
                   "paki-research ang ", "paki-research ", "pakiresearch ",
                   "saliksikin mo ang ", "saliksikin ang ", "saliksikin mo ", "saliksikin ",
                   "research about ", "research on ", "research tungkol sa ", "research: ", "research "]
    for kw in research_kw:
        if low.startswith(kw):
            topic = m[len(kw):].strip().rstrip("?.! ")
            for pre in ["ang ", "tungkol sa ", "about ", "ng "]:
                if topic.lower().startswith(pre):
                    topic = topic[len(pre):].strip()
            if topic:
                return "research", " ".join(topic.split()[:12])   # max 12 salita para sa search

    open_kw = ["buksan mo ang ", "buksan ang ", "buksan mo ", "buksan ", "ibukas mo ang ",
               "i-open mo ang ", "i-open ang ", "pakibuksan ang ", "pakibuksan ", "open the ", "open "]
    close_kw = ["isara mo ang ", "isara ang ", "isara mo ", "isara ", "patayin mo ang ",
                "patayin ang ", "i-close mo ang ", "close the ", "close "]
    find_kw = ["hanapin mo ang ", "hanapin ang ", "hanapin mo ", "hanapin ", "saan ang ",
               "nasaan ang ", "find the ", "find "]
    for kw in open_kw:
        if low.startswith(kw):
            return "open", m[len(kw):].strip().rstrip("?.! ")
    for kw in close_kw:
        if low.startswith(kw):
            return "close", m[len(kw):].strip().rstrip("?.! ")
    for kw in find_kw:
        if low.startswith(kw):
            return "find", m[len(kw):].strip().rstrip("?.! ")
    return None, None


# BAGO (v8): linisin ang sagot ng model bago ipakita
_FAKE_STATUS = re.compile(r"^\s*\[[^\]]{3,80}(\.\.\.|…)?\]\s*$")


def sanitize_reply(text):
    lines = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*\**THRYX\**\s*:\s*", "", line)          # tanggalin ang "THRYX:" sa simula
        line = re.sub(r"^\s*\[[A-Za-z][^\]]{2,60}\.\.\.\]\s*", "", line)  # "[System recalibrating...] ..." sa simula
        if _FAKE_STATUS.match(line) and not re.match(r"^\s*\[\d+\]\s*$", line):
            continue                                                    # buong linya na kunwaring status
        lines.append(line)
    out = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


# Mga nakaraang usapan ay gagamitin LANG kapag ikaw mismo ang nagtanong tungkol sa dati ninyong usapan.
# (Para hindi bumalik-balik ang mga lumang maling sagot.)  Hindi rin gagamitin ang usapan bago ang cutoff.
CHAT_MEMORY_SINCE = "2026-11-27 23:00"
RECALL_WORDS = ("naalala", "natatandaan", "tanda mo", "dati", "kahapon", "nakaraan", "pinag-usapan", "pinagusapan",
                "sinabi ko", "sinabi mo", "nung isang", "noong", "remember", "last time", "before", "earlier", "we talked")


def _allow_chat_memory(query, hit):
    text = hit.get("text", "") or ""
    if not text.startswith("[Usapan noong"):
        return True
    when = text[len("[Usapan noong "):len("[Usapan noong ") + 16]
    if when < CHAT_MEMORY_SINCE:
        return False
    q = (query or "").lower()
    return any(w in q for w in RECALL_WORDS)


def kb_lookup(user_msg):
    """Hanapin sa Knowledge Center; ibabalik lang ang may sapat na kaugnayan (score >= KB_MIN_SCORE)."""
    try:
        with KB_LOCK:
            hits = knowledge.search(user_msg, top_k=3)
    except Exception as e:
        print("KB search error:", repr(e), flush=True)
        hits = []
    # makikita mo sa backend terminal kung anong Knowledge text ang lumabas at gaano kalapit (score)
    if hits:
        print("KB hits:", [(round(float(h.get("score", 0)), 2), h.get("text", "")[:60].replace("\n", " "))
                           for h in hits], flush=True)
    strong = [h for h in hits if _kb_relevant(user_msg, h) and _allow_chat_memory(user_msg, h)]
    if hits and not strong:
        print("KB: nothing relevant — not included.", flush=True)
    return strong


# BAGO (v7): ang score lang ay hindi sapat — "ano ang pangalan ko?" ay nakakuha ng 0.69 sa
# "ang gusto ko ay adobo pagkain". Kailangan ngayon na may PAREHONG makabuluhang salita.
KB_SURE_SCORE = 0.80      # kapag ganito kataas, tanggap na kahit walang parehong salita
STOPWORDS = set("""
ang ng mga sa si ni kay ay at o na nang pa po ko mo ka ako ikaw siya kami tayo kayo sila
ano sino saan kailan paano bakit baket pano ilan alin yung yun iyon ito iyan dito diyan
ba naman lang din rin daw raw pala kasi para kung kapag pag may wala hindi oo opo
the a an is are was were be to of and or in on at for with my me i you your it this that
what who where when how why which do does did can could please about from
""".split())


def _stems(text):
    words = re.findall(r"[a-zA-Z0-9ñÑ]+", (text or "").lower())
    return {w[:4] for w in words if len(w) >= 4 and w not in STOPWORDS}


def _kb_relevant(query, hit):
    score = float(hit.get("score", 0) or 0)
    if score >= KB_SURE_SCORE:
        return True
    if score < KB_MIN_SCORE:
        return False
    return bool(_stems(query) & _stems(hit.get("text", "")))


def plan_search(user_msg):
    """BAGO: tinatanong muna ang model kung kailangan ng internet research, at kung ano ang search query."""
    if len(user_msg.split()) < AUTO_MIN_WORDS:
        return None
    prompt = [
        {"role": "system", "content":
            "Ikaw ay search planner. Basahin ang mensahe ng user. Kung kailangan ng impormasyon mula sa internet "
            "para masagot ito nang tama (technical na tanong, cybersecurity, networking, coding, tools, commands, "
            "facts, balita), isagot ang ISANG maikling search query sa English (hanggang 8 salita). "
            "Kung HINDI kailangan (pagbati, pasasalamat, personal na tanong tungkol kay Ray o sa usapan, "
            "utos o instruction kung paano ka dapat kumilos), isagot lang ang: WALA. "
            f"Petsa ngayon: {today_str()}. Kung tungkol sa pinakabago, update, version o balita ang tanong, "
            f"isama ang taon {datetime.now().year} sa query. "
            "Query o WALA lang ang isasagot mo, walang paliwanag."},
        {"role": "user", "content": user_msg},
    ]
    out, err = ask_ollama(prompt, temperature=0, max_tokens=24)
    if err or not out:
        return None
    query = out.strip().splitlines()[0].strip().strip('"\'`').strip()
    if (not query or "WALA" in query.upper() or len(query) > 100 or len(query.split()) > 10
            or re.search(r"(?i)\b(understood|i'll|i will|sige|okay)\b", query) or query.endswith((".", "!"))):
        return None
    return query


def build_messages(history, user_msg, agent_key, strong=None, web_ctx=None, offline=False, failed_links=None):
    agent = AGENTS.get(agent_key, AGENTS["thryx"])
    # BAGO: iisang system message lang sa unahan (may mga model na nag-e-error kapag higit sa isa)
    system_parts = [agent["system"],
                    f"PETSA NGAYON: {today_str()}. Ang sarili mong kaalaman ay maaaring luma na (hanggang 2024–2025 lang). "
                    "Para sa mga bagay na nagbabago (updates, version, balita, presyo), ang RESULTA NG WEB RESEARCH ang "
                    "paniwalaan, at banggitin ang petsa o version. Kapag luma ang impormasyong hawak mo, sabihin iyon."]
    if LATEST_SPEED:
        s = LATEST_SPEED
        system_parts.append(
            f"Internet speed: download {s['download_mbps']} Mbps, upload {s['upload_mbps']} Mbps, ping {s['ping_ms']} ms ({s['time']}).")
    if strong is None:
        strong = kb_lookup(user_msg)
    if offline:
        system_parts.append(
            "OFFLINE MODE: Walang internet ngayon. Sumagot gamit ang Knowledge Center at sariling kaalaman. "
            "Kung hindi ka sigurado, sabihin iyon nang tapat — ire-research ito awtomatiko pagbalik ng internet.")
    if web_ctx:
        system_parts.append(
            "RESULTA NG WEB RESEARCH (kakakalap lang para sa tanong na ito; gamitin bilang basehan):\n\n"
            + "\n\n".join(web_ctx))
    if failed_links:
        system_parts.append("HINDI MO NABASA ang mga link na ito (naka-block, walang text, o offline): "
                            + ", ".join(failed_links) + ". Sabihin kay Ray nang maikli na hindi mo ito mabuksan, "
                            "at HUWAG hulaan ang laman nito.")
    if LAST_SOURCES:
        system_parts.append("MGA PINAGKUNAN ng huli mong sagot (ibigay LANG kapag tinanong ni Ray kung saan mo nakuha): "
                            + ", ".join(LAST_SOURCES))
    if strong:
        ctx = "\n\n".join(f"- {h['text']}" for h in strong)
        system_parts.append(
            "Sanggunian mula sa Knowledge Center. Gamitin LANG kung talagang kaugnay ng tanong; "
            "kung walang kaugnayan, balewalain ito at huwag pagbatayan ng imbentong sagot:\n\n" + ctx)
    fb = facts_block()           # BAGO (v7): nasa dulo para mas mapansin ng model
    if fb:
        system_parts.append(fb)
    messages = [{"role": "system", "content": "\n\n".join(system_parts)}]
    # BAGO: huling HISTORY_TURNS message lang, walang action logs/error, para hindi mapuno ang context ng model
    for mm in history[-HISTORY_TURNS:]:
        role = "assistant" if mm.get("role") == "thryx" else "user"
        content = clean_reply(mm.get("text", "")) if role == "assistant" else (mm.get("text", "") or "").strip()
        if not content or content.startswith("⚠️") or content.startswith("[Hindi maabot"):
            continue
        messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_msg})
    return messages


@app.route("/health")
def health():
    # BAGO: may "model_installed" — true kung nasa Ollama ang MODEL, false kung wala, null kung patay ang Ollama
    return {"status": "ok", "model": MODEL, "model_installed": model_installed(), "knowledge": knowledge.count(),
            "online": is_online(), "pending_research": len(_read_pending())}


@app.route("/memory")
def memory_view():
    # BAGO: tingnan ang permanenteng memorya ni THRYX
    chats = 0
    try:
        with open(CHAT_LOG, "r", encoding="utf-8") as f:
            chats = sum(1 for _ in f)
    except Exception:
        pass
    return jsonify({"facts": load_facts(), "saved_chats": chats, "knowledge_chunks": knowledge.count()})


# ===================== BAGO (v14): DASHBOARD PAGES =====================
@app.route("/system/status")
def system_status_route():
    return jsonify(monitors.system_status())


@app.route("/security/status")
def security_status_route():
    return jsonify(monitors.security_status())


@app.route("/security/quick-scan", methods=["POST"])
def security_quick_scan():
    return jsonify(monitors.start_quick_scan())


@app.route("/security/update-signatures", methods=["POST"])
def security_update_signatures():
    return jsonify(monitors.update_signatures())


@app.route("/network/status")
def network_status_route():
    data = dict(monitors.network_status())
    data["online"] = is_online()
    data["speed"] = LATEST_SPEED or None
    return jsonify(data)


@app.route("/network/devices")
def network_devices_route():
    return jsonify(monitors.lan_devices(sweep=request.args.get("sweep") == "1"))


def _kb_items():
    with KB_LOCK:
        return knowledge._load()


def _source_kind(src):
    src = str(src or "")
    if src == "chat":
        return "Chat"
    if src == "manual":
        return "Added by you"
    if "youtube.com" in src or "youtu.be" in src:
        return "YouTube"
    if src.startswith("http"):
        return "Website"
    return "File"


@app.route("/knowledge/sources")
def knowledge_sources():
    counts = {}
    for it in _kb_items():
        src = it.get("source", "?")
        counts[src] = counts.get(src, 0) + 1
    rows = [{"source": k, "chunks": v, "kind": _source_kind(k)} for k, v in counts.items()]
    rows.sort(key=lambda r: -r["chunks"])
    kinds = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + r["chunks"]
    return jsonify({"total": sum(counts.values()), "kinds": kinds, "sources": rows[:150]})


@app.route("/knowledge/search")
def knowledge_search_route():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"results": []})
    try:
        with KB_LOCK:
            hits = knowledge.search(q, top_k=6)
    except Exception as e:
        return jsonify({"error": str(e)[:200], "results": []})
    return jsonify({"results": [{"text": h["text"][:600], "source": h.get("source"),
                                 "score": round(float(h.get("score", 0)), 2)} for h in hits]})


@app.route("/knowledge/delete-source", methods=["POST"])
def knowledge_delete_source():
    src = (request.get_json(force=True) or {}).get("source")
    if not src:
        return jsonify({"error": "no source given"}), 400
    with KB_LOCK:
        items = knowledge._load()
        keep = [it for it in items if it.get("source") != src]
        knowledge._save(keep)
    return jsonify({"removed": len(items) - len(keep), "total": len(keep)})


@app.route("/memory/fact", methods=["POST"])
def memory_add_fact():
    fact = ((request.get_json(force=True) or {}).get("fact") or "").strip()
    if not fact:
        return jsonify({"error": "empty fact"}), 400
    return jsonify({"total": add_fact(fact), "facts": load_facts()})


@app.route("/memory/fact/delete", methods=["POST"])
def memory_delete_fact():
    fact = ((request.get_json(force=True) or {}).get("fact") or "").strip()
    with FACTS_LOCK:
        facts = load_facts()
        keep = [x for x in facts if x["fact"] != fact]
        with open(FACTS_FILE, "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False, indent=2)
    return jsonify({"removed": len(facts) - len(keep), "facts": keep})


@app.route("/study", methods=["POST"])
def study_route():
    for topic in STUDY_TOPICS:
        add_pending(topic)
    return jsonify({"queued": len(STUDY_TOPICS), "pending": _read_pending()})


@app.route("/research/pending")
def research_pending():
    # BAGO: listahan ng mga topic na naghihintay ng internet
    return jsonify({"online": is_online(), "pending": _read_pending()})


@app.route("/")
def home():
    return health()


@app.route("/agents")
def agents():
    return jsonify([{"key": k, "name": v["name"]} for k, v in AGENTS.items()])


@app.route("/network/speedtest", methods=["POST"])
def net_speedtest():
    try:
        return jsonify(run_speedtest())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/knowledge/count")
def kb_count():
    return jsonify({"total": knowledge.count()})


@app.route("/ingest", methods=["POST"])
def ingest():
    data = request.get_json(force=True)
    text = data.get("text", "")
    if not text.strip():
        return jsonify({"error": "empty"}), 400
    added = kb_add(text, data.get("source", "manual"))
    return jsonify({"added": added, "total": knowledge.count()})


@app.route("/ingest-file", methods=["POST"])
def ingest_file():
    if "file" not in request.files:
        return jsonify({"error": "no file uploaded"}), 400
    f = request.files["file"]
    name = f.filename or "upload"
    try:
        if name.lower().endswith(".pdf"):
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(f.read()))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        else:
            text = f.read().decode("utf-8", errors="ignore")
    except Exception as e:
        return jsonify({"error": f"cannot read the file: {e}"}), 400
    if not text.strip():
        return jsonify({"error": "no text found in the file"}), 400
    added = kb_add(text, source=name)
    return jsonify({"added": added, "total": knowledge.count(), "source": name})


@app.route("/chat/agent", methods=["POST"])
def chat_agent():
    global LAST_SOURCES
    data = request.get_json(force=True)
    user_msg = data.get("message", "")
    actions = []

    cmd, target = parse_command(user_msg)

    if cmd == "study":
        for topic in STUDY_TOPICS:
            add_pending(topic)
        n = len(_read_pending())
        print(f"STUDY: {n} topics in queue", flush=True)
        return jsonify({"reply": f"📖 Okay. I'll study {len(STUDY_TOPICS)} topics in cybersecurity, networking, "
                                 f"full-stack and AI engineering while online ({n} in the queue). I'll do it in the "
                                 "background — you can keep talking to me. Track progress in the Knowledge Center.",
                        "actions": []})

    if cmd == "remember" and target:
        total = add_fact(target)
        print("MEMORY remember:", target, flush=True)
        return jsonify({"reply": f"🧠 Okay, I'll remember: \"{target}\"\n({total} fact{'s' if total != 1 else ''} in my permanent memory.)",
                        "actions": [{"tool": "remember", "args": {"fact": target}, "result": {"total": total}}]})

    if cmd == "forget" and target:
        n = forget_fact(target)
        print("MEMORY forget:", target, "->", n, flush=True)
        reply = (f"🗑️ Forgot {n} fact(s) containing '{target}'." if n
                 else f"I have no remembered fact containing '{target}'.")
        return jsonify({"reply": reply, "actions": [{"tool": "forget", "args": {"text": target}, "result": {"removed": n}}]})

    if cmd == "research" and target:
        # BAGO: offline -> ilista muna, ire-research pagbalik ng internet
        if not is_online():
            total = add_pending(target)
            return jsonify({"reply": f"🔌 No internet right now. I added '{target}' to the queue "
                                     f"({total} pending) and will research it automatically when the internet is back.",
                            "actions": [{"tool": "research", "args": {"topic": target}, "result": {"queued": True}}]})
        # BAGO (v9): laging hinahanap ang PINAKABAGO kapag ikaw mismo ang nag-utos ng research
        gathered, sources, err, saved = research(target, fresh=True)
        if err or not gathered:
            reply = f"I couldn't gather anything about '{target}'. {err or '(nothing found or no internet)'}"
            return jsonify({"reply": reply, "actions": []})
        context = "\n\n".join(gathered)
        smsg = [
            {"role": "system", "content": AGENTS["thryx"]["system"] +
             f"\n\nPETSA NGAYON: {today_str()}. Sagutin ang tanong ni Ray gamit ang nakalap na impormasyon. "
             "DIREKTA sa sagot — HUWAG ilarawan ang ginawa mo (huwag sabihing 'nag-search ako', 'binasa ko', "
             "'narito ang mga hakbang ko'). Unahin ang PINAKABAGONG impormasyon at banggitin ang petsa o version. "
             "Kapag luma ang isang source (hal. ilang taon na), sabihin na maaaring luma na ito. "
             "Sumagot sa wikang ginamit ni Ray."},
            {"role": "user", "content": f"Tanong ni Ray: {user_msg}\n\nNakalap na impormasyon:\n{context}"},
        ]
        summary, oerr = ask_ollama(smsg, temperature=0.3)
        if oerr:
            print("OLLAMA ERROR:", oerr, flush=True)
            return jsonify({"reply": "⚠️ " + oerr, "actions": []})
        print("ACTION research:", target, "->", sources, "| saved:", saved, flush=True)
        LAST_SOURCES = list(sources)
        reply = sanitize_reply(summary)
        if SHOW_SOURCES:
            reply += "\n\n📚 Sources:\n" + "\n".join(f"- {u}" for u in sources)
        return jsonify({"reply": reply, "actions": []})

    if cmd == "open" and target:
        result = open_app(target)
        print("ACTION open_app:", target, "->", result, flush=True)
        actions.append({"tool": "open_app", "args": {"target": target}, "result": result})
        reply = f"Opened {target}." if result.get("ok") else f"I couldn't open {target}: {result.get('error')}"
        return jsonify({"reply": reply, "actions": actions})

    if cmd == "close" and target:
        result = close_app(target)
        print("ACTION close_app:", target, "->", result, flush=True)
        actions.append({"tool": "close_app", "args": {"target": target}, "result": result})
        reply = f"Closed {target}." if result.get("ok") else f"I couldn't close {target}: {result.get('error')}"
        return jsonify({"reply": reply, "actions": actions})

    if cmd == "find" and target:
        result = exec_tool("find_files", {"query": target})
        print("ACTION find_files:", target, "->", result, flush=True)
        actions.append({"tool": "find_files", "args": {"query": target}, "result": result})
        if result.get("count"):
            reply = f"Found {result['count']} match(es) for '{target}':\n" + "\n".join(result["results"])
        else:
            reply = f"Nothing found for '{target}'."
        return jsonify({"reply": reply, "actions": actions})

    # Normal na chat: purong usapan, walang model tool-calling (deterministic ang mga command sa itaas)
    strong = kb_lookup(user_msg)
    web_ctx, web_sources, saved = [], [], 0
    queued = None
    online = is_online()
    # BAGO: AUTO-RESEARCH — kung wala pa sa Knowledge Center, mag-research muna bago sumagot.
    # Kapag offline: sasagot mula sa Knowledge Center/sariling kaalaman, at ipipila ang research.
    # BAGO (v11): basahin muna ang mga link sa mensahe
    link_ctx, link_saved, link_failed = ([], [], [])
    if URL_RE.search(user_msg or ""):
        if online:
            link_ctx, link_saved, link_failed = read_links(user_msg)
        else:
            link_failed = URL_RE.findall(user_msg)[:MAX_LINKS_PER_MESSAGE]
    web_ctx = list(link_ctx)

    fresh_q = wants_fresh(user_msg)
    if AUTO_RESEARCH and not link_ctx and (not strong or fresh_q):   # (v9) bagong impormasyon -> mag-research kahit may luma sa KB
        query = plan_search(user_msg)
        if query and online:
            r_ctx, web_sources, rerr, saved = research(query, n=AUTO_RESEARCH_PAGES, fresh=fresh_q)
            web_ctx += r_ctx
            print("AUTO-RESEARCH:", query, "->", web_sources or rerr, flush=True)
            # (v8) hindi na ibinabalik bilang action para walang ⚙️ JSON sa chat; nasa terminal pa rin ang log
        elif query:
            add_pending(query)
            queued = query
            print("OFFLINE — research queued:", query, flush=True)
            pass
    elif strong:
        print("Already in the Knowledge Center — skipping research.", flush=True)

    messages = build_messages(data.get("history", []), user_msg, data.get("agent", "thryx"),
                              strong=strong, web_ctx=web_ctx, offline=not online, failed_links=link_failed)
    use_think = THINK_FOR_TECH and is_technical(user_msg)
    if use_think:
        print("THINKING mode (technical question)", flush=True)
    reply, oerr = ask_ollama(messages, temperature=0.2, think=use_think)
    if oerr:
        print("OLLAMA ERROR:", oerr, flush=True)
        return jsonify({"reply": "⚠️ " + oerr, "actions": actions})
    # BAGO (v7): kapag inulit lang ng model ang lumang sagot (hal. ang greeting), subukan ulit nang walang history
    previous = {clean_reply(mm.get("text", "")).strip().lower()
                for mm in data.get("history", []) if mm.get("role") == "thryx"}
    if reply and clean_reply(reply).strip().lower() in previous:
        print("ECHO: model repeated an old reply — retrying without history", flush=True)
        retry_msgs = build_messages([], user_msg, data.get("agent", "thryx"), strong=strong, web_ctx=web_ctx,
                                    offline=not online)
        reply2, oerr2 = ask_ollama(retry_msgs, temperature=0.5)
        if not oerr2 and reply2:
            reply = reply2
    reply = sanitize_reply(reply) or "(No reply.)"
    if web_sources or link_saved:
        LAST_SOURCES = list(link_saved) + list(web_sources)
    if SHOW_SOURCES:
        if web_sources:
            reply += "\n\n📚 Sources:\n" + "\n".join(f"- {u}" for u in web_sources)
        if link_saved:
            reply += "\n\n🔗 Read and saved to the Knowledge Center:\n" + "\n".join(f"- {u}" for u in link_saved)
    if queued:
        reply += (f"\n\n🔌 I'm offline right now. I saved '{queued}' and will research it "
                  "when the internet is back, so my next answer is more complete.")
    log_chat(user_msg, reply)    # BAGO: permanenteng memorya ng usapan
    return jsonify({"reply": reply, "actions": actions})


if __name__ == "__main__":
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(target=learn_loop, daemon=True).start()   # BAGO: background learning
    print(f"THRYX backend — model: {MODEL} — http://127.0.0.1:8000/health", flush=True)
    print(f"Search engines ({len(SEARCH_ENGINES)}): {', '.join(SEARCH_ENGINES)}", flush=True)
    app.run(host="127.0.0.1", port=8000, debug=True)
