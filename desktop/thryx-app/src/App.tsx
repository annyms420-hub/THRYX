import { useCallback, useEffect, useRef, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import * as THREE from 'three';
import {
  Activity, BrainCircuit, ChevronRight, CircleDot, Cpu, Database, Globe, HardDrive, Network, Radio,
  Search, ShieldCheck, ShieldAlert, Wifi, Zap, Terminal, Send, Plus, RefreshCw, Trash2, Play,
  Gauge, Battery, BatteryCharging, Clock, MemoryStick, Server, Router, BookOpen, Download, Thermometer, Radar,
} from 'lucide-react';
import {
  agentChat, addKnowledge, addKnowledgeFile, getHealth, getSystemStatus, getSecurityStatus, startQuickScan,
  updateSignatures, getNetworkStatus, runSpeedTest, getDevices, getMemory, addFact, deleteFact, getKbSources,
  searchKnowledge, deleteKbSource, getPending, startStudy,
} from './api';
import type { Health, SystemStatus, SecurityStatus, NetworkStatus, LanDevice, MemoryInfo, KbSource } from './api';
import './App.css';

// ============================== helpers ==============================
type Page = 'command' | 'knowledge' | 'cyber' | 'network' | 'system';

/** Fetch data every `ms` milliseconds. Returns: [data, error, refresh, loading]. */
function usePoll<T>(fn: () => Promise<T>, ms: number): [T | null, string, () => void, boolean] {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const refresh = useCallback(() => {
    setLoading(true);
    fnRef.current()
      .then((d) => { setData(d); setError(''); })
      .catch((e: Error) => setError(e.message || 'Cannot reach the backend'))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => {
    refresh();
    const id = setInterval(refresh, ms);
    return () => clearInterval(id);
  }, [refresh, ms]);
  return [data, error, refresh, loading];
}

const fmt = (v: number | null | undefined, unit = '', digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : `${v.toFixed(digits)}${unit}`;

function Bar({ value, warn = 75, bad = 90 }: { value: number | null | undefined; warn?: number; bad?: number }) {
  const v = Math.max(0, Math.min(100, value ?? 0));
  const tone = v >= bad ? 'bad' : v >= warn ? 'warn' : 'ok';
  return <div className="bar"><span className={`bar-fill ${tone}`} style={{ width: `${v}%` }} /></div>;
}

function Badge({ tone, children }: { tone: 'ok' | 'warn' | 'bad' | 'info'; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

function Panel({ title, subtitle, icon, actions, children, className = '' }: {
  title: string; subtitle?: string; icon?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <div className={`panel ${className}`}>
      <div className="panel-heading">
        <div>
          <div className="panel-title">{title}</div>
          {subtitle && <div className="panel-subtitle">{subtitle}</div>}
        </div>
        <div className="panel-actions">{actions}{icon}</div>
      </div>
      <div className="panel-body">{children}</div>
    </div>
  );
}

function KV({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <div className="kv">
      {rows.map(([k, v]) => (<div className="kv-row" key={k}><span>{k}</span><b>{v ?? '—'}</b></div>))}
    </div>
  );
}

function ErrorNote({ error }: { error: string }) {
  if (!error) return null;
  return <div className="error-note">⚠️ {error} — is the THRYX backend running (port 8000)?</div>;
}

// ============================== globe ==============================
function HolographicGlobe() {
  const mountRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, mount.clientWidth / mount.clientHeight, 0.1, 100);
    camera.position.z = 5;
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(mount.clientWidth, mount.clientHeight);
    mount.appendChild(renderer.domElement);
    const globe = new THREE.Group();
    scene.add(globe);
    globe.add(new THREE.Mesh(new THREE.SphereGeometry(1.45, 48, 48),
      new THREE.MeshBasicMaterial({ color: 0x087eac, wireframe: true, transparent: true, opacity: 0.48 })));
    globe.add(new THREE.Mesh(new THREE.SphereGeometry(1.42, 32, 32),
      new THREE.MeshBasicMaterial({ color: 0x052b49, transparent: true, opacity: 0.18 })));
    const ring1 = new THREE.Mesh(new THREE.TorusGeometry(1.8, 0.008, 8, 120),
      new THREE.MeshBasicMaterial({ color: 0x00d9ff, transparent: true, opacity: 0.7 }));
    ring1.rotation.x = 1.15; globe.add(ring1);
    const ring2 = new THREE.Mesh(new THREE.TorusGeometry(1.95, 0.006, 8, 120),
      new THREE.MeshBasicMaterial({ color: 0x087eac, transparent: true, opacity: 0.45 }));
    ring2.rotation.x = 0.45; ring2.rotation.y = 0.7; globe.add(ring2);
    const pts = new THREE.BufferGeometry();
    const pos: number[] = [];
    for (let i = 0; i < 450; i++) {
      const phi = Math.acos(2 * Math.random() - 1);
      const theta = Math.random() * Math.PI * 2;
      pos.push(1.48 * Math.sin(phi) * Math.cos(theta), 1.48 * Math.sin(phi) * Math.sin(theta), 1.48 * Math.cos(phi));
    }
    pts.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    globe.add(new THREE.Points(pts, new THREE.PointsMaterial({ color: 0x00d9ff, size: 0.018, transparent: true, opacity: 0.8 })));
    let frame = 0, animationId = 0;
    const animate = () => {
      animationId = requestAnimationFrame(animate);
      globe.rotation.y += 0.0018;
      globe.rotation.x = Math.sin(frame * 0.002) * 0.04;
      ring1.rotation.z += 0.001; ring2.rotation.z -= 0.0007; frame += 1;
      renderer.render(scene, camera);
    };
    animate();
    const resize = () => {
      camera.aspect = mount.clientWidth / mount.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(mount.clientWidth, mount.clientHeight);
    };
    window.addEventListener('resize', resize);
    return () => {
      cancelAnimationFrame(animationId);
      window.removeEventListener('resize', resize);
      renderer.dispose();
      if (mount.contains(renderer.domElement)) mount.removeChild(renderer.domElement);
    };
  }, []);
  return <div className="globe-canvas" ref={mountRef} />;
}

// ============================== chat ==============================
type Msg = { role: 'user' | 'thryx'; text: string };
const GREETING: Msg = { role: 'thryx', text: 'THRYX online. How can I help you?' };

function ThryxChat({ model }: { model: string }) {
  const [messages, setMessages] = useState<Msg[]>(() => {
    try {
      const saved = localStorage.getItem('thryx-chat');
      if (saved) return JSON.parse(saved) as Msg[];
    } catch { /* ignore */ }
    return [GREETING];
  });
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: 'smooth' }); }, [messages, busy]);
  useEffect(() => { try { localStorage.setItem('thryx-chat', JSON.stringify(messages)); } catch { /* ignore */ } }, [messages]);

  const clearChat = () => {
    setMessages([GREETING]);
    try { localStorage.removeItem('thryx-chat'); } catch { /* ignore */ }
  };

  const send = async () => {
    const text = input.trim();
    if (!text || busy) return;
    const history = messages;
    setInput('');
    setMessages((m) => [...m, { role: 'user', text }, { role: 'thryx', text: '' }]);
    setBusy(true);
    try {
      const r = await agentChat(text, history, 'thryx');
      setMessages((m) => { const c = [...m]; c[c.length - 1] = { role: 'thryx', text: r.reply || '(No reply.)' }; return c; });
    } catch {
      setMessages((m) => { const c = [...m]; c[c.length - 1] = { role: 'thryx', text: '[Cannot reach the backend. Is the Flask server running on port 8000?]' }; return c; });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel chat-panel">
      <div className="panel-heading">
        <div>
          <div className="panel-title">THRYX CHAT</div>
          <div className="panel-subtitle">THRYX // {model || 'model offline'} · ACTIONS · RESEARCH · MEMORY</div>
        </div>
        <button className="btn-ghost small" onClick={clearChat}>Clear</button>
      </div>
      <div className="chat-log" ref={logRef}>
        {messages.map((m, i) => (
          <div key={i} className={`chat-row ${m.role}`}>
            <div className={`bubble ${m.role}`}>{m.text || (busy ? 'THRYX is thinking…' : '')}</div>
          </div>
        ))}
      </div>
      <div className="chat-input-row">
        <input className="text-input" value={input}
          placeholder='Talk to THRYX… (e.g. "open notepad", "research about nmap", a link or YouTube video)'
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') send(); }}
          disabled={busy} />
        <button className="btn-primary" onClick={send} disabled={busy}><Send size={16} /> Send</button>
      </div>
    </section>
  );
}

