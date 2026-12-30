import { useState } from "react";

import { api, Deadline, ExchangeCase } from "../api";
import { day, label, moment } from "../labels";
import { Badge, History, Labelled, Loading, Notice, Origin, Panel, useAction, useLoad } from "../ui";
import CaseForm from "./CaseForm";
import ExceptionCard from "./ExceptionCard";

function DeadlineBox({ c, field, onSaved }: { c: ExchangeCase; field: "identification" | "completion"; onSaved: (c: ExchangeCase) => void }) {
  const d: Deadline = c.deadlines[field];
  const [mode, setMode] = useState<"" | "set" | "remove">("");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const { busy, error, run } = useAction();
  const close = () => { setMode(""); setValue(""); setReason(""); };
  const save = () => run("save", async () => { onSaved(await api.override(c.id, { field, value: mode === "set" ? value : null, reason })); close(); });
  return (
    <div className="deadline">
      <h3>{label(field)} deadline</h3>
      <p className="date">{d.in_force ? day(d.in_force) : "Manual review required"}</p>
      {d.override && !d.override.outdated ? <>
        <span className="origin staff_confirmed">Staff override</span>
        <small>Calculated: {d.calculated ? day(d.calculated) : "no date (manual review)"}. Changed by {d.override.by}, {moment(d.override.at)}. Reason: {d.override.reason}</small>
      </> : d.calculated && <><Origin source="calculated" />{c.proposed_rule && <span className="badge action_required">Proposed rule</span>}</>}
      {d.override?.outdated && <Notice kind="warn">The override to {day(d.override.value)} is not in use, because the case dates or type changed after it. Enter it again if it still applies.</Notice>}
      <small>Rule version: {c.calculation.rule_version}</small>
      {!mode ? (
        <div className="bar"><button className="quiet" onClick={() => setMode("set")}>Override</button>{d.override && <button className="quiet" onClick={() => setMode("remove")}>Remove override</button>}</div>
      ) : (
        <div>
          {mode === "set" && <Labelled text="Confirmed date"><input type="date" value={value} onChange={(e) => setValue(e.target.value)} /></Labelled>}
          <Labelled text="Reason (required)"><input value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} /></Labelled>
          {error && <Notice kind="error">{error}</Notice>}
          <div className="bar"><button className="primary" disabled={!!busy || reason.trim().length < 3 || (mode === "set" && !value)} onClick={save}>{mode === "set" ? "Save override" : "Remove override"}</button><button onClick={close}>Cancel</button></div>
        </div>
      )}
    </div>
  );
}

