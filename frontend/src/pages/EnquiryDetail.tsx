import { useEffect, useState } from "react";

import { api, Enquiry, FieldValue, Tracked } from "../api";
import { day, label, moment, OPTIONS, shown } from "../labels";
import { Badge, History, Loading, Notice, Origin, Panel, Select, useAction, useLoad } from "../ui";

type Save = (body: Record<string, unknown>) => Promise<boolean>;

function Fact({ name, field, currency, busy, save }: { name: string; field: Tracked; currency: string; busy: boolean; save: Save }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const start = () => { setDraft(field.value === null ? "" : String(field.value)); setEditing(true); };
  const commit = async () => {
    const value: FieldValue = draft.trim() === "" ? null : name === "estimated_value" ? Number(draft) : draft.trim();
    if (await save({ [name]: value })) setEditing(false);
  };
  const options = name === "transaction_stage" ? OPTIONS.stage : name === "classification" ? OPTIONS.classification : null;
  const type = name === "estimated_value" ? "number" : name === "expected_closing_date" ? "date" : "text";
  const differs = field.source !== "ai_extracted" && field.ai_value != null && field.ai_value !== "unknown" && String(field.ai_value) !== String(field.value);
  return (
    <div className="fact">
      <dt>{label(name)}</dt>
      <dd>
        {editing ? (
          <span className="bar">
            {options ? <Select name={label(name)} value={draft} options={options} onChange={setDraft} />
              : <input autoFocus type={type} aria-label={label(name)} value={draft} onChange={(e) => setDraft(e.target.value)} />}
            <button className="primary" disabled={busy || (!!options && !draft)} onClick={commit}>Save</button>
            <button onClick={() => setEditing(false)}>Cancel</button>
          </span>
        ) : (
          <>
            <span className="value">{shown(name, field.value, currency)}</span> <Origin source={field.source} />
            <span className="bar inline">
              {(field.source === "ai_extracted" || field.source === "user_entered") && <button className="quiet" disabled={busy} onClick={() => save({ [name]: field.value })} aria-label={`Confirm ${label(name)}`}>Confirm</button>}
              <button className="quiet" disabled={busy} onClick={start} aria-label={`Edit ${label(name)}`}>Edit</button>
            </span>
            {field.evidence && field.evidence !== field.value && <small>From the enquiry: “{field.evidence}”</small>}
            {field.by && <small>By {field.by}, {moment(field.at)}</small>}
            {differs && <small>The AI read: {shown(name, field.ai_value ?? null, currency)}</small>}
          </>
        )}
      </dd>
    </div>
  );
}

function Draft({ e, busy, save }: { e: Enquiry; busy: boolean; save: Save }) {
  const [text, setText] = useState(e.email_draft);
  const [copied, setCopied] = useState(false);
  const { data: ref } = useLoad(api.reference, []);
  useEffect(() => setText(e.email_draft), [e.email_draft]);
  const copy = async () => { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 2000); };
  return (
    <Panel title="Email draft" aside={e.email_draft_edited ? <span className="origin staff_confirmed">Edited by staff</span> : e.email_draft && <Origin source="ai_extracted" />}>
      <p className="muted">This app cannot send email. Edit the draft, fill in the placeholders, then copy it into your own email.</p>
      <textarea aria-label="Email draft" rows={12} maxLength={5000} value={text} onChange={(ev) => setText(ev.target.value)} />
      <div className="bar">
        <button className="primary" disabled={busy || text === e.email_draft} onClick={() => save({ email_draft: text })}>Save draft</button>
        <button onClick={copy} disabled={!text}>{copied ? "Copied" : "Copy"}</button>
        {e.email_draft_edited && e.analysis && <button disabled={busy} onClick={() => save({ email_draft: null })}>Use AI draft again</button>}
        <select aria-label="Start from an example" value="" onChange={(ev) => { const x = ref?.email_examples.find((i) => i.kind === ev.target.value); if (x) setText(x.text); }}>
          <option value="">Start from an example…</option>
          {ref?.email_examples.map((x) => <option key={x.kind} value={x.kind}>{label(x.kind)}</option>)}
        </select>
      </div>
    </Panel>
  );
}

const ALWAYS = ["property_location", "estimated_value", "expected_closing_date", "transaction_stage"];