// ============================== command center ==============================
function CommandCenter({ health, go }: { health: Health | null; go: (p: Page) => void }) {
  const [sec] = usePoll(getSecurityStatus, 60000);
  const [net] = usePoll(getNetworkStatus, 30000);
  const online = !!health;
  const secTone = !sec ? 'NOT SCANNED' : sec.level === 'PROTECTED' ? 'PROTECTED' : sec.level === 'CHECK' ? 'CHECK' : 'AT RISK';
  const internetPing = net?.ping?.find((p) => p.host === '8.8.8.8');

  return (
    <>
      <section className="welcome-row">
        <div>
          <div className="eyebrow">AUTONOMOUS INTELLIGENCE PLATFORM</div>
          <h2>Welcome to <span>THRYX.</span></h2>
          <p>Your personal intelligence command center.</p>
        </div>
        <div className="clock-card">
          <div className="clock-label">LOCAL ENVIRONMENT</div>
          <div className="clock-value">{online ? 'OPERATIONAL' : 'INITIALIZING'}</div>
          <div className="clock-sub">{online ? 'AI CORE CONNECTED' : 'BACKEND OFFLINE'}</div>
        </div>
      </section>

      <section className="stats-grid">
        <button className="stat-card clickable" onClick={() => go('system')}>
          <div className="stat-icon cyan"><BrainCircuit /></div>
          <div className="stat-label">AI CORE</div>
          <div className="stat-value">{online ? 'ONLINE' : 'STANDBY'}</div>
          <div className="stat-foot">{health?.model || 'Local engine not connected'}</div>
        </button>
        <button className="stat-card clickable" onClick={() => go('knowledge')}>
          <div className="stat-icon purple"><Database /></div>
          <div className="stat-label">KNOWLEDGE BASE</div>
          <div className="stat-value">{health?.knowledge ?? 0} <small>CHUNKS</small></div>
          <div className="stat-foot">{health?.pending_research ? `${health.pending_research} waiting for research` : 'Knowledge stored locally'}</div>
        </button>
        <button className="stat-card clickable" onClick={() => go('cyber')}>
          <div className={`stat-icon ${secTone === 'PROTECTED' ? 'green' : 'amber'}`}>
            {secTone === 'PROTECTED' ? <ShieldCheck /> : <ShieldAlert />}
          </div>
          <div className="stat-label">SECURITY STATUS</div>
          <div className="stat-value">{secTone}</div>
          <div className="stat-foot">{sec ? (sec.issues?.length ? sec.issues[0] : 'Defender and firewall OK') : 'Loading status…'}</div>
        </button>
        <button className="stat-card clickable" onClick={() => go('network')}>
          <div className="stat-icon blue"><Wifi /></div>
          <div className="stat-label">NETWORK</div>
          <div className="stat-value">{net ? (net.online ? 'ONLINE' : 'OFFLINE') : '—'}</div>
          <div className="stat-foot">{net?.wifi?.ssid ? `${net.wifi.ssid} · ` : ''}{internetPing?.avg_ms != null ? `${internetPing.avg_ms} ms` : 'Loading…'}</div>
        </button>
      </section>

      <section className="dashboard-grid">
        <div className="panel globe-panel">
          <div className="panel-heading">
            <div>
              <div className="panel-title">GLOBAL INTELLIGENCE</div>
              <div className="panel-subtitle">HOLOGRAPHIC SYSTEM VISUALIZATION</div>
            </div>
            <Radio size={18} className="cyan-text" />
          </div>
          <div className="globe-stage">
            <div className="globe-glow" />
            <HolographicGlobe />
            <div className="globe-label top-label">THRYX / CORE</div>
            <div className="globe-label bottom-label">NEURAL NETWORK // {online ? 'ONLINE' : 'OFFLINE'}</div>
          </div>
          <div className="globe-footer">
            <span><span className="tiny-dot" /> LOCAL SYSTEM</span>
            <span>3D VISUALIZATION ACTIVE</span>
          </div>
        </div>

        <div className="right-stack">
          <div className="panel activity-panel">
            <div className="panel-heading">
              <div>
                <div className="panel-title">SYSTEM ACTIVITY</div>
                <div className="panel-subtitle">CURRENT ENVIRONMENT</div>
              </div>
              <Activity size={18} className="cyan-text" />
            </div>
            <div className="activity-list">
              <div className="activity-item">
                <span className="activity-icon"><Terminal size={16} /></span>
                <div><b>THRYX backend</b><small>Flask · port 8000</small></div>
                <span className={online ? 'activity-check' : 'activity-wait'}>{online ? 'READY' : 'OFFLINE'}</span>
              </div>
              <div className="activity-item">
                <span className="activity-icon"><BrainCircuit size={16} /></span>
                <div><b>Local AI model</b><small>{health?.model || 'Ollama'}</small></div>
                <span className={health?.model_installed ? 'activity-check' : 'activity-wait'}>{health?.model_installed ? 'READY' : 'CHECK'}</span>
              </div>
              <div className="activity-item">
                <span className="activity-icon"><Globe size={16} /></span>
                <div><b>Internet research</b><small>7 search engines</small></div>
                <span className={health?.online ? 'activity-check' : 'activity-wait'}>{health?.online ? 'ONLINE' : 'OFFLINE'}</span>
              </div>
              <div className="activity-item">
                <span className="activity-icon"><HardDrive size={16} /></span>
                <div><b>Knowledge storage</b><small>{health?.knowledge ?? 0} chunks on this laptop</small></div>
                <span className={(health?.knowledge ?? 0) > 0 ? 'activity-check' : 'activity-wait'}>{(health?.knowledge ?? 0) > 0 ? 'READY' : 'EMPTY'}</span>
              </div>
            </div>
          </div>

          <div className="panel quick-panel">
            <div className="panel-heading">
              <div>
                <div className="panel-title">QUICK ACCESS</div>
                <div className="panel-subtitle">SYSTEM MODULES</div>
              </div>
              <Search size={17} className="cyan-text" />
            </div>
            <div className="quick-grid">
              <button onClick={() => go('cyber')}><ShieldCheck /><span>Security</span></button>
              <button onClick={() => go('network')}><Network /><span>Networking</span></button>
              <button onClick={() => go('system')}><Cpu /><span>System</span></button>
              <button onClick={() => go('knowledge')}><Database /><span>Knowledge</span></button>
            </div>
          </div>
        </div>
      </section>

      <ThryxChat model={health?.model || ''} />
    </>
  );
}