export default function CaseDetail({ id }: { id: number }) {
  const { data: c, setData, error, reload } = useLoad(() => api.case(id), [id]);
  const [editing, setEditing] = useState(false);
  const { busy, error: actionError, run } = useAction();
  if (!c) return <Loading error={error} retry={reload} />;
  const active = c.exceptions.filter((x) => x.status === "open" || x.status === "acknowledged");
  const closed = c.exceptions.filter((x) => !active.includes(x));
  const unexplained = active.some((x) => !x.ai_explanation);
  const explain = () => run("explain", async () => { try { setData(await api.explainCase(id)); } catch (e) { reload(); throw e; } });
  const facts: [string, string][] = [
    ["Case owner", c.case_owner ?? "Not recorded"], ["Transfer date", day(c.relinquished_transfer_date)], ["Tax return due date", day(c.tax_return_due_date)],
    ["Replacement acquired", day(c.replacement_acquisition_date)], ["Identification", label(c.identification_status)],
    ["Identification received", day(c.identification_received_date)], ["Replacement property", label(c.replacement_property_status)], ["Last update", moment(c.last_updated_at)],
  ];
  return (
    <>
      <div className="title">
        <div><a href="#/cases">← Exchange cases</a><h1>{c.ref} <span className="muted">{label(c.exchange_type)} exchange</span></h1></div>
        {!editing && <button onClick={() => setEditing(true)}>Edit case</button>}
      </div>
      {editing && <CaseForm existing={c} onSaved={(s) => { setData(s); setEditing(false); }} onCancel={() => setEditing(false)} />}
      <div className="two wide-left">
        <div>
          <Panel title="Deadlines">
            {!c.calculation.basis.startsWith("Manual") ? null : <Notice kind="warn">{c.calculation.basis}</Notice>}
            {c.proposed_rule && <Notice kind="warn"><strong>Proposed rule, not approved.</strong> Institutional 1031 has not approved date rules for {c.exchange_type} exchanges. Use these dates for internal review only.</Notice>}
            {c.calculation.shortened && <Notice>The completion period is shortened by the tax return due date.</Notice>}
            {c.calculation.check_tax_year && <Notice kind="warn">Check the tax return due date. The return for the transfer year is normally due the year after the transfer.</Notice>}
            <div className="deadlines">
              <DeadlineBox c={c} field="identification" onSaved={setData} />
              <DeadlineBox c={c} field="completion" onSaved={setData} />
            </div>
            <h3>Calculation basis</h3>
            {!c.calculation.basis.startsWith("Manual") && <p>{c.calculation.basis}</p>}
            <p className="muted">Inputs: {Object.entries(c.calculation.inputs).map(([k, v]) => `${label(k)}: ${v ? (/^\d{4}-/.test(v) ? day(v) : label(v)) : "none"}`).join("; ")}.</p>
            <p className="muted">Calculated dates are planning indicators. They must be verified by authorized Institutional 1031 personnel and qualified tax counsel.</p>
          </Panel>
          <Panel title={`Exceptions (${active.length})`} aside={unexplained && <button className="primary" onClick={explain} disabled={!!busy}>{busy ? "Writing explanation…" : "Explain with AI"}</button>}>
            {actionError && <Notice kind="error" action={<button onClick={explain}>Try again</button>}>{actionError} The flags are saved.</Notice>}
            {!active.length && <p className="muted">The rules found nothing that needs attention.</p>}
            {active.map((x) => <ExceptionCard key={x.id} x={x} onChange={reload} />)}
            {!!closed.length && <details><summary>Closed exceptions ({closed.length})</summary>{closed.map((x) => <ExceptionCard key={x.id} x={x} onChange={reload} />)}</details>}
          </Panel>
        </div>
        <div>
          <Panel title="Case details" aside={<span className="origin user_entered">Entered by staff</span>}>
            <dl className="plain">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            {c.notes && <><h3>Notes</h3><p className="pre">{c.notes}</p></>}
          </Panel>
          <Panel title="Milestones">
            <ul className="spaced">{c.milestones.map((m) => <li key={m.type}><strong>{m.description}</strong> <Badge value={m.status} /><small>{m.status === "confirmed" ? `Confirmed ${day(m.confirmed_at)}` : m.due_date ? `Due ${day(m.due_date)}` : "No date"}</small></li>)}</ul>
          </Panel>
          <Panel title="Tasks">
            {!c.open_tasks.length ? <p className="muted">No tasks.</p> : <ul className="spaced">{c.open_tasks.map((t, i) => <li key={i}>{t.description} <Badge value={t.status} /><small>{t.owner ?? "No owner"}{t.due_date && `, due ${day(t.due_date)}`}</small></li>)}</ul>}
          </Panel>
          {!!c.override_history.length && <Panel title="Override history"><ul className="spaced">{c.override_history.map((o, i) => (
            <li key={i}><strong>{label(o.field)}</strong>: {o.original ? day(o.original) : "no date"} → {o.value ? day(o.value) : "override removed"}<small>{o.by}, {moment(o.at)}. {o.reason}</small></li>
          ))}</ul></Panel>}
          <Panel title="History"><History events={c.history} /></Panel>
        </div>
      </div>
    </>
  );
}
