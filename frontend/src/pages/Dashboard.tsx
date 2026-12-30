import { api } from "../api";
import { day, label, OPTIONS } from "../labels";
import { Badge, Loading, Notice, Panel, saveFile, useAction, useLoad } from "../ui";

function Counts({ values, link }: { values: [string, number][]; link: (key: string) => string }) {
  return (
    <ul className="counts">
      {values.map(([k, n]) => <li key={k}><a href={link(k)}><Badge value={k} /><strong>{n}</strong></a></li>)}
    </ul>
  );
}

export default function Dashboard() {
  const { data, error, reload } = useLoad(api.dashboard, []);
  const { busy, error: downloadError, run } = useAction();
  if (!data) return <Loading error={error} retry={reload} />;
  const { enquiries: e, cases: c } = data;
  const download = () => run("download", async () => saveFile(await api.testData(), "institutional-1031-test-data.zip"));
  return (
    <>
      <div className="title"><h1>Dashboard <small className="muted">As of {day(data.as_of)}</small></h1>
        <button onClick={download} disabled={!!busy} title="The made-up enquiries and cases used for this demo and its scores, as CSV files">{busy ? "Preparing…" : "Download test data"}</button></div>
      {downloadError && <Notice kind="error">{downloadError}</Notice>}
      <div className="two">
        <Panel title="Referral enquiries" aside={<a href="#/enquiries">Open list</a>}>
          <p className="figures"><b>{e.total}</b> enquiries <b>{e.needs_human_review}</b> need human review <b>{e.by_status.new ?? 0}</b> not analysed</p>
          <Counts values={OPTIONS.priority.map((p) => [p, e.by_priority[p] ?? 0])} link={(p) => `#/enquiries?priority=${p}`} />
          <h3>Waiting for review</h3>
          {!data.enquiries_to_review.length && <p className="muted">Every enquiry has been reviewed.</p>}
          <ul className="rows">
            {data.enquiries_to_review.map((r) => (
              <li key={r.id}><a href={`#/enquiries/${r.id}`}>
                <span><strong>{r.ref}</strong> {r.contact_name ?? "No contact name"}<small>{label(r.classification.value ? String(r.classification.value) : "not_analysed")}</small></span>
                <Badge value={r.priority.label} />
              </a></li>
            ))}
          </ul>
        </Panel>
        <Panel title="Exchange cases" aside={<a href="#/cases">Open list</a>}>
          <p className="figures"><b>{c.total}</b> cases <b>{c.with_exceptions}</b> with exceptions <b>{c.manual_review_required}</b> need manual date review</p>
          <Counts values={OPTIONS.severity.map((s) => [s, c.exceptions_by_severity[s] ?? 0])} link={(s) => `#/cases?severity=${s}`} />
          <h3>Most serious exceptions</h3>
          {!data.top_exceptions.length && <p className="muted">No active exceptions.</p>}
          <ul className="rows">
            {data.top_exceptions.map((x) => (
              <li key={x.id}><a href={`#/cases/${x.case_id}`}><span><strong>{x.case_ref}</strong> {x.title}<small>{x.reason}</small></span><Badge value={x.severity} /></a></li>
            ))}
          </ul>
        </Panel>
      </div>
      <Panel title="Unconfirmed deadlines in the next 30 days">
        {!data.upcoming_deadlines.length ? <p className="muted">None.</p> : (
          <table><thead><tr><th>Case</th><th>Deadline</th><th>Date</th><th>Days left</th></tr></thead>
            <tbody>{data.upcoming_deadlines.map((d) => (
              <tr key={`${d.case_id}${d.kind}`}><td><a href={`#/cases/${d.case_id}`}>{d.case_ref}</a></td><td>{label(d.kind)}{d.proposed_rule && <small>Proposed rule, not approved</small>}</td><td>{day(d.date)}</td><td>{d.days}</td></tr>
            ))}</tbody></table>
        )}
      </Panel>
    </>
  );
}
