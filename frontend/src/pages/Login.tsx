import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useSession } from "../session";

export default function LoginPage() {
  const { signIn } = useSession();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then((h) => setDemo(Boolean(h.demo))).catch(() => {});
  }, []);

  const fill = (u: string, p: string) => { setUsername(u); setPassword(p); };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try { signIn(await api.login(username, password)); }
    catch (err) { setError(err instanceof Error ? err.message : "Sign-in failed"); }
    finally { setBusy(false); }
  }

  return (
    <div className="login">
      <form onSubmit={submit}>
        <div className="brand"><span className="brand-mark" aria-hidden />ModDesk</div>
        <p className="small muted">Sign in to review flagged posts.</p>
        <label className="field">Username<input type="text" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required /></label>
        <label className="field">Password<input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn btn-primary" disabled={busy} style={{ justifyContent: "center", padding: "10px" }}>{busy ? "Signing in" : "Sign in"}</button>
        {demo && (
          <div className="demo-box">
            <p className="small"><strong>Live demo.</strong> Sample data resets when the server restarts, and new posts arrive every minute or so. The posts are real tweets from a research dataset, so they include offensive language.</p>
            <div className="row">
              <button type="button" className="btn" onClick={() => fill("admin", "admin-demo-pass")}>Use admin login</button>
              <button type="button" className="btn" onClick={() => fill("maya", "moderator-demo-pass")}>Use moderator login</button>
            </div>
          </div>
        )}
      </form>
    </div>
  );
}
