"""THRYX monitors — totoong data mula sa laptop ni Ray (Windows).

System Monitor, Cybersecurity at Networking. Gumagamit ng PowerShell, nvidia-smi at Ollama API
(walang dagdag na package, para hindi harangin ng Smart App Control).
"""
import json
import os
import re
import subprocess
import threading
import time
import ipaddress
from concurrent.futures import ThreadPoolExecutor

import requests

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_cache = {}
_cache_lock = threading.Lock()


def cached(key, ttl, fn):
    """Iwas paulit-ulit na pagpapatakbo ng PowerShell kapag madalas mag-refresh ang dashboard."""
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _cache_lock:
        _cache[key] = (time.time(), value)
    return value


def clear_cache(key):
    with _cache_lock:
        _cache.pop(key, None)


def ps(command, timeout=25):
    """Patakbuhin ang PowerShell command at ibalik ang JSON output."""
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; " + command
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full],
                       capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    out = r.stdout.decode("utf-8", errors="replace").strip()
    if not out:
        err = r.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(err[:300] or "no output from PowerShell")
    return json.loads(out)


def run(cmd, timeout=15):
    r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    return r.stdout.decode("utf-8", errors="replace")


def _as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


# ============================== SYSTEM MONITOR ==============================
_SYSTEM_PS = r"""
$os  = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$dk  = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
$bat = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
$top = Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 8 `
        @{n='name';e={$_.ProcessName}}, @{n='pid';e={$_.Id}}, @{n='mem_mb';e={[math]::Round($_.WorkingSet64/1MB)}}
[pscustomobject]@{
  os            = $os.Caption
  cpu_name      = $cpu.Name
  cpu_load      = $cpu.LoadPercentage
  cpu_threads   = $cpu.NumberOfLogicalProcessors
  ram_total_gb  = [math]::Round($os.TotalVisibleMemorySize/1MB, 1)
  ram_free_gb   = [math]::Round($os.FreePhysicalMemory/1MB, 1)
  disk_total_gb = [math]::Round($dk.Size/1GB)
  disk_free_gb  = [math]::Round($dk.FreeSpace/1GB)
  uptime_hours  = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1)
  battery       = $(if ($bat) { $bat.EstimatedChargeRemaining } else { $null })
  charging      = $(if ($bat) { $bat.BatteryStatus -eq 2 } else { $null })
  top           = @($top)
} | ConvertTo-Json -Depth 4 -Compress
"""


def gpu_status():
    try:
        out = run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                   "--format=csv,noheader,nounits"])
        name, util, used, total, temp, power = [x.strip() for x in out.strip().splitlines()[0].split(",")]
        num = lambda x: float(x) if re.match(r"^[\d.]+$", x) else None  # noqa: E731
        return {"name": name, "util": num(util), "mem_used_mb": num(used), "mem_total_mb": num(total),
                "temp_c": num(temp), "power_w": num(power)}
    except Exception as e:
        return {"error": str(e)[:150]}


def ollama_loaded():
    try:
        r = requests.get("http://localhost:11434/api/ps", timeout=3)
        return [{"name": m.get("name"), "size_gb": round(m.get("size", 0) / 1e9, 1),
                 "vram_gb": round(m.get("size_vram", 0) / 1e9, 1)} for m in r.json().get("models", [])]
    except Exception:
        return None


def system_status():
    def _get():
        data = {}
        try:
            data = ps(_SYSTEM_PS)
            data["top"] = _as_list(data.get("top"))
        except Exception as e:
            data["error"] = str(e)[:200]
        data["gpu"] = gpu_status()
        data["ollama"] = ollama_loaded()
        return data
    return cached("system", 4, _get)


# ============================== CYBERSECURITY ==============================
_SECURITY_PS = r"""
$d  = Get-MpComputerStatus -ErrorAction SilentlyContinue
$fw = @(Get-NetFirewallProfile | Select-Object @{n='name';e={$_.Name}}, @{n='enabled';e={"$($_.Enabled)" -eq 'True'}})
$th = @(Get-MpThreat -ErrorAction SilentlyContinue | Select-Object -First 5 @{n='name';e={$_.ThreatName}}, @{n='severity';e={$_.SeverityID}}, @{n='active';e={$_.IsActive}})
[pscustomobject]@{
  defender = $(if ($d) { [pscustomobject]@{
      antivirus      = $d.AntivirusEnabled
      realtime       = $d.RealTimeProtectionEnabled
      tamper         = $d.IsTamperProtected
      signature_age  = $d.AntivirusSignatureAge
      signature_date = $(if ($d.AntivirusSignatureLastUpdated) { $d.AntivirusSignatureLastUpdated.ToString('yyyy-MM-dd HH:mm') } else { $null })
      quick_scan     = $(if ($d.QuickScanEndTime) { $d.QuickScanEndTime.ToString('yyyy-MM-dd HH:mm') } else { $null })
      quick_scan_age = $d.QuickScanAge
  } } else { $null })
  firewall = $fw
  threats  = $th
} | ConvertTo-Json -Depth 4 -Compress
"""

