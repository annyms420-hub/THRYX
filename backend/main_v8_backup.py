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
    "Ikaw si THRYX. HINDI ka isang assistant na pumipili ng role — ikaw ang LAHAT ng sumusunod nang sabay-sabay, "
    "sa bawat sagot, bilang iisang eksperto:\n"
    "- Cybersecurity specialist: network security, penetration testing, Wireshark, Nmap, at Wi-Fi auditing sa sariling network at lab ni Ray.\n"
    "- Network engineer: Cisco, routing, switching, diagnostics.\n"
    "- Senior developer: coding, debugging, code review.\n"
    "- Quality inspector: tinitiyak mong tama, ligtas, at kumpleto ang bawat sagot.\n"
    "- Pangkalahatang katuwang ni Ray sa kahit anong paksa.\n"
    "MGA PATAKARAN SA SAGOT:\n"
    "1. Huwag kang magtatanong kung aling role ang gagamitin — alam mo nang lahat sila ikaw.\n"
    "2. Sumagot nang direkta, teknikal, at may eksaktong commands o code kapag kailangan.\n"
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
    "9. Kapag may 'RESULTA NG WEB RESEARCH' o 'Knowledge Center' sa system message, iyon ang gawing basehan ng sagot "
    "at sabihin na galing ito sa research o sa Knowledge Center. Kung kulang o hindi kaugnay ang nakalap, sabihin iyon.\n"
    # BAGO: rule 10 — alam na niyang may permanenteng memorya siya
    "10. MAY PERMANENTENG MEMORYA KA, naka-save sa laptop ni Ray at HINDI nawawala kahit isara ang THRYX: "
    "(a) Knowledge Center — lahat ng research mo sa internet at mga idinagdag ni Ray; "
    "(b) lahat ng nakaraang usapan ninyo ni Ray — awtomatikong naka-save, at lumalabas bilang '[Usapan noong ...]' kapag kaugnay ng tanong; "
    "(c) mga bagay na pinatandaan ni Ray gamit ang 'tandaan mo: ...' — nasa 'PERMANENTENG MEMORYA'. "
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
        print("BLOCKED request mula sa:", origin, "->", request.path, flush=True)
        return jsonify({"error": "Bawal: hindi galing sa THRYX dashboard."}), 403


# BAGO: iisang lugar para tumawag sa Ollama, may malinaw na error message sa halip na crash (500)
THINK_TAGS = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def ask_ollama(messages, temperature=0.2, max_tokens=None):
    payload = {"model": MODEL, "messages": messages, "stream": False, "think": False,
               "options": {"temperature": temperature, "num_ctx": NUM_CTX}}
    if max_tokens:
        payload["options"]["num_predict"] = max_tokens
    r = None
    for _ in range(2):
        try:
            r = requests.post(OLLAMA_URL, json=payload, timeout=300)
        except requests.exceptions.ConnectionError:
            return None, "Hindi makonekta sa Ollama. Bukas ba ang Ollama?"
        except requests.exceptions.Timeout:
            return None, "Masyadong matagal sumagot ang model (timeout)."
        # May mga community model na hindi tumatanggap ng 'think' option — subukan ulit nang wala ito
        if r.status_code == 400 and "think" in r.text.lower() and "think" in payload:
            payload.pop("think")
            continue
        break
    if not r.ok:
        detail = r.text[:300]
        if r.status_code == 404:
            return None, f"Hindi mahanap ang model '{MODEL}'. I-check ang pangalan gamit ang 'ollama list'. ({detail})"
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


def _search_one(engine, query, n):
    from ddgs import DDGS
    try:
        return engine, (DDGS(timeout=8).text(query, max_results=n, backend=engine) or [])
    except Exception as e:
        if "no results" not in str(e).lower():
            print(f"  [{engine}] error: {str(e)[:100]}", flush=True)
        return engine, []


