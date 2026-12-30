# Blockers

Things that cannot be done without the client or a third party (licensed data, real samples,
domain-rule validation, legal/security sign-off).

| Blocker | Why it matters | Owner | Status |
|---------|----------------|-------|--------|
| SOW sign-off and named reviewers (operations, sponsor, tax / legal) | The SOW lists these as required before engineering starts | Institutional 1031 + Techtic | Open |
| Written approval of deadline rules and supported scenarios | SOW 5.3 requires it before demo use; until then dates are unapproved assumptions | Institutional 1031 tax / legal reviewer | Open; blocks client demo. `date_rules_approval.docx` is ready to send |
| Agreement to use the Techtic stack instead of the SOW stack | SOW section 7 names Next.js, Supabase and Vercel | Techtic lead + Institutional 1031 | Techtic chose the starter stack 30 Dec 2026; client agreement open |
| Approval of warning windows, stale threshold, severity labels, required fields and consistency checks | Defaults are illustrative, not client policy | Institutional 1031 operations reviewer | Open; defaults used meanwhile |
| Approved category definitions and intake field list | Classification should match the client's own language | Institutional 1031 operations reviewer | Open; SOW labels used meanwhile |
| Sample enquiries (3-5), cases (5-10) and follow-up wording (1-3) | Synthetic data may not reflect real wording; scores stay SYNTHETIC | Institutional 1031 | Open; synthetic data used meanwhile |
| OpenAI API key in `.env` | AI features and their scores cannot run without it | Techtic lead | Closed 30 Dec 2026; tested with a live call |
| Local Postgres user and password in `.env` | Needed for `make db-create` | Developer | Closed 30 Dec 2026; database created |
| LLM provider retention and data-use review | Required before any redacted client data is sent | Techtic + Institutional 1031 | Open; not needed for synthetic data |
| Security hardening and review | **No real or redacted client data until this is closed** | Techtic | Open; deferred |
| Non-production host with HTTPS | Needed for the protected demo on day 10 | Techtic | Open |
| Known issues in the frontend development server (`vite` / `esbuild`) | They affected the local development server, not the built site | Techtic | Closed 30 Dec 2026; upgraded to `vite` 8, `npm audit` reports 0 issues. Needs Node 20.19+ or 22.12+ |