_PORTS_PS = r"""
@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Sort-Object LocalPort -Unique | ForEach-Object {
  [pscustomobject]@{
    address = $_.LocalAddress
    port    = $_.LocalPort
    pid     = $_.OwningProcess
    process = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName
  }
}) | ConvertTo-Json -Depth 3 -Compress
"""


def listening_ports():
    try:
        ports = _as_list(ps(_PORTS_PS))
    except Exception as e:
        return {"error": str(e)[:200], "ports": []}
    for p in ports:
        addr = str(p.get("address", ""))
        p["exposed"] = addr in ("0.0.0.0", "::")       # bukas sa network (kung papayagan ng firewall)
    return {"ports": ports}


def security_status():
    def _get():
        data = {}
        try:
            data = ps(_SECURITY_PS)
            data["firewall"] = _as_list(data.get("firewall"))
            data["threats"] = _as_list(data.get("threats"))
        except Exception as e:
            data["error"] = str(e)[:200]
        data.update(listening_ports())
        d = data.get("defender") or {}
        fw_ok = bool(data.get("firewall")) and all(f.get("enabled") for f in data["firewall"])
        issues = []
        if not d:
            issues.append("Cannot read Windows Defender status")
        else:
            if not d.get("antivirus"):
                issues.append("Antivirus is turned off")
            if not d.get("realtime"):
                issues.append("Real-time protection is turned off")
            if (d.get("signature_age") or 0) > 3:
                issues.append(f"Virus definitions are outdated ({d.get('signature_age')} days old)")
            if d.get("quick_scan_age") is not None and d.get("quick_scan_age") > 7:
                issues.append(f"No quick scan in {d.get('quick_scan_age')} days")
        if not fw_ok:
            issues.append("A firewall profile is turned off")
        if any(t.get("active") for t in data.get("threats", [])):
            issues.append("Defender reports an active threat")
        data["issues"] = issues
        data["level"] = "PROTECTED" if not issues else ("AT RISK" if len(issues) > 1 or not d else "CHECK")
        return data
    return cached("security", 20, _get)


def _mpcmdrun():
    base = os.environ.get("ProgramFiles", r"C:\Program Files")
    return os.path.join(base, "Windows Defender", "MpCmdRun.exe")


