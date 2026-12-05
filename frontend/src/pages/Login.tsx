import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useSession } from "../session";

export default function LoginPage() {
  const { signIn } = useSession();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
      </form>
    </div>
  );
}