// ============================== knowledge center ==============================
function AddKnowledge({ onChanged }: { onChanged: () => void }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const add = async () => {
    if (!text.trim() || busy) return;
    setBusy(true); setStatus('Adding…');
    try {
      const r = await addKnowledge(text);
      setStatus(`Added! (${r.added} chunks — total: ${r.total})`);
      setText(''); onChanged();
    } catch { setStatus('Error — is the backend running?'); }
    finally { setBusy(false); }
  };

  const uploadFile = async (file: File) => {
    setBusy(true); setStatus(`Reading ${file.name}…`);
    try {
      const r = await addKnowledgeFile(file);
      setStatus(`Uploaded ${r.source}! (${r.added} chunks — total: ${r.total})`);
      onChanged();
    } catch (e) { setStatus(`Error: ${(e as Error).message}`); }
    finally { setBusy(false); if (fileRef.current) fileRef.current.value = ''; }
  };

  return (
    <Panel title="TEACH THRYX" subtitle="PASTE TEXT OR UPLOAD A PDF / TXT" icon={<Plus size={17} className="purple" />}>
      <textarea className="text-area" value={text} disabled={busy}
        placeholder="Paste knowledge you want THRYX to learn…"
        onChange={(e) => setText(e.target.value)} />
      <input type="file" ref={fileRef} accept=".pdf,.txt,.md" style={{ display: 'none' }}
        onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadFile(f); }} />
      <div className="row-between">
        <span className="muted">{status}</span>
        <div className="btn-row">
          <button className="btn-ghost" onClick={() => fileRef.current?.click()} disabled={busy}>Upload file</button>
          <button className="btn-purple" onClick={add} disabled={busy}><Plus size={15} /> {busy ? 'Saving…' : 'Add Knowledge'}</button>
        </div>
      </div>
    </Panel>
  );
}

