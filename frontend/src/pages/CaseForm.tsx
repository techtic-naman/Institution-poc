import { FormEvent, useState } from "react";

import { api, ExchangeCase, Task } from "../api";
import { OPTIONS } from "../labels";
import { Labelled, Notice, Panel, Select, useAction, useLoad } from "../ui";

const DATES = [
  ["relinquished_transfer_date", "Transfer date of the property sold", "The 45 and 180 days start here when the old property is sold first."],
  ["tax_return_due_date", "Tax return due date", "Include any filed extension. For the year of the transfer."],
  ["replacement_acquisition_date", "Replacement acquisition date", "When the purchase closed. In a reverse exchange, when the titleholder took ownership."],
  ["identification_received_date", "Identification received date", "When staff confirmed receipt."],
] as const;

export default function CaseForm({ existing, onSaved, onCancel }: { existing?: ExchangeCase; onSaved?: (c: ExchangeCase) => void; onCancel?: () => void }) {
  const [form, setForm] = useState({
    exchange_type: existing?.exchange_type ?? "deferred",
    case_owner: existing?.case_owner ?? "",
    relinquished_transfer_date: existing?.relinquished_transfer_date ?? "",
    tax_return_due_date: existing?.tax_return_due_date ?? "",
    replacement_acquisition_date: existing?.replacement_acquisition_date ?? "",
    identification_received_date: existing?.identification_received_date ?? "",
    identification_status: existing?.identification_status ?? "not_started",
    replacement_property_status: existing?.replacement_property_status ?? "not_identified",
    notes: existing?.notes ?? "",
    step_text: existing?.next_expected_milestone?.text ?? "",
    step_date: existing?.next_expected_milestone?.date ?? "",
  });
  const [tasks, setTasks] = useState<Task[]>(existing?.open_tasks ?? []);
  const { data: ref } = useLoad(api.reference, []);
  const { busy, error, run } = useAction();
  const set = (key: keyof typeof form) => (value: string) => setForm({ ...form, [key]: value });
  const setTask = (i: number, change: Partial<Task>) => setTasks(tasks.map((t, n) => (n === i ? { ...t, ...change } : t)));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run("save", async () => {
      const { step_text, step_date, ...rest } = form;
      if (!!step_text.trim() !== !!step_date) throw new Error("Enter both the text and the date of the next milestone, or neither.");
      const body = {
        ...Object.fromEntries(Object.entries(rest).map(([k, v]) => [k, k === "notes" ? v : v || null])),
        next_expected_milestone: step_date ? { text: step_text, date: step_date } : null,
        open_tasks: tasks.map((t) => ({ ...t, owner: t.owner || null, due_date: t.due_date || null })),
      };
      const saved = existing ? await api.editCase(existing.id, body) : await api.createCase(body);
      if (onSaved) onSaved(saved); else window.location.hash = `#/cases/${saved.id}`;
    });
  };
  return (
    <form onSubmit={submit}>
      {!existing && <div className="title"><h1>New exchange case</h1></div>}
      <Panel title={existing ? "Edit case" : "Case"}>
        <div className="grid">
          <Labelled text="Exchange type" hint="Deferred exchanges get calculated dates. Other types need manual review, unless a proposed rule is switched on in Demo admin."><Select value={form.exchange_type} options={OPTIONS.exchangeType} onChange={set("exchange_type")} /></Labelled>
          <Labelled text="Case owner">
            <input list="owners" placeholder="Choose or type a name" maxLength={100} value={form.case_owner} onChange={(e) => set("case_owner")(e.target.value)} />
            <datalist id="owners">{ref?.case_owners.map((o) => <option key={o} value={o} />)}</datalist>
          </Labelled>
          <Labelled text="Identification status"><Select value={form.identification_status} options={OPTIONS.identification} onChange={set("identification_status")} /></Labelled>
          <Labelled text="Replacement property status"><Select value={form.replacement_property_status} options={OPTIONS.replacement} onChange={set("replacement_property_status")} /></Labelled>
          {DATES.map(([key, text, hint]) => <Labelled key={key} text={text} hint={hint}><input type="date" value={form[key]} onChange={(e) => set(key)(e.target.value)} /></Labelled>)}
          <Labelled text="Next expected milestone"><input maxLength={300} placeholder="Example: Property inspection" value={form.step_text} onChange={(e) => set("step_text")(e.target.value)} /></Labelled>
          <Labelled text="Milestone date"><input type="date" value={form.step_date} onChange={(e) => set("step_date")(e.target.value)} /></Labelled>
        </div>
        <h3>Tasks</h3>
        {tasks.map((t, i) => (
          <div className="bar" key={i}>
            <input required aria-label="Task" placeholder="Example: Call the title company" value={t.description} onChange={(e) => setTask(i, { description: e.target.value })} />
            <input aria-label="Task owner" placeholder="Owner" value={t.owner ?? ""} onChange={(e) => setTask(i, { owner: e.target.value })} />
            <input type="date" aria-label="Task due date" value={t.due_date ?? ""} onChange={(e) => setTask(i, { due_date: e.target.value })} />
            <label className="check"><input type="checkbox" checked={t.status === "done"} onChange={(e) => setTask(i, { status: e.target.checked ? "done" : "open" })} />Done</label>
            <button type="button" className="quiet" onClick={() => setTasks(tasks.filter((_, n) => n !== i))}>Remove</button>
          </div>
        ))}
        <button type="button" onClick={() => setTasks([...tasks, { description: "", owner: "", due_date: "", status: "open" }])}>Add task</button>
        <Labelled text="Notes"><textarea rows={3} placeholder="Example: Client is touring properties. Next call on Friday." maxLength={5000} value={form.notes} onChange={(e) => set("notes")(e.target.value)} /></Labelled>
        {error && <Notice kind="error">{error}</Notice>}
        <div className="bar">
          <button className="primary" disabled={!!busy}>{busy ? "Saving…" : "Save case"}</button>
          {onCancel ? <button type="button" onClick={onCancel}>Cancel</button> : <a className="button" href="#/cases">Cancel</a>}
        </div>
      </Panel>
    </form>
  );
}
