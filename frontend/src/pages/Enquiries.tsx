import { useState } from "react";

import { api } from "../api";
import { day, label, OPTIONS } from "../labels";
import { Badge, Loading, Notice, Select, useAction, useLoad } from "../ui";
import { startFilters } from "./filters";
import ImportCsv from "./ImportCsv";

export default function Enquiries() {
  const [filters, setFilters] = useState(() => startFilters({ q: "", classification: "", priority: "", status: "", needs_review: "" }));
  const { data, error, reload } = useLoad(() => api.enquiries(filters), [filters]);
  const { busy, error: runError, run } = useAction();
  const [progress, setProgress] = useState("");
  const set = (key: string) => (value: string) => setFilters({ ...filters, [key]: value });
  const waiting = (data ?? []).filter((e) => e.status === "new" || e.status === "analysis_failed");

  const analyseAll = () => run("all", async () => {
    const errors: string[] = [];
    for (const [i, e] of waiting.entries()) {
      setProgress(`Analysing ${i + 1} of ${waiting.length}…`);
      try { await api.analyse(e.id); } catch (x) { errors.push((x as Error).message); }
    }
    if (errors.length) throw new Error(`${errors.length} of ${waiting.length} could not be analysed. ${errors[0]}`);
  }).then(reload);

  return (
    <>
      <div className="title"><h1>Enquiries</h1>
        <div className="bar">
          {!!waiting.length && <button onClick={analyseAll} disabled={!!busy}>{busy ? progress : `Analyse ${waiting.length} waiting`}</button>}
          <a className="button primary" href="#/enquiries/new">New enquiry</a>
        </div>
      </div>
      {runError && <Notice kind="error">{runError} The enquiries are saved.</Notice>}
      <div className="bar filters">
        <input type="search" placeholder="Search" aria-label="Search enquiries" value={filters.q} onChange={(e) => set("q")(e.target.value)} />
        <Select name="Type" blank="All types" value={filters.classification} options={OPTIONS.classification} onChange={set("classification")} />
        <Select name="Priority" blank="All priorities" value={filters.priority} options={OPTIONS.priority} onChange={set("priority")} />
        <Select name="Status" blank="All statuses" value={filters.status} options={OPTIONS.enquiryStatus} onChange={set("status")} />
        <label className="check"><input type="checkbox" checked={!!filters.needs_review} onChange={(e) => set("needs_review")(e.target.checked ? "true" : "")} />Needs human review</label>
      </div>
      {!data || error ? <Loading error={error} retry={reload} /> : !data.length ? <p className="empty">No enquiries match these filters.</p> : (
        <div className="scroll"><table>
          <thead><tr><th>Enquiry</th><th>Received</th><th>Type</th><th>Location</th><th>Closing</th><th>Missing</th><th>Priority</th><th>Status</th></tr></thead>
          <tbody>{data.map((e) => (
            <tr key={e.id}>
              <td><a href={`#/enquiries/${e.id}`}>{e.ref}</a><small>{e.contact_name}{e.referral_partner_name && `, ${e.referral_partner_name}`}</small></td>
              <td>{day(e.received_at)}</td>
              <td>{label(e.classification.value ? String(e.classification.value) : "not_analysed")}</td>
              <td>{e.property_location ?? "—"}</td>
              <td>{day(e.expected_closing_date)}</td>
              <td>{e.status === "new" ? "—" : e.missing_count}</td>
              <td><Badge value={e.priority.label} /></td>
              <td><Badge value={e.status} />{e.needs_human_review && <Badge value="human_review_needed" />}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      <ImportCsv kind="enquiries" onDone={reload} />
    </>
  );
}