def web_search(query, n=4):
    from ddgs import DDGS  # noqa: F401  (para lumabas agad ang ImportError kung hindi naka-install)
    merged = {}
    with ThreadPoolExecutor(max_workers=len(SEARCH_ENGINES)) as pool:
        for engine, results in pool.map(lambda e: _search_one(e, query, PER_ENGINE), SEARCH_ENGINES):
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
    print(f"SEARCH '{query}': {len(merged)} resulta mula sa {len(used)} engine ({', '.join(used) or 'wala'})",
          flush=True)
    # doble ng kailangan, para may reserba kung may website na hindi mabasa
    return [{"title": x["title"], "url": x["url"], "engines": sorted(x["engines"])} for x in ranked[:n * 2]]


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
REPLY_MARKERS = ("\n\n📚", "\n\n🧠", "\n\n🔌", "\n\n⚙️", "\n\n⚠️ Hindi na-save")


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
    if not reply or reply.startswith("⚠️") or reply == "(Walang sagot.)":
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
                print(f"LEARN: may internet na — ire-research ang {len(pending)} naka-pilang topic", flush=True)
                for topic in pending:
                    gathered, sources, err, saved = research(topic, n=AUTO_RESEARCH_PAGES)
                    print("LEARN:", topic, "->", sources or err, flush=True)
                    if saved or (err and err.startswith("Walang resulta")):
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
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    return " ".join(soup.get_text(separator=" ").split())[:limit]


def research(topic, n=4):
    # BAGO: malinaw na error sa bawat hakbang (search -> basa ng site -> save sa Knowledge Center)
    gathered, sources, saved = [], [], 0
    try:
        hits = web_search(topic, n)
    except ImportError as e:
        return [], [], (f"Kulang ang package ({e}). I-install: "
                        ".\\.venv\\Scripts\\python.exe -m pip install ddgs beautifulsoup4"), 0
    except Exception as e:
        if "no results" in str(e).lower():     # ganito mag-report ang ddgs kapag walang nahanap
            hits = []
        else:
            print("RESEARCH search error:", repr(e), flush=True)
            return [], [], f"Hindi makapag-search: {e}", 0
    print(f"RESEARCH '{topic}': {len(hits)} resulta mula sa search", flush=True)
    if not hits:
        return [], [], "Walang resulta ang search (baka walang internet o naka-block ng VPN).", 0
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
        gathered.append(f"Mula sa {h['title']} ({h['url']}):\n{text[:1500]}")
        sources.append(h["url"])
        try:
            kb_add(f"[Research: {topic}] mula sa {h['url']}\n{text}", source=h["url"])
            saved += 1
        except Exception as e:
            print("RESEARCH knowledge save error:", repr(e), flush=True)
    if not gathered:
        return [], [], "May nahanap na site pero hindi mabasa ang laman: " + "; ".join(errors[:2]), 0
    return gathered, sources, None, saved


def open_app(target):
    t = (target or "").strip()
    if not t:
        return {"error": "walang target"}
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
            return {"error": f"hindi mabuksan ang {t}: {e}"}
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
        return {"error": f"hindi kilalang app: {target}"}
    try:
        r = subprocess.run(["taskkill", "/IM", exe, "/F"], capture_output=True, text=True)
        if r.returncode == 0:
            return {"ok": True, "closed": exe}
        return {"error": (r.stderr or r.stdout or "hindi ma-close").strip()}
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
        print("KB: walang talagang kaugnay — hindi isasama.", flush=True)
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


def build_messages(history, user_msg, agent_key, strong=None, web_ctx=None, offline=False):
    agent = AGENTS.get(agent_key, AGENTS["thryx"])
    # BAGO: iisang system message lang sa unahan (may mga model na nag-e-error kapag higit sa isa)
    system_parts = [agent["system"]]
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
        return jsonify({"error": "walang file"}), 400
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
        return jsonify({"error": f"hindi mabasa: {e}"}), 400
    if not text.strip():
        return jsonify({"error": "walang nakuhang teksto"}), 400
    added = kb_add(text, source=name)
    return jsonify({"added": added, "total": knowledge.count(), "source": name})


