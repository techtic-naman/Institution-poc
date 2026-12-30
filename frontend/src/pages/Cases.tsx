import { useState } from "react";

import { api } from "../api";
import { day, label, OPTIONS } from "../labels";
import { Badge, Loading, Select, useLoad } from "../ui";
import { startFilters } from "./filters";
import ImportCsv from "./ImportCsv";

export default function Cases() {
  const [filters, setFilters] = useState(() => startFilters({ q: "", exchange_type: "", severity: "", manual_review: "" }));
  const { data, error, reload } = useLoad(() => api.cases(filters), [filters]);
  const set = (key: string) => (value: string) => setFilters({ ...filters, [key]: value });
  return (
    <>
      <div className="title"><h1>Exchange cases</h1><a className="button primary" href="#/cases/new">New case</a></div>
      <div className="bar filters">
        <input type="search" placeholder="Case number, owner or note" aria-label="Search cases" value={filters.q} onChange={(e) => set("q")(e.target.value)} />
        <Select name="Exchange type" blank="All types" value={filters.exchange_type} options={OPTIONS.exchangeType} onChange={set("exchange_type")} />
        <Select name="Severity" blank="All severities" value={filters.severity} options={[...OPTIONS.severity, "none"]} onChange={set("severity")} />
        <label className="check"><input type="checkbox" checked={!!filters.manual_review} onChange={(e) => set("manual_review")(e.target.checked ? "true" : "")} />Manual date review only</label>
      </div>
      {!data || error ? <Loading error={error} retry={reload} /> : !data.length ? <p className="empty">No cases match these filters.</p> : (
        <div className="scroll"><table>
          <thead><tr><th>Case</th><th>Type</th><th>Identification deadline</th><th>Completion deadline</th><th>Identification</th><th>Replacement</th><th>Exceptions</th><th>Last update</th></tr></thead>
          <tbody>{data.map((c) => (
            <tr key={c.id}>
              <td><a href={`#/cases/${c.id}`}>{c.ref}</a><small>{c.case_owner ?? "No owner"}</small></td>
              <td>{label(c.exchange_type)}</td>
              {c.manual_review_required && !c.overridden ? <td colSpan={2}><Badge value="manual_review_required" /></td> : <>
                <td>{day(c.identification_deadline)}</td>
                <td>{day(c.completion_deadline)}{c.overridden && <small>Staff override</small>}{c.proposed_rule && <small>Proposed rule, not approved</small>}</td>
              </>}
              <td>{label(c.identification_status)}</td>
              <td>{label(c.replacement_property_status)}</td>
              <td>{c.top_severity ? <><Badge value={c.top_severity} />{c.active_exceptions > 1 && <small>and {c.active_exceptions - 1} more</small>}</> : "None"}</td>
              <td>{day(c.last_updated_at)}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      <ImportCsv kind="exchange-cases" onDone={reload} />
    </>
  );
}
