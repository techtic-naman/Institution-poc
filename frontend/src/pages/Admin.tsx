import { useEffect, useState } from "react";

import { api, User } from "../api";
import { label } from "../labels";
import { Labelled, Loading, Notice, Panel, useAction, useLoad } from "../ui";

const RULE_TEXT = {
  reverse: "45 and 180 days from the date the titleholder bought the new property. Once the sale is entered, an earlier tax return due date applies.",
  improvement: "From the sale, or from the purchase if that came first. An earlier tax return due date applies once the sale is entered.",
};

export default function Admin({ user }: { user: User }) {
  const { data, setData, error, reload } = useLoad(api.adminSettings, []);
  const [values, setValues] = useState<Record<string, string>>({});
  const [asking, setAsking] = useState(false);
  const [done, setDone] = useState("");
  const { busy, error: actionError, run } = useAction();
  const allowed = user.role === "admin";
  useEffect(() => { if (data) setValues(Object.fromEntries(data.thresholds.map((t) => [t.name, String(t.value)]))); }, [data]);
  if (!data) return <Loading error={error} retry={reload} />;
  const save = () => run("save", async () => {
    setDone("");
    setData(await api.saveThresholds(Object.fromEntries(Object.entries(values).map(([k, v]) => [k, Number(v)]))));
    setDone("Thresholds saved. All cases were checked again.");
  });
  const switchRule = (name: "reverse" | "improvement", on: boolean) => run(name, async () => {
    setDone("");
    setData(await api.saveDateRules({ [name]: on }));
    setDone(`Proposed ${name} rule switched ${on ? "on" : "off"}. All cases were calculated again.`);
  });
  const reset = () => run("reset", async () => {
    setDone("");
    const { loaded } = await api.reset();
    setAsking(false);
    reload();
    setDone(`Demo data reloaded: ${loaded.enquiries} enquiries and ${loaded.exchange_cases} cases.`);
  });
  return (
    <>
      <div className="title"><h1>Demo admin</h1></div>
      {!allowed && <Notice>You can view these settings. Only the demo administrator can change them.</Notice>}
      {actionError && <Notice kind="error">{actionError}</Notice>}
      {done && <Notice kind="ok">{done}</Notice>}
      <Panel title="Thresholds">
        <Notice kind="warn">These values are illustrative. They are not Institutional 1031 policy.</Notice>
        <form onSubmit={(e) => { e.preventDefault(); save(); }}>
          <div className="grid">{data.thresholds.map((t) => (
            <Labelled key={t.name} text={label(t.name)} hint={`Default ${t.default}. Allowed: ${t.min} to ${t.max}.`}>
              <input type="number" required disabled={!allowed} min={t.min} max={t.max} value={values[t.name] ?? ""} onChange={(e) => setValues({ ...values, [t.name]: e.target.value })} />
            </Labelled>
          ))}</div>
          {allowed && <button className="primary" disabled={!!busy}>{busy === "save" ? "Saving…" : "Save thresholds"}</button>}
        </form>
      </Panel>
      <Panel title="Proposed date rules">
        <Notice kind="warn">Not approved by Institutional 1031. Keep these off in client demos until their tax reviewer has approved them in writing.</Notice>
        <table><thead><tr><th>Exchange type</th><th>How dates are calculated when on</th><th>Status</th>{allowed && <th>Change</th>}</tr></thead>
          <tbody>{data.date_rules.map((r) => (
            <tr key={r.name}><td>{label(r.name)}<small>{r.version}</small></td><td>{RULE_TEXT[r.name]}</td><td>{r.enabled ? "On" : "Off: manual review required"}</td>
              {allowed && <td><button disabled={!!busy} aria-label={`Switch the ${r.name} rule ${r.enabled ? "off" : "on"}`} onClick={() => switchRule(r.name, !r.enabled)}>{busy === r.name ? "Saving…" : r.enabled ? "Switch off" : "Switch on"}</button></td>}</tr>
          ))}</tbody></table>
      </Panel>
      <Panel title="Exception rules">
        <table><thead><tr><th>Rule</th><th>Flag</th><th>Standard action</th></tr></thead>
          <tbody>{data.exception_rules.map((r) => <tr key={r.rule_id}><td>{r.rule_id}</td><td>{r.title}</td><td>{r.action}</td></tr>)}</tbody></table>
        <p className="muted">Deadline rule version: {data.deadline_rule_version}</p>
      </Panel>
      <Panel title="AI use">
        <p>{data.ai.model}: {data.ai.runs} runs, {data.ai.failed} failed or partly rejected, {data.ai.input_tokens.toLocaleString()} input and {data.ai.output_tokens.toLocaleString()} output tokens since the last reset.</p>
      </Panel>
      {allowed && <Panel title="Sample data">
        <p>Resetting deletes every enquiry, case, exception and history entry, including ones you added, and loads the original sample set.</p>
        {asking ? <div className="bar"><button className="danger" disabled={!!busy} onClick={reset}>{busy === "reset" ? "Resetting…" : "Delete everything and reload"}</button><button onClick={() => setAsking(false)}>Cancel</button></div>
          : <button onClick={() => setAsking(true)}>Reset demo data</button>}
      </Panel>}
    </>
  );
}
