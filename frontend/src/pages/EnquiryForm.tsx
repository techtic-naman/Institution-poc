import { FormEvent, useState } from "react";

import { api } from "../api";
import { label, OPTIONS } from "../labels";
import { Labelled, Notice, Panel, Select, useAction, useLoad } from "../ui";

const BLANK = {
  source_channel: "email", narrative: "", referral_partner_name: "", contact_name: "", contact_email: "", contact_phone: "",
  contact_role: "", exchange_type: "", property_location: "", estimated_value: "", expected_closing_date: "", transaction_stage: "",
};

const EXAMPLE_TEXT = "Example: We are selling a warehouse in Mesa, AZ for $2.5M. The contract is signed and we close on March 12. We want to buy another property afterwards.";
const EXAMPLES: Partial<Record<keyof typeof BLANK, string>> = {
  contact_name: "Example: Dana Whitfield", contact_email: "Example: dana@example.com", contact_phone: "Example: 555-0100",
  property_location: "Example: Mesa, AZ",
};

export default function EnquiryForm() {
  const [form, setForm] = useState(BLANK);
  const { data: ref } = useLoad(api.reference, []);
  const { busy, error, run } = useAction();
  const set = (key: keyof typeof BLANK) => (value: string) => setForm({ ...form, [key]: value });
  const input = (key: keyof typeof BLANK, type = "text") => <input type={type} placeholder={EXAMPLES[key]} value={form[key]} onChange={(e) => set(key)(e.target.value)} />;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run("save", async () => {
      const filled: Record<string, unknown> = Object.fromEntries(Object.entries(form).filter(([, v]) => v.trim()));
      if (form.estimated_value) filled.estimated_value = Number(form.estimated_value);
      window.location.hash = `#/enquiries/${(await api.createEnquiry(filled)).id}`;
    });
  };
  return (
    <form onSubmit={submit}>
      <div className="title"><h1>New enquiry</h1></div>
      <Notice kind="warn">Use fictional details only.</Notice>
      <Panel title="Enquiry">
        <Labelled text="Enquiry text (required)" hint="Paste or type the message as it was received.">
          <textarea required placeholder={EXAMPLE_TEXT} minLength={5} maxLength={5000} rows={6} value={form.narrative} onChange={(e) => set("narrative")(e.target.value)} />
        </Labelled>
        <div className="grid">
          <Labelled text="Source"><Select value={form.source_channel} options={OPTIONS.source} onChange={set("source_channel")} /></Labelled>
          <Labelled text="Referral partner">
            <input list="partners" placeholder="Choose or type a partner" value={form.referral_partner_name} onChange={(e) => set("referral_partner_name")(e.target.value)} />
            <datalist id="partners">{ref?.referral_partners.map((p) => <option key={p.name} value={p.name}>{label(p.type)}</option>)}</datalist>
          </Labelled>
        </div>
      </Panel>
      <Panel title="Contact" aside={<span className="muted">Not sent to the AI, except the role</span>}>
        <div className="grid">
          <Labelled text="Name">{input("contact_name")}</Labelled>
          <Labelled text="Email">{input("contact_email", "email")}</Labelled>
          <Labelled text="Phone">{input("contact_phone")}</Labelled>
          <Labelled text="Role"><Select blank="Not known" value={form.contact_role} options={OPTIONS.role} onChange={set("contact_role")} /></Labelled>
        </div>
      </Panel>
      <Panel title="Known facts" aside={<span className="muted">Optional</span>}>
        <div className="grid">
          <Labelled text="Exchange type"><Select blank="Not known" value={form.exchange_type} options={OPTIONS.exchangeType.slice(0, 3)} onChange={set("exchange_type")} /></Labelled>
          <Labelled text="Property location" hint="City and state only">{input("property_location")}</Labelled>
          <Labelled text="Estimated value (USD)"><input type="number" placeholder="Example: 2500000" min={0} step={1} max={2000000000} value={form.estimated_value} onChange={(e) => set("estimated_value")(e.target.value)} /></Labelled>
          <Labelled text="Expected closing date">{input("expected_closing_date", "date")}</Labelled>
          <Labelled text="Transaction stage"><Select blank="Not known" value={form.transaction_stage} options={OPTIONS.stage.slice(0, 4)} onChange={set("transaction_stage")} /></Labelled>
        </div>
      </Panel>
      {error && <Notice kind="error">{error}</Notice>}
      <div className="bar"><button className="primary" disabled={!!busy}>{busy ? "Saving…" : "Save enquiry"}</button><a className="button" href="#/enquiries">Cancel</a></div>
    </form>
  );
}
