import { FormEvent, useEffect, useState } from "react";

import { api, session, User, whenSignedOut } from "./api";
import { DISCLAIMER } from "./labels";
import Admin from "./pages/Admin";
import CaseDetail from "./pages/CaseDetail";
import CaseForm from "./pages/CaseForm";
import Cases from "./pages/Cases";
import Dashboard from "./pages/Dashboard";
import EnquiryDetail from "./pages/EnquiryDetail";
import EnquiryForm from "./pages/EnquiryForm";
import Enquiries from "./pages/Enquiries";
import Exceptions from "./pages/Exceptions";
import { Labelled, Notice, useAction } from "./ui";

const NAV = [["", "Dashboard"], ["enquiries", "Enquiries"], ["cases", "Exchange cases"], ["exceptions", "Exceptions"], ["admin", "Demo admin"]];

function useRoute(): string[] {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("?")[0].split("/");
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const change = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}

function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [email, setEmail] = useState("operations@example.com");
  const [password, setPassword] = useState("");
  const [shown, setShown] = useState("");
  const { busy, error, run } = useAction();
  useEffect(() => { api.demoLogin().then(({ password: p }) => { if (p) { setShown(p); setPassword((typed) => typed || p); } }).catch(() => {}); }, []);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run("login", async () => { const r = await api.login(email, password); session.set(r.token); onLogin(r.user); });
  };
  return (
    <main className="login">
      <form onSubmit={submit} className="panel">
        <h1>Institutional 1031</h1>
        <p className="muted">Enquiry triage and exchange deadline monitor</p>
        <Notice kind="warn">PoC – sample data only. Do not enter real client information.</Notice>
        <Labelled text="Demo account">
          <select value={email} onChange={(e) => setEmail(e.target.value)}>
            <option value="intake@example.com">Intake staff</option>
            <option value="operations@example.com">Exchange operations</option>
            <option value="manager@example.com">Manager / reviewer</option>
            <option value="admin@example.com">Demo administrator</option>
          </select>
        </Labelled>
        <Labelled text="Password" hint={shown && `Demo password: ${shown}`}>
          <input type="password" placeholder="Enter the demo password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Labelled>
        {error && <Notice kind="error">{error}</Notice>}
        <button className="primary" disabled={!!busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
    </main>
  );
}

function Page({ route, user }: { route: string[]; user: User }) {
  const [section, id] = route;
  if (section === "enquiries") return id === "new" ? <EnquiryForm /> : id ? <EnquiryDetail key={id} id={Number(id)} /> : <Enquiries />;
  if (section === "cases") return id === "new" ? <CaseForm /> : id ? <CaseDetail key={id} id={Number(id)} /> : <Cases />;
  if (section === "exceptions") return <Exceptions />;
  if (section === "admin") return <Admin user={user} />;
  return <Dashboard />;
}

export default function App() {
  const route = useRoute();
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(!!session.get());

  useEffect(() => {
    whenSignedOut(() => setUser(null));
    if (session.get()) api.me().then(setUser).catch(() => {}).finally(() => setChecking(false));
  }, []);

  if (checking) return <p className="loading">Loading…</p>;
  if (!user) return <Login onLogin={setUser} />;
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">Institutional 1031</a>
        <nav aria-label="Main">
          {NAV.map(([path, name]) => <a key={path} href={`#/${path}`} aria-current={route[0] === path ? "page" : undefined}>{name}</a>)}
        </nav>
        <span className="sample">PoC – sample data only</span>
        <span className="who">{user.name}</span>
        <button className="quiet" onClick={() => { session.clear(); setUser(null); }}>Log out</button>
      </header>
      <main className="page"><Page route={route} user={user} /></main>
      <footer className="disclaimer">{DISCLAIMER}</footer>
    </>
  );
}