export default function EnquiryDetail({ id }: { id: number }) {
  const { data: e, setData, error, reload } = useLoad(() => api.enquiry(id), [id]);
  const { busy, failed, error: actionError, run } = useAction();
  if (!e) return <Loading error={error} retry={reload} />;
  const save: Save = (body) => run("save", async () => setData(await api.editEnquiry(id, body)));
  const analyse = () => run("analyse", async () => { try { setData(await api.analyse(id)); } catch (x) { reload(); throw x; } });
  const kind = String(e.classification.value ?? "");
  const extra = [
    ...(e.fields.closing_timing_text.value ? ["closing_timing_text"] : []),
    ...(kind === "reverse_exchange" ? ["relinquished_sale_status"] : []),
    ...(kind === "improvement_exchange" ? ["improvement_scope"] : []),
  ];
  const a = e.analysis;
  return (
    <>
      <div className="title">
        <div><a href="#/enquiries">← Enquiries</a><h1>{e.ref} <Badge value={e.status} /> <Badge value={e.priority.label} /></h1></div>
        <div className="bar">
          <button className={a ? "" : "primary"} onClick={analyse} disabled={!!busy}>{busy === "analyse" ? "Analysing, usually about 5 seconds…" : a ? "Analyse again" : "Analyse with AI"}</button>
          {a && (e.status === "reviewed"
            ? <button disabled={!!busy} onClick={() => save({ reviewed: false })}>Reopen review</button>
            : <button className="primary" disabled={!!busy} onClick={() => save({ reviewed: true })}>Mark as reviewed</button>)}
        </div>
      </div>
      {actionError && <Notice kind="error">{actionError}{failed === "analyse" && " The enquiry is saved."}</Notice>}
      {e.status === "analysis_failed" && !actionError && <Notice kind="error">The last AI analysis failed. The enquiry is saved. You can try again.</Notice>}
      {e.needs_human_review && <Notice kind="warn"><strong>Human review needed.</strong><ul>{e.review_reasons.map((r) => <li key={r}>{r}</li>)}</ul></Notice>}
      {e.status === "reviewed" && <Notice kind="ok">Reviewed by {e.reviewed_by}, {moment(e.reviewed_at)}.</Notice>}

      <div className="two wide-left">
        <div>
          <Panel title="Original enquiry" aside={<span className="muted">{label(e.source_channel)}, {moment(e.received_at)}</span>}>
            <blockquote>{e.narrative}</blockquote>
            <p className="muted">{[e.contact_name, e.contact_role && label(e.contact_role), e.referral_partner_name, e.contact_email, e.contact_phone].filter(Boolean).join(" · ") || "No contact details"}</p>
          </Panel>
          <Panel title="Type and facts" aside={a && <span className="muted">Suggestions until staff confirm them</span>}>
            <dl className="facts">
              <Fact name="classification" field={e.classification} currency={e.currency} busy={!!busy} save={save} />
              {[...ALWAYS, ...extra].map((n) => <Fact key={n} name={n} field={e.fields[n]} currency={e.currency} busy={!!busy} save={save} />)}
            </dl>
          </Panel>
          <Draft e={e} busy={!!busy} save={save} />
        </div>
        <div>
          <Panel title="Why this priority?" aside={<Origin source="calculated" />}>
            <Badge value={e.priority.label} />
            <ul>{e.priority.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            <p className="muted">Set by fixed rules, not by AI. The rules are illustrative.</p>
          </Panel>
          {a ? <>
            <Panel title="Why this type?" aside={<Origin source="ai_extracted" />}>
              {a.evidence.length ? a.evidence.map((q) => <blockquote key={q}>{q}</blockquote>) : <p className="muted">The AI gave no supporting text.</p>}
              <p>AI confidence: {Math.round(a.confidence * 100)}% <span className="muted">(a rough signal, not a probability)</span></p>
            </Panel>
            <Panel title={`Missing information (${e.missing_information.length})`}>
              {!e.missing_information.length ? <p className="muted">No key facts are missing.</p> :
                <ul className="spaced">{e.missing_information.map((g) => <li key={g.field}><strong>{label(g.field)}</strong><small>{g.reason}</small></li>)}</ul>}
            </Panel>
            <Panel title="Suggested actions" aside={<Origin source="ai_extracted" />}>
              <ul className="spaced">{a.recommended_actions.map((x) => <li key={x}>{x}</li>)}</ul>
            </Panel>
          </> : <Panel title="AI analysis"><p className="muted">Not analysed yet. The AI suggests a type, facts, next steps and an email draft.</p></Panel>}
          <Panel title="History">
            {a && <p className="muted">Last analysis: {a.model}, prompt {a.prompt_version}, {day(a.created_at)}. Runs: {a.run_count}.</p>}
            <History events={e.history} />
          </Panel>
        </div>
      </div>
    </>
  );
}
