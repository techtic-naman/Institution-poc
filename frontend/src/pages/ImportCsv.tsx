import { useState } from "react";

import { api, ImportResult } from "../api";
import { Notice, saveFile, useAction } from "../ui";

export default function ImportCsv({ kind, onDone }: { kind: "enquiries" | "exchange-cases"; onDone: () => void }) {
  const [result, setResult] = useState<ImportResult | null>(null);
  const { busy, error, run } = useAction();
  const upload = (file: File) => {
    setResult(null);
    run("import", async () => { setResult(await api.importCsv(kind, file)); onDone(); });
  };
  const template = () => run("template", async () =>
    saveFile(await api.template(kind === "enquiries" ? "enquiries" : "cases"), `${kind}-template.csv`));
  return (
    <details className="import">
      <summary>Import from CSV</summary>
      <p className="muted">Sample or synthetic data only. The columns must match the template.</p>
      <div className="bar">
        <button onClick={template} disabled={!!busy}>Download template</button>
        <input type="file" accept=".csv,text/csv" aria-label="CSV file" disabled={!!busy}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
        {busy === "import" && <span role="status">Importing…</span>}
      </div>
      {error && <Notice kind="error">{error}</Notice>}
      {result && (
        <Notice kind={result.rejected ? "warn" : "ok"}>
          {result.imported} imported, {result.rejected} rejected.
          {!!result.rejected && <ul>{result.rejected_rows.map((r) => <li key={r.row}>Row {r.row}: {r.errors.join("; ")}</li>)}</ul>}
        </Notice>
      )}
    </details>
  );
}