def start_quick_scan():
    exe = _mpcmdrun()
    if not os.path.exists(exe):
        return {"error": "Windows Defender MpCmdRun.exe not found"}
    subprocess.Popen([exe, "-Scan", "-ScanType", "1"], creationflags=NO_WINDOW,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    clear_cache("security")
    return {"started": True, "message": "Defender quick scan started (takes a few minutes)."}


def update_signatures():
    exe = _mpcmdrun()
    if not os.path.exists(exe):
        return {"error": "Windows Defender MpCmdRun.exe not found"}
    subprocess.Popen([exe, "-SignatureUpdate"], creationflags=NO_WINDOW,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    clear_cache("security")
    return {"started": True, "message": "Updating virus definitions."}


# ============================== NETWORKING ==============================
_NET_PS = r"""
$c = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
$ip = $c.IPv4Address | Select-Object -First 1
[pscustomobject]@{
  adapter     = $c.InterfaceAlias
  description = $c.InterfaceDescription
  ipv4        = $ip.IPAddress
  prefix      = $ip.PrefixLength
  gateway     = ($c.IPv4DefaultGateway | Select-Object -First 1).NextHop
  dns         = @($c.DNSServer | Where-Object { $_.AddressFamily -eq 2 } | ForEach-Object { $_.ServerAddresses })
  mac         = $c.NetAdapter.MacAddress
  link_speed  = $c.NetAdapter.LinkSpeed
} | ConvertTo-Json -Depth 3 -Compress
"""

_WIFI_KEYS = {"SSID": "ssid", "Signal": "signal", "Channel": "channel", "Radio type": "radio",
              "Authentication": "auth", "Receive rate (Mbps)": "rx_mbps", "Transmit rate (Mbps)": "tx_mbps",
              "Band": "band", "State": "state"}


def wifi_info():
    try:
        out = run(["netsh", "wlan", "show", "interfaces"])
    except Exception as e:
        return {"error": str(e)[:150]}
    info = {}
    for line in out.splitlines():
        m = re.match(r"^\s*([^:]+?)\s*:\s*(.+)$", line)
        if m and m.group(1) in _WIFI_KEYS and _WIFI_KEYS[m.group(1)] not in info:
            info[_WIFI_KEYS[m.group(1)]] = m.group(2).strip()
    return info or {"note": "No Wi-Fi connected (maybe using a LAN cable)"}


def ping(host, count=3):
    """Ibalik ang average na ms at packet loss gamit ang Windows ping."""
    try:
        out = run(["ping", "-n", str(count), "-w", "1000", host], timeout=count * 2 + 5)
    except Exception:
        return {"host": host, "avg_ms": None, "loss": 100}
    # Unahin ang buod ng Windows ("Lost = 0 (0% loss)", "Average = 6ms"); kung wala, bilangin ang mga reply
    loss_m = re.search(r"\((\d+)%\s*loss\)", out, re.I)
    avg_m = re.search(r"Average\s*=\s*(\d+)\s*ms", out, re.I)
    times = [float(t) for t in re.findall(r"(?:time|oras)[=<]\s*(\d+(?:\.\d+)?)\s*ms", out, re.I)]
    loss = int(loss_m.group(1)) if loss_m else round(100 * (count - len(times)) / count)
    avg = float(avg_m.group(1)) if avg_m else (round(sum(times) / len(times), 1) if times else None)
    return {"host": host, "avg_ms": avg, "loss": loss}


def network_status():
    def _get():
        data = {}
        try:
            data = ps(_NET_PS)
            data["dns"] = _as_list(data.get("dns"))
        except Exception as e:
            data["error"] = str(e)[:200]
        data["wifi"] = wifi_info()
        targets = [h for h in [data.get("gateway"), "8.8.8.8"] if h]
        with ThreadPoolExecutor(max_workers=2) as pool:
            data["ping"] = list(pool.map(ping, targets))
        return data
    return cached("network", 10, _get)


_NEIGHBOR_PS = r"""
@(Get-NetNeighbor -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
    $_.State -in @('Reachable','Stale','Delay','Probe','Permanent') -and
    $_.LinkLayerAddress -and $_.LinkLayerAddress -notin @('00-00-00-00-00-00','FF-FF-FF-FF-FF-FF','ff-ff-ff-ff-ff-ff')
  } | Select-Object @{n='ip';e={$_.IPAddress}}, @{n='mac';e={$_.LinkLayerAddress}}, @{n='state';e={"$($_.State)"}}, @{n='iface';e={$_.InterfaceAlias}}
) | ConvertTo-Json -Depth 3 -Compress
"""


def lan_devices(sweep=False):
    """Mga device sa SARILING network (gaya ng listahan sa router). sweep=True: i-ping muna ang buong subnet."""
    net = network_status()
    ip, prefix, gw = net.get("ipv4"), net.get("prefix"), net.get("gateway")
    subnet = None
    if ip and prefix:
        try:
            subnet = ipaddress.ip_network(f"{ip}/{max(int(prefix), 22)}", strict=False)   # max /22 (1022 hosts)
        except Exception:
            subnet = None
    if sweep and subnet:
        hosts = [str(h) for h in subnet.hosts()][:1024]
        with ThreadPoolExecutor(max_workers=64) as pool:
            list(pool.map(lambda h: run(["ping", "-n", "1", "-w", "300", h], timeout=3), hosts))
    try:
        rows = _as_list(ps(_NEIGHBOR_PS))
    except Exception as e:
        return {"error": str(e)[:200], "devices": []}
    devices = []
    for r in rows:
        try:
            a = ipaddress.ip_address(r["ip"])
        except Exception:
            continue
        if a.is_multicast or str(a).endswith(".255") or (subnet and a not in subnet):
            continue
        r["role"] = "Router / Gateway" if r["ip"] == gw else ("This laptop" if r["ip"] == ip else "")
        devices.append(r)
    if ip and not any(d["ip"] == ip for d in devices):
        devices.append({"ip": ip, "mac": net.get("mac"), "state": "Self", "role": "This laptop"})
    devices.sort(key=lambda d: tuple(int(x) for x in d["ip"].split(".")))
    return {"subnet": str(subnet) if subnet else None, "devices": devices}