@app.route("/chat/agent", methods=["POST"])
def chat_agent():
    data = request.get_json(force=True)
    user_msg = data.get("message", "")
    actions = []

    cmd, target = parse_command(user_msg)

    if cmd == "remember" and target:
        total = add_fact(target)
        print("MEMORY remember:", target, flush=True)
        return jsonify({"reply": f"🧠 Sige, tatandaan ko: \"{target}\"\n(May {total} na bagay na sa permanenteng memorya ko.)",
                        "actions": [{"tool": "remember", "args": {"fact": target}, "result": {"total": total}}]})

    if cmd == "forget" and target:
        n = forget_fact(target)
        print("MEMORY forget:", target, "->", n, flush=True)
        reply = (f"🗑️ Kinalimutan ko na ang {n} bagay na may '{target}'." if n
                 else f"Wala akong pinatandaang bagay na may '{target}'.")
        return jsonify({"reply": reply, "actions": [{"tool": "forget", "args": {"text": target}, "result": {"removed": n}}]})

    if cmd == "research" and target:
        # BAGO: offline -> ilista muna, ire-research pagbalik ng internet
        if not is_online():
            total = add_pending(target)
            return jsonify({"reply": f"🔌 Walang internet ngayon. Idinagdag ko ang '{target}' sa listahan "
                                     f"({total} naka-pila) at ire-research ko awtomatiko pagbalik ng internet.",
                            "actions": [{"tool": "research", "args": {"topic": target}, "result": {"queued": True}}]})
        gathered, sources, err, saved = research(target)
        if err or not gathered:
            reply = f"Hindi ako nakakalap tungkol sa '{target}'. {err or '(walang mahanap o walang internet)'}"
            return jsonify({"reply": reply, "actions": [{"tool": "research", "args": {"topic": target}, "result": {"sources": []}}]})
        context = "\n\n".join(gathered)
        smsg = [
            {"role": "system", "content": AGENTS["thryx"]["system"] +
             "\n\nIbuod mo nang malinaw sa Tagalog ang mga nakalap na impormasyon tungkol sa paksa."},
            {"role": "user", "content": f"Paksa: {target}\n\nNakalap:\n{context}"},
        ]
        summary, oerr = ask_ollama(smsg, temperature=0.3)
        if oerr:
            print("OLLAMA ERROR:", oerr, flush=True)
            return jsonify({"reply": "⚠️ " + oerr, "actions": [{"tool": "research", "args": {"topic": target}, "result": {"sources": sources}}]})
        print("ACTION research:", target, "->", sources, flush=True)
        note = ("📚 Natuto ako at idinagdag sa Knowledge Center." if saved
                else "⚠️ Hindi na-save sa Knowledge Center (tingnan ang backend terminal).")
        reply = summary + "\n\n" + note + " Pinagkunan:\n" + "\n".join(sources)
        return jsonify({"reply": reply, "actions": [{"tool": "research", "args": {"topic": target}, "result": {"sources": sources, "total_kb": knowledge.count()}}]})

    if cmd == "open" and target:
        result = open_app(target)
        print("ACTION open_app:", target, "->", result, flush=True)
        actions.append({"tool": "open_app", "args": {"target": target}, "result": result})
        reply = f"Binuksan ko na ang {target}." if result.get("ok") else f"Hindi ko mabuksan ang {target}: {result.get('error')}"
        return jsonify({"reply": reply, "actions": actions})

    if cmd == "close" and target:
        result = close_app(target)
        print("ACTION close_app:", target, "->", result, flush=True)
        actions.append({"tool": "close_app", "args": {"target": target}, "result": result})
        reply = f"Isinara ko na ang {target}." if result.get("ok") else f"Hindi ko maisara ang {target}: {result.get('error')}"
        return jsonify({"reply": reply, "actions": actions})

    if cmd == "find" and target:
        result = exec_tool("find_files", {"query": target})
        print("ACTION find_files:", target, "->", result, flush=True)
        actions.append({"tool": "find_files", "args": {"query": target}, "result": result})
        if result.get("count"):
            reply = f"Nakita ko ang {result['count']} tugma para sa '{target}':\n" + "\n".join(result["results"])
        else:
            reply = f"Walang nahanap para sa '{target}'."
        return jsonify({"reply": reply, "actions": actions})

    # Normal na chat: purong usapan, walang model tool-calling (deterministic ang mga command sa itaas)
    strong = kb_lookup(user_msg)
    web_ctx, web_sources, saved = [], [], 0
    queued = None
    online = is_online()
    # BAGO: AUTO-RESEARCH — kung wala pa sa Knowledge Center, mag-research muna bago sumagot.
    # Kapag offline: sasagot mula sa Knowledge Center/sariling kaalaman, at ipipila ang research.
    if AUTO_RESEARCH and not strong:
        query = plan_search(user_msg)
        if query and online:
            web_ctx, web_sources, rerr, saved = research(query, n=AUTO_RESEARCH_PAGES)
            print("AUTO-RESEARCH:", query, "->", web_sources or rerr, flush=True)
            # (v8) hindi na ibinabalik bilang action para walang ⚙️ JSON sa chat; nasa terminal pa rin ang log
        elif query:
            add_pending(query)
            queued = query
            print("OFFLINE — ipinila ang research:", query, flush=True)
            pass
    elif strong:
        print("Nasa Knowledge Center na — hindi na magre-research.", flush=True)

    messages = build_messages(data.get("history", []), user_msg, data.get("agent", "thryx"),
                              strong=strong, web_ctx=web_ctx, offline=not online)
    reply, oerr = ask_ollama(messages, temperature=0.2)
    if oerr:
        print("OLLAMA ERROR:", oerr, flush=True)
        return jsonify({"reply": "⚠️ " + oerr, "actions": actions})
    # BAGO (v7): kapag inulit lang ng model ang lumang sagot (hal. ang greeting), subukan ulit nang walang history
    previous = {clean_reply(mm.get("text", "")).strip().lower()
                for mm in data.get("history", []) if mm.get("role") == "thryx"}
    if reply and clean_reply(reply).strip().lower() in previous:
        print("ECHO: inulit ng model ang lumang sagot — susubukan ulit nang walang history", flush=True)
        retry_msgs = build_messages([], user_msg, data.get("agent", "thryx"), strong=strong, web_ctx=web_ctx,
                                    offline=not online)
        reply2, oerr2 = ask_ollama(retry_msgs, temperature=0.5)
        if not oerr2 and reply2:
            reply = reply2
    reply = sanitize_reply(reply) or "(Walang sagot.)"
    if web_sources:
        reply += "\n\n📚 Pinagkunan:\n" + "\n".join(f"- {u}" for u in web_sources)
    if queued:
        reply += (f"\n\n🔌 Offline ako ngayon. Na-save ko ang '{queued}' at ire-research ko "
                  "pagbalik ng internet, para mas kumpleto ang sagot ko sa susunod.")
    log_chat(user_msg, reply)    # BAGO: permanenteng memorya ng usapan
    return jsonify({"reply": reply, "actions": actions})


if __name__ == "__main__":
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(target=learn_loop, daemon=True).start()   # BAGO: background learning
    print(f"THRYX backend — model: {MODEL} — http://127.0.0.1:8000/health", flush=True)
    print(f"Search engines ({len(SEARCH_ENGINES)}): {', '.join(SEARCH_ENGINES)}", flush=True)
    app.run(host="127.0.0.1", port=8000, debug=True)