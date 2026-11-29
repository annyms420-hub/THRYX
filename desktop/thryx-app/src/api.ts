const API_BASE = "http://127.0.0.1:8000";

type Turn = { role: string; text: string };
export type Agent = { key: string; name: string };
export type Action = { tool: string; args: Record<string, unknown>; result: Record<string, unknown> };

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(`Backend error: ${res.status}`);
  return res.json();
}

async function postJSON<T>(path: string, body: unknown = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    throw new Error(e.error || `Backend error: ${res.status}`);
  }
  return res.json();
}

export async function agentChat(
  message: string, history: Turn[], agent: string
): Promise<{ reply: string; actions: Action[] }> {
  return postJSON("/chat/agent", { message, history, agent });
}

export async function getAgents(): Promise<Agent[]> {
  try {
    return await getJSON<Agent[]>("/agents");
  } catch {
    return [];
  }
}

export async function addKnowledge(text: string): Promise<{ added: number; total: number }> {
  return postJSON("/ingest", { text });
}

export async function addKnowledgeFile(file: File): Promise<{ added: number; total: number; source: string }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/ingest-file`, { method: "POST", body: form });
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    throw new Error(e.error || `Backend error: ${res.status}`);
  }
  return res.json();
}

export async function knowledgeCount(): Promise<number> {
  try {
    const data = await getJSON<{ total?: number }>("/knowledge/count");
    return data.total ?? 0;
  } catch {
    return 0;
  }
}

export async function checkHealth(): Promise<boolean> {
  return (await getHealth()) !== null;
}

// ===================== BAGO: data para sa mga page =====================
export type Health = {
  status: string; model: string; model_installed: boolean | null;
  knowledge: number; online: boolean; pending_research: number;
};

export async function getHealth(): Promise<Health | null> {
  try {
    return await getJSON<Health>("/health");
  } catch {
    return null;
  }
}

export type GpuInfo = {
  name?: string; util?: number | null; mem_used_mb?: number | null; mem_total_mb?: number | null;
  temp_c?: number | null; power_w?: number | null; error?: string;
};
export type ProcessInfo = { name: string; pid: number; mem_mb: number };
export type SystemStatus = {
  os?: string; cpu_name?: string; cpu_load?: number | null; cpu_threads?: number;
  ram_total_gb?: number; ram_free_gb?: number; disk_total_gb?: number; disk_free_gb?: number;
  uptime_hours?: number; battery?: number | null; charging?: boolean | null;
  top?: ProcessInfo[]; gpu?: GpuInfo; ollama?: { name: string; size_gb: number; vram_gb: number }[] | null;
  error?: string;
};
export const getSystemStatus = () => getJSON<SystemStatus>("/system/status");

export type SecurityStatus = {
  defender?: {
    antivirus?: boolean; realtime?: boolean; tamper?: boolean; signature_age?: number | null;
    signature_date?: string | null; quick_scan?: string | null; quick_scan_age?: number | null;
  } | null;
  firewall?: { name: string; enabled: boolean }[];
  threats?: { name: string; severity: number; active: boolean }[];
  ports?: { address: string; port: number; pid: number; process: string | null; exposed: boolean }[];
  issues?: string[]; level?: "PROTECTED" | "CHECK" | "AT RISK"; error?: string;
};
export const getSecurityStatus = () => getJSON<SecurityStatus>("/security/status");
export const startQuickScan = () => postJSON<{ started?: boolean; message?: string; error?: string }>("/security/quick-scan");
export const updateSignatures = () => postJSON<{ started?: boolean; message?: string; error?: string }>("/security/update-signatures");

export type NetworkStatus = {
  adapter?: string; description?: string; ipv4?: string; prefix?: number; gateway?: string;
  dns?: string[]; mac?: string; link_speed?: string; online?: boolean;
  wifi?: Record<string, string>;
  ping?: { host: string; avg_ms: number | null; loss: number }[];
  speed?: { download_mbps: number; upload_mbps: number; ping_ms: number; time: string } | null;
  error?: string;
};
export const getNetworkStatus = () => getJSON<NetworkStatus>("/network/status");
export const runSpeedTest = () =>
  postJSON<{ download_mbps: number; upload_mbps: number; ping_ms: number; time: string; error?: string }>("/network/speedtest");

export type LanDevice = { ip: string; mac: string; state: string; role?: string };
export const getDevices = (sweep = false) =>
  getJSON<{ subnet: string | null; devices: LanDevice[]; error?: string }>(`/network/devices${sweep ? "?sweep=1" : ""}`);

export type Fact = { fact: string; time: string };
export type MemoryInfo = { facts: Fact[]; saved_chats: number; knowledge_chunks: number };
export const getMemory = () => getJSON<MemoryInfo>("/memory");
export const addFact = (fact: string) => postJSON<{ facts: Fact[] }>("/memory/fact", { fact });
export const deleteFact = (fact: string) => postJSON<{ facts: Fact[] }>("/memory/fact/delete", { fact });

export type KbSource = { source: string; chunks: number; kind: string };
export const getKbSources = () =>
  getJSON<{ total: number; kinds: Record<string, number>; sources: KbSource[] }>("/knowledge/sources");
export const searchKnowledge = (q: string) =>
  getJSON<{ results: { text: string; source: string; score: number }[]; error?: string }>(
    `/knowledge/search?q=${encodeURIComponent(q)}`);
export const deleteKbSource = (source: string) => postJSON<{ removed: number; total: number }>("/knowledge/delete-source", { source });

export const getPending = () => getJSON<{ online: boolean; pending: string[] }>("/research/pending");
export const startStudy = () => postJSON<{ queued: number; pending: string[] }>("/study");
