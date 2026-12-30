import { useState } from "react";

import { api } from "../api";
import { day, label } from "../labels";
import { Badge, Loading, Panel, useLoad } from "../ui";
import ExceptionCard from "./ExceptionCard";

export default function Exceptions() {
  const { data, error, reload } = useLoad(api.dailyReport, []);
  const [only, setOnly] = useState("");
  if (!data || error) return <Loading error={error} retry={reload} />;
  const groups = data.groups.filter((g) => g.exceptions.length && (!only || g.severity === only));
  return (
    <>
      <div className="title"><h1>Daily exception summary</h1><span className="muted">{day(data.date)}</span></div>
      <p className="figures">
        <b>{data.active}</b> active <b>{data.cases_requiring_attention}</b> cases need attention <b>{data.new_today}</b> raised today{" "}
        <b>{data.acknowledged}</b> acknowledged <b>{data.resolved_today}</b> resolved today <b>{data.cleared_today}</b> cleared today
      </p>
      <div className="bar filters">
        <button aria-pressed={!only} onClick={() => setOnly("")}>All</button>
        {data.groups.map((g) => <button key={g.severity} aria-pressed={only === g.severity} onClick={() => setOnly(g.severity)}>{label(g.severity)} ({g.exceptions.length})</button>)}
      </div>
      {!groups.length && <p className="empty">No active exceptions here.</p>}
      {groups.map((g) => (
        <Panel key={g.severity} title={`${label(g.severity)} (${g.exceptions.length})`} aside={<Badge value={g.severity} />}>
          {g.exceptions.map((x) => <ExceptionCard key={x.id} x={x} showCase onChange={reload} />)}
        </Panel>
      ))}
    </>
  );
}
