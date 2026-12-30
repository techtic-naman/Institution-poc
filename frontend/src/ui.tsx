import { ReactNode, useCallback, useEffect, useState } from "react";

import type { HistoryEvent, Source } from "./api";
import { label, moment } from "./labels";

export function Badge({ value }: { value: string | null }) {
  return <span className={`badge ${value ?? "none"}`}>{label(value)}</span>;
}

const SOURCES: Record<Source | "calculated", string> = {
  user_entered: "Entered in form", ai_extracted: "AI suggestion", staff_confirmed: "Staff confirmed", calculated: "Calculated", none: "Not known",
};
/** Says where a value came from. */
export function Origin({ source }: { source: Source | "calculated" }) {
  return <span className={`origin ${source}`}>{SOURCES[source]}</span>;
}

export function Notice({ kind = "info", children, action }: { kind?: "info" | "warn" | "error" | "ok"; children: ReactNode; action?: ReactNode }) {
  return <div className={`notice ${kind}`} role={kind === "error" ? "alert" : "status"}><div>{children}</div>{action}</div>;
}

export function Panel({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return <section className="panel"><header><h2>{title}</h2>{aside}</header>{children}</section>;
}

export function Labelled({ text, hint, children }: { text: string; hint?: string; children: ReactNode }) {
  return <label className="labelled"><span>{text}</span>{children}{hint && <small>{hint}</small>}</label>;
}

export function Select({ value, options, onChange, blank, name }: { value: string; options: string[]; onChange: (v: string) => void; blank?: string; name?: string }) {
  return (
    <select value={value} aria-label={name} onChange={(e) => onChange(e.target.value)}>
      {blank !== undefined && <option value="">{blank}</option>}
      {options.map((o) => <option key={o} value={o}>{label(o)}</option>)}
    </select>
  );
}

export function History({ events }: { events: HistoryEvent[] }) {
  if (!events.length) return <p className="muted">No changes yet.</p>;
  const plain = (v: unknown) => (v === null || v === undefined || v === "" ? "blank" : label(String(v)));
  const text = (d: Record<string, unknown>) =>
    "field" in d && "after" in d ? `${label(String(d.field))}: ${plain(d.before)} \u2192 ${plain(d.after)}`
      : Object.entries(d).filter(([, v]) => v !== null && v !== "").map(([k, v]) =>
          v && typeof v === "object" && "after" in v ? `${label(k)}: ${plain((v as { before?: unknown }).before)} \u2192 ${plain(v.after)}` : `${label(k)}: ${String(v)}`).join("; ");
  return (
    <ul className="history">
      {events.map((e, i) => (
        <li key={i}><strong>{label(e.action)}</strong> by {e.by} <span className="muted">{moment(e.at)}</span>{text(e.details) && <div className="muted">{text(e.details)}</div>}</li>
      ))}
    </ul>
  );
}

/** Saves a file that the server returned. */
export function saveFile(content: Blob, name: string) {
  const url = URL.createObjectURL(content);
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  URL.revokeObjectURL(url);
}

/** Copies text. Browsers offer navigator.clipboard only on https and localhost, so plain http uses the older way. */
export async function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* use the older way */ }
  }
  const box = Object.assign(document.createElement("textarea"), { value: text });
  box.style.position = "fixed";
  document.body.append(box);
  box.select();
  const copied = document.execCommand("copy");
  box.remove();
  return copied;
}

/** Loads data and exposes loading, error and retry. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let current = true;
    setError(null);
    run().then((d) => current && setData(d)).catch((e: Error) => current && setError(e.message));
    return () => { current = false; };
  }, [run, tick]);
  return { data, setData, error, reload: () => setTick((t) => t + 1) };
}

export function Loading({ error, retry }: { error: string | null; retry: () => void }) {
  return error ? <Notice kind="error" action={<button onClick={retry}>Try again</button>}>{error}</Notice> : <p className="loading" role="status">Loading…</p>;
}

/** Runs one action at a time and keeps its error for display. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [failed, setFailed] = useState("");
  const run = async (name: string, fn: () => Promise<void>): Promise<boolean> => {
    setBusy(name);
    setError(null);
    try { await fn(); return true; } catch (e) { setFailed(name); setError((e as Error).message); return false; } finally { setBusy(null); }
  };
  return { busy, failed, error, run };
}
