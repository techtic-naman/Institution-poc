import { useState } from "react";

import { api, CaseException } from "../api";
import { label, moment } from "../labels";
import { Badge, Notice, Origin, useAction } from "../ui";

export default function ExceptionCard({ x, onChange, showCase }: { x: CaseException; onChange: () => void; showCase?: boolean }) {
  const [note, setNote] = useState("");
  const { busy, error, run } = useAction();
  const move = (status: string) => run(status, async () => { await api.handleException(x.id, { status, note: note.trim() || null }); setNote(""); onChange(); });
  const active = x.status === "open" || x.status === "acknowledged";
  return (
    <article className={`exception ${active ? x.severity : "closed"}`}>
      <header>
        <h3>{showCase && <a href={`#/cases/${x.case_id}`}>{x.case_ref}</a>} {x.title}</h3>
        <span><Badge value={x.severity} /> <Badge value={x.status} /></span>
      </header>
      <p><strong>Why flagged?</strong> {x.reason} <span className="muted">Rule {x.rule_id}</span></p>
      <p><strong>Standard action:</strong> {x.standard_action}</p>
      {x.ai_explanation && (
        <div className="ai"><Origin source="ai_extracted" /><p>{x.ai_explanation}</p><p><strong>Suggested next step:</strong> {x.ai_action}</p></div>
      )}
      <p className="muted">
        Raised {moment(x.created_at)}{x.ai_generated_at && `. AI explanation ${moment(x.ai_generated_at)}`}
        {x.handled_by && `. ${label(x.status)}, last handled by ${x.handled_by}`}{x.note && `. Note: ${x.note}`}
      </p>
      {x.status === "cleared" ? <p className="muted">Closed by the rules: the condition is no longer true.</p> : (
        <div className="bar">
          {active && <input aria-label={`Note for ${x.title}`} maxLength={1000} placeholder="Example: Client confirmed by phone (needed to resolve)" value={note} onChange={(e) => setNote(e.target.value)} />}
          {x.status === "open" && <button disabled={!!busy} onClick={() => move("acknowledged")}>Acknowledge</button>}
          {active && <button disabled={!!busy || !(note.trim() || x.note)} onClick={() => move("resolved")}>Resolve</button>}
          {x.status !== "open" && <button disabled={!!busy} onClick={() => move("open")}>Reopen</button>}
        </div>
      )}
      {error && <Notice kind="error">{error}</Notice>}
    </article>
  );
}