function KnowledgePage({ onChanged }: { onChanged: () => void }) {
  const [mem, memErr, refreshMem] = usePoll<MemoryInfo>(getMemory, 15000);
  const [src, , refreshSrc] = usePoll(getKbSources, 30000);
  const [pending, , refreshPending] = usePoll(getPending, 10000);
  const [q, setQ] = useState('');
  const [results, setResults] = useState<{ text: string; source: string; score: number }[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [newFact, setNewFact] = useState('');
  const [note, setNote] = useState('');

  const refreshAll = () => { refreshMem(); refreshSrc(); refreshPending(); onChanged(); };

  const doSearch = async () => {
    if (!q.trim()) return;
    setSearching(true);
    try { setResults((await searchKnowledge(q)).results); } catch { setResults([]); }
    finally { setSearching(false); }
  };
  const saveFact = async () => {
    if (!newFact.trim()) return;
    await addFact(newFact.trim()).catch(() => null);
    setNewFact(''); refreshMem();
  };
  const removeFact = async (fact: string) => { await deleteFact(fact).catch(() => null); refreshMem(); };
  const removeSource = async (s: KbSource) => {
    const label = s.source === 'chat' ? 'ALL saved conversations' : s.source;
    if (!window.confirm(`Delete from THRYX memory: ${label}? (${s.chunks} chunks — this cannot be undone)`)) return;
    const r = await deleteKbSource(s.source).catch(() => null);
    setNote(r ? `Deleted ${r.removed} chunks.` : 'Not deleted — check the backend.');
    refreshAll();
  };
  const study = async () => {
    const r = await startStudy().catch(() => null);
    setNote(r ? `📖 THRYX will study ${r.queued} topics in the background.` : 'Could not start.');
    refreshPending();
  };

  return (
    <>
      <ErrorNote error={memErr} />
      <section className="stats-grid">
        <div className="stat-card"><div className="stat-icon purple"><Database /></div><div className="stat-label">KNOWLEDGE CHUNKS</div>
          <div className="stat-value">{mem?.knowledge_chunks ?? '—'}</div><div className="stat-foot">research, links, files, chats</div></div>
        <div className="stat-card"><div className="stat-icon cyan"><BookOpen /></div><div className="stat-label">SAVED CONVERSATIONS</div>
          <div className="stat-value">{mem?.saved_chats ?? '—'}</div><div className="stat-foot">chat_log.jsonl</div></div>
        <div className="stat-card"><div className="stat-icon green"><BrainCircuit /></div><div className="stat-label">REMEMBERED FACTS</div>
          <div className="stat-value">{mem?.facts.length ?? '—'}</div><div className="stat-foot">"remember: …"</div></div>
        <div className="stat-card"><div className="stat-icon amber"><Download /></div><div className="stat-label">PENDING RESEARCH</div>
          <div className="stat-value">{pending?.pending.length ?? '—'}</div><div className="stat-foot">{pending?.online ? 'online — studying' : 'offline — waiting for internet'}</div></div>
      </section>
      {note && <div className="info-note">{note}</div>}

      <section className="page-grid">
        <Panel title="SEARCH MEMORY" subtitle="WHAT DOES THRYX KNOW ABOUT THIS?" icon={<Search size={17} className="purple" />}>
          <div className="input-row">
            <input className="text-input" value={q} placeholder="e.g. nmap, project zomboid, router…"
              onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') doSearch(); }} />
            <button className="btn-purple" onClick={doSearch} disabled={searching}>{searching ? '…' : 'Search'}</button>
          </div>
          <div className="list scroll">
            {results === null && <div className="muted">Type a topic to see what THRYX remembers.</div>}
            {results?.length === 0 && <div className="muted">Nothing found.</div>}
            {results?.map((r, i) => (
              <div className="list-item" key={i}>
                <div className="row-between"><Badge tone={r.score >= 0.6 ? 'ok' : 'info'}>score {r.score}</Badge><span className="muted small-text">{r.source}</span></div>
                <div className="snippet">{r.text}</div>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="PERMANENT MEMORY" subtitle="FACTS YOU ASKED THRYX TO REMEMBER" icon={<BrainCircuit size={17} className="green" />}>
          <div className="input-row">
            <input className="text-input" value={newFact} placeholder="e.g. my router is a TP-Link Archer C6"
              onChange={(e) => setNewFact(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') saveFact(); }} />
            <button className="btn-primary" onClick={saveFact}><Plus size={15} /> Remember</button>
          </div>
          <div className="list scroll">
            {mem?.facts.length === 0 && <div className="muted">Nothing yet. Use "remember: …" in chat or add one here.</div>}
            {mem?.facts.map((f) => (
              <div className="list-item row-between" key={f.fact}>
                <div><div>{f.fact}</div><div className="muted small-text">{f.time}</div></div>
                <button className="icon-btn" title="Forget" onClick={() => removeFact(f.fact)}><Trash2 size={15} /></button>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="KNOWLEDGE SOURCES" subtitle={src ? Object.entries(src.kinds).map(([k, v]) => `${k}: ${v}`).join(' · ') : 'LOADING…'}
          icon={<Database size={17} className="purple" />} actions={<button className="icon-btn" onClick={refreshAll} title="Refresh"><RefreshCw size={15} /></button>}>
          <div className="list scroll tall">
            {src?.sources.map((s) => (
              <div className="list-item row-between" key={s.source}>
                <div className="truncate"><Badge tone="info">{s.kind}</Badge> <span title={s.source}>{s.source === 'chat' ? 'Your conversations' : s.source === 'manual' ? 'Added by you' : s.source}</span></div>
                <div className="btn-row"><span className="muted small-text">{s.chunks}</span>
                  <button className="icon-btn" title="Delete" onClick={() => removeSource(s)}><Trash2 size={15} /></button></div>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="STUDY MODE" subtitle="THRYX STUDIES IN THE BACKGROUND WHEN ONLINE" icon={<BookOpen size={17} className="cyan-text" />}>
          <p className="muted">Cybersecurity, networking, full-stack and AI engineering — 24 topics. Everything is saved to the Knowledge Center.</p>
          <button className="btn-primary" onClick={study}><Play size={15} /> Start studying</button>
          <div className="list scroll">
            {pending?.pending.length === 0 && <div className="muted">Nothing pending — everything in the queue is done.</div>}
            {pending?.pending.map((p) => <div className="list-item" key={p}>⏳ {p}</div>)}
          </div>
        </Panel>
      </section>

      <AddKnowledge onChanged={refreshAll} />
    </>
  );
}

// ============================== cybersecurity ==============================
function CyberPage() {
  const [sec, err, refresh, loading] = usePoll<SecurityStatus>(getSecurityStatus, 30000);
  const [note, setNote] = useState('');
  const d = sec?.defender;
  const yes = (v: boolean | undefined, okText = 'ON', badText = 'OFF') =>
    v === undefined ? '—' : <Badge tone={v ? 'ok' : 'bad'}>{v ? okText : badText}</Badge>;

  const act = async (fn: () => Promise<{ message?: string; error?: string }>) => {
    try { const r = await fn(); setNote(r.message || r.error || 'OK'); } catch (e) { setNote(`Error: ${(e as Error).message}`); }
    setTimeout(refresh, 3000);
  };
  const exposed = sec?.ports?.filter((p) => p.exposed) ?? [];

  return (
    <>
      <ErrorNote error={err} />
      <div className={`banner ${sec?.level === 'PROTECTED' ? 'ok' : sec ? 'warn' : 'info'}`}>
        {sec?.level === 'PROTECTED' ? <ShieldCheck size={22} /> : <ShieldAlert size={22} />}
        <div>
          <b>{sec ? (sec.level === 'PROTECTED' ? 'Your laptop is protected' : sec.level === 'CHECK' ? 'Something needs attention' : 'At risk — fix this now') : 'Checking security…'}</b>
          <div className="muted">{sec?.issues?.length ? sec.issues.join(' · ') : sec ? 'Defender, real-time protection and all firewall profiles are on.' : ''}</div>
        </div>
        <button className="icon-btn" onClick={refresh} title="Refresh">{loading ? '…' : <RefreshCw size={16} />}</button>
      </div>
      {note && <div className="info-note">{note}</div>}

      <section className="page-grid">
        <Panel title="WINDOWS DEFENDER" subtitle="ANTIVIRUS PROTECTION" icon={<ShieldCheck size={17} className="green" />}>
          <KV rows={[
            ['Antivirus', yes(d?.antivirus)],
            ['Real-time protection', yes(d?.realtime)],
            ['Tamper protection', yes(d?.tamper)],
            ['Virus definitions', d?.signature_date ? `${d.signature_date} (${d.signature_age ?? '?'} days)` : '—'],
            ['Last quick scan', d?.quick_scan ? `${d.quick_scan} (${d.quick_scan_age ?? '?'} days)` : 'Never'],
          ]} />
          <div className="btn-row top-gap">
            <button className="btn-primary" onClick={() => act(startQuickScan)}><Play size={15} /> Quick scan</button>
            <button className="btn-ghost" onClick={() => act(updateSignatures)}><Download size={15} /> Update definitions</button>
          </div>
        </Panel>

        <Panel title="FIREWALL" subtitle="WINDOWS FIREWALL PROFILES" icon={<ShieldAlert size={17} className="cyan-text" />}>
          <KV rows={(sec?.firewall ?? []).map((f) => [f.name, <Badge key={f.name} tone={f.enabled ? 'ok' : 'bad'}>{f.enabled ? 'ON' : 'OFF'}</Badge>] as [string, ReactNode])} />
          <div className="sub-title top-gap">Threats detected by Defender</div>
          {(sec?.threats?.length ?? 0) === 0
            ? <div className="muted">No threats detected. 👍</div>
            : sec?.threats?.map((t) => (
              <div className="list-item row-between" key={t.name}><span>{t.name}</span><Badge tone={t.active ? 'bad' : 'warn'}>{t.active ? 'ACTIVE' : 'RESOLVED'}</Badge></div>
            ))}
        </Panel>
      </section>

      <Panel title="OPEN PORTS" subtitle={`${sec?.ports?.length ?? 0} LISTENING · ${exposed.length} OPEN TO THE NETWORK (0.0.0.0)`} icon={<Radar size={17} className="cyan-text" />}>
        <p className="muted">"NETWORK" ports can be reached by other devices on your Wi-Fi if the firewall allows it. "LOCAL ONLY" ports are reachable from this laptop only.</p>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Port</th><th>Address</th><th>Program</th><th>PID</th><th>Reach</th></tr></thead>
            <tbody>
              {sec?.ports?.map((p) => (
                <tr key={`${p.address}-${p.port}`}>
                  <td><b>{p.port}</b></td><td>{p.address}</td><td>{p.process || '?'}</td><td className="muted">{p.pid}</td>
                  <td>{p.exposed ? <Badge tone="warn">NETWORK</Badge> : <Badge tone="ok">LOCAL ONLY</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}

// ============================== networking ==============================
function NetworkPage() {
  const [net, err, refresh, loading] = usePoll<NetworkStatus>(getNetworkStatus, 15000);
  const [devices, setDevices] = useState<LanDevice[] | null>(null);
  const [subnet, setSubnet] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [speedBusy, setSpeedBusy] = useState(false);
  const [note, setNote] = useState('');

  const loadDevices = async (sweep: boolean) => {
    setScanning(true);
    try { const r = await getDevices(sweep); setDevices(r.devices); setSubnet(r.subnet); if (r.error) setNote(r.error); }
    catch (e) { setNote(`Error: ${(e as Error).message}`); }
    finally { setScanning(false); }
  };
  useEffect(() => { loadDevices(false); }, []);

  const speed = async () => {
    setSpeedBusy(true); setNote('Running speed test (about 30 seconds)…');
    try { const r = await runSpeedTest(); setNote(r.error ? `Error: ${r.error}` : `Done! ${r.download_mbps} Mbps down · ${r.upload_mbps} Mbps up`); refresh(); }
    catch (e) { setNote(`Error: ${(e as Error).message}`); }
    finally { setSpeedBusy(false); }
  };

  const w = net?.wifi ?? {};
  const signal = parseInt(w.signal || '', 10);

  return (
    <>
      <ErrorNote error={err} />
      <section className="stats-grid">
        <div className="stat-card"><div className="stat-icon blue"><Globe /></div><div className="stat-label">INTERNET</div>
          <div className="stat-value">{net ? (net.online ? 'ONLINE' : 'OFFLINE') : '—'}</div>
          <div className="stat-foot">{net?.ping?.find((p) => p.host === '8.8.8.8')?.avg_ms ?? '—'} ms to 8.8.8.8</div></div>
        <div className="stat-card"><div className="stat-icon cyan"><Wifi /></div><div className="stat-label">WI-FI</div>
          <div className="stat-value">{w.ssid || '—'}</div><div className="stat-foot">{w.signal ? `signal ${w.signal}` : w.note || ''}</div></div>
        <div className="stat-card"><div className="stat-icon green"><Download /></div><div className="stat-label">SPEED</div>
          <div className="stat-value">{net?.speed ? `${net.speed.download_mbps}` : '—'} <small>MBPS DOWN</small></div>
          <div className="stat-foot">{net?.speed ? `${net.speed.upload_mbps} up · ${net.speed.ping_ms} ms · ${net.speed.time}` : 'No speed test yet'}</div></div>
        <div className="stat-card"><div className="stat-icon purple"><Router /></div><div className="stat-label">DEVICES ON NETWORK</div>
          <div className="stat-value">{devices?.length ?? '—'}</div><div className="stat-foot">{subnet || ''}</div></div>
      </section>
      {note && <div className="info-note">{note}</div>}

      <section className="page-grid">
        <Panel title="CONNECTION" subtitle={net?.description || 'NETWORK ADAPTER'} icon={<Network size={17} className="cyan-text" />}
          actions={<button className="icon-btn" onClick={refresh} title="Refresh">{loading ? '…' : <RefreshCw size={15} />}</button>}>
          <KV rows={[
            ['Adapter', net?.adapter], ['IP address', net?.ipv4 ? `${net.ipv4}/${net.prefix}` : '—'],
            ['Gateway (router)', net?.gateway], ['DNS', net?.dns?.join(', ') || '—'], ['MAC', net?.mac], ['Link speed', net?.link_speed],
          ]} />
        </Panel>

        <Panel title="WI-FI" subtitle={w.radio ? `${w.radio} · ${w.band || ''}` : 'WIRELESS'} icon={<Wifi size={17} className="cyan-text" />}>
          <KV rows={[
            ['SSID', w.ssid], ['Signal', w.signal ? <span className="inline-bar">{w.signal} <Bar value={Number.isNaN(signal) ? 0 : signal} warn={101} bad={101} /></span> : '—'],
            ['Channel', w.channel], ['Security', w.auth], ['Speed (rx / tx)', w.rx_mbps ? `${w.rx_mbps} / ${w.tx_mbps} Mbps` : '—'],
          ]} />
        </Panel>

        <Panel title="LATENCY" subtitle="PING TEST" icon={<Gauge size={17} className="cyan-text" />}>
          {(net?.ping ?? []).map((p) => (
            <div className="list-item row-between" key={p.host}>
              <span>{p.host === net?.gateway ? `Router (${p.host})` : `Internet (${p.host})`}</span>
              <span>{p.avg_ms != null ? `${p.avg_ms} ms` : 'timeout'} <Badge tone={p.loss === 0 ? 'ok' : p.loss < 50 ? 'warn' : 'bad'}>{p.loss}% loss</Badge></span>
            </div>
          ))}
          <button className="btn-primary top-gap" onClick={speed} disabled={speedBusy}><Play size={15} /> {speedBusy ? 'Running…' : 'Run speed test'}</button>
        </Panel>

        <Panel title="DEVICES ON YOUR NETWORK" subtitle="FROM THIS LAPTOP'S ARP TABLE" icon={<Router size={17} className="purple" />}
          actions={<button className="btn-ghost small" onClick={() => loadDevices(true)} disabled={scanning}><Radar size={14} /> {scanning ? 'Scanning…' : 'Scan'}</button>}>
          <div className="list scroll">
            {devices?.length === 0 && <div className="muted">Nothing found yet — press Scan.</div>}
            {devices?.map((dv) => (
              <div className="list-item row-between" key={dv.ip}>
                <div><b>{dv.ip}</b> {dv.role && <Badge tone="info">{dv.role}</Badge>}<div className="muted small-text">{dv.mac}</div></div>
                <span className="muted small-text">{dv.state}</span>
              </div>
            ))}
          </div>
        </Panel>
      </section>
    </>
  );
}

// ============================== system monitor ==============================
function SystemPage() {
  const [s, err, refresh, loading] = usePoll<SystemStatus>(getSystemStatus, 5000);
  const ramUsed = s?.ram_total_gb != null && s?.ram_free_gb != null ? s.ram_total_gb - s.ram_free_gb : null;
  const ramPct = ramUsed != null && s?.ram_total_gb ? (ramUsed / s.ram_total_gb) * 100 : null;
  const diskUsed = s?.disk_total_gb != null && s?.disk_free_gb != null ? s.disk_total_gb - s.disk_free_gb : null;
  const diskPct = diskUsed != null && s?.disk_total_gb ? (diskUsed / s.disk_total_gb) * 100 : null;
  const g = s?.gpu;
  const vramPct = g?.mem_used_mb != null && g?.mem_total_mb ? (g.mem_used_mb / g.mem_total_mb) * 100 : null;

  return (
    <>
      <ErrorNote error={err || s?.error || ''} />
      <section className="stats-grid">
        <div className="stat-card"><div className="stat-icon cyan"><Cpu /></div><div className="stat-label">CPU</div>
          <div className="stat-value">{fmt(s?.cpu_load, '%')}</div><Bar value={s?.cpu_load} /></div>
        <div className="stat-card"><div className="stat-icon purple"><MemoryStick /></div><div className="stat-label">RAM</div>
          <div className="stat-value">{fmt(ramUsed, '', 1)} <small>/ {fmt(s?.ram_total_gb, ' GB', 1)}</small></div><Bar value={ramPct} /></div>
        <div className="stat-card"><div className="stat-icon green"><Gauge /></div><div className="stat-label">GPU</div>
          <div className="stat-value">{fmt(g?.util, '%')}</div><Bar value={g?.util} /></div>
        <div className="stat-card"><div className="stat-icon blue"><HardDrive /></div><div className="stat-label">DISK C:</div>
          <div className="stat-value">{fmt(s?.disk_free_gb, ' GB')} <small>FREE</small></div><Bar value={diskPct} /></div>
      </section>

      <section className="page-grid">
        <Panel title="PROCESSOR & MEMORY" subtitle={s?.os || 'WINDOWS'} icon={<Cpu size={17} className="cyan-text" />}
          actions={<button className="icon-btn" onClick={refresh} title="Refresh">{loading ? '…' : <RefreshCw size={15} />}</button>}>
          <KV rows={[
            ['CPU', s?.cpu_name], ['Threads', s?.cpu_threads], ['RAM used', ramPct != null ? `${fmt(ramUsed, ' GB', 1)} (${ramPct.toFixed(0)}%)` : '—'],
            ['Disk C: used', diskPct != null ? `${fmt(diskUsed, ' GB')} / ${fmt(s?.disk_total_gb, ' GB')} (${diskPct.toFixed(0)}%)` : '—'],
            ['Uptime', s?.uptime_hours != null ? `${s.uptime_hours} hours` : '—'],
            ['Battery', s?.battery != null ? <span>{s.charging ? <BatteryCharging size={14} /> : <Battery size={14} />} {s.battery}% {s.charging ? '(charging)' : ''}</span> : 'Plugged in / no battery'],
          ]} />
        </Panel>

        <Panel title="GPU" subtitle={g?.name || 'NVIDIA'} icon={<Thermometer size={17} className="green" />}>
          {g?.error ? <div className="muted">Cannot read the GPU: {g.error}</div> : (
            <KV rows={[
              ['Usage', fmt(g?.util, '%')],
              ['VRAM', g?.mem_total_mb ? <span className="inline-bar">{fmt(g.mem_used_mb, '', 0)} / {fmt(g.mem_total_mb, ' MB', 0)} <Bar value={vramPct} /></span> : '—'],
              ['Temperature', fmt(g?.temp_c, ' °C')], ['Power', fmt(g?.power_w, ' W', 1)],
            ]} />
          )}
        </Panel>

        <Panel title="AI ENGINE" subtitle="OLLAMA · LOADED MODELS" icon={<BrainCircuit size={17} className="cyan-text" />}>
          {s?.ollama === null && <div className="muted">Cannot reach Ollama — is it running?</div>}
          {s?.ollama?.length === 0 && <div className="muted">No model loaded right now (it loads when you talk to THRYX).</div>}
          {s?.ollama?.map((m) => (
            <div className="list-item row-between" key={m.name}>
              <span><Server size={14} /> {m.name}</span>
              <Badge tone={m.vram_gb >= m.size_gb - 0.1 ? 'ok' : 'warn'}>{m.vram_gb >= m.size_gb - 0.1 ? '100% GPU' : `${m.vram_gb}/${m.size_gb} GB on GPU`}</Badge>
            </div>
          ))}
        </Panel>

        <Panel title="TOP RAM USERS" subtitle="TOP PROCESSES" icon={<Clock size={17} className="purple" />}>
          <div className="list scroll">
            {s?.top?.map((p) => (
              <div className="list-item row-between" key={p.pid}>
                <span>{p.name} <span className="muted small-text">#{p.pid}</span></span><b>{p.mem_mb} MB</b>
              </div>
            ))}
          </div>
        </Panel>
      </section>
    </>
  );
}

// ============================== app shell ==============================
const navigation: { key: Page; label: string; icon: typeof Activity }[] = [
  { key: 'command', label: 'Command Center', icon: Activity },
  { key: 'knowledge', label: 'Knowledge Center', icon: Database },
  { key: 'cyber', label: 'Cybersecurity', icon: ShieldCheck },
  { key: 'network', label: 'Networking', icon: Network },
  { key: 'system', label: 'System Monitor', icon: Cpu },
];

const sideStyle: CSSProperties = { marginTop: 18 };

function App() {
  const [page, setPage] = useState<Page>(() => (localStorage.getItem('thryx-page') as Page) || 'command');
  const [health, setHealth] = useState<Health | null>(null);

  const refreshHealth = useCallback(() => { getHealth().then(setHealth); }, []);
  useEffect(() => {
    refreshHealth();
    const id = setInterval(refreshHealth, 10000);
    return () => clearInterval(id);
  }, [refreshHealth]);

  const go = (p: Page) => {
    setPage(p);
    try { localStorage.setItem('thryx-page', p); } catch { /* ignore */ }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };
  const online = !!health;
  const current = navigation.find((n) => n.key === page) ?? navigation[0];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon"><Zap size={25} /></div>
          <div><h1>THRYX</h1><span>INTELLIGENCE SYSTEM</span></div>
        </div>
        <div className="nav-caption">MAIN SYSTEM</div>
        <nav className="navigation">
          {navigation.map(({ key, label, icon: Icon }) => (
            <button className={`nav-item ${page === key ? 'active' : ''}`} key={key} onClick={() => go(key)}>
              <Icon size={18} /><span>{label}</span>{page === key && <span className="active-dot" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom" style={sideStyle}>
          <div className="connection-card">
            <div className="connection-heading"><CircleDot size={13} /> SYSTEM CONNECTION</div>
            <div className="connection-status">{online ? 'AI CORE ONLINE' : 'BACKEND OFFLINE'}</div>
            <div className="connection-note">{online ? health?.model : 'Start the THRYX backend'}</div>
          </div>
          <div className="sidebar-version">THRYX BUILD 0.8.0</div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <div className="breadcrumb">THRYX <ChevronRight size={13} /> {current.label.toUpperCase()}</div>
            <div className="page-title">{current.label}</div>
          </div>
          <div className="topbar-right">
            <div className={`system-indicator ${online ? '' : 'off'}`}><span /> {online ? 'SYSTEM ONLINE' : 'BACKEND OFFLINE'}</div>
            <div className="user-avatar">R</div>
          </div>
        </header>

        <div className="page-body">
          {page === 'command' && <CommandCenter health={health} go={go} />}
          {page === 'knowledge' && <KnowledgePage onChanged={refreshHealth} />}
          {page === 'cyber' && <CyberPage />}
          {page === 'network' && <NetworkPage />}
          {page === 'system' && <SystemPage />}
        </div>

        <footer className="main-footer">
          <span>THRYX INTELLIGENCE SYSTEM</span>
          <span>BUILT TO KNOW. BORN TO EVOLVE.</span>
          <span><CircleDot size={10} /> PROTOTYPE BUILD 0.8.0</span>
        </footer>
      </main>
    </div>
  );
}

export default App;
