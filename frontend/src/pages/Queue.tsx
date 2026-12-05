import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Label, type QueueItem } from "../api";
import { useSession } from "../session";
import { HighlightedText, LabelPill, SeverityMeter, TermList, labelText, pct, timeAgo } from "../components/ui";

type Choice = { key: string; action: "approve" | "remove"; label: Label; text: string; cls: string };
const CHOICES: Choice[] = [
  { key: "a", action: "approve", label: "clean", text: "Approve", cls: "btn-approve" },
  { key: "o", action: "approve", label: "offensive", text: "Allow, offensive", cls: "" },
  { key: "r", action: "remove", label: "offensive", text: "Remove, offensive", cls: "" },
  { key: "h", action: "remove", label: "hate", text: "Remove, hate", cls: "btn-remove" },
];

export default function QueuePage() {
  const { thresholds, refresh } = useSession();
  const [item, setItem] = useState<QueueItem | null | undefined>(undefined);
  const [note, setNote] = useState("");
  const [toast, setToast] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const skipped = useRef<number[]>([]);
  const noteRef = useRef<HTMLInputElement>(null);

  const next = useCallback(async () => {
    setError("");
    try { setItem(await api.claimNext(skipped.current)); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load the queue"); }
  }, []);

  useEffect(() => { next(); }, [next]);

  const flash = (msg: string) => { setToast(msg); window.setTimeout(() => setToast(""), 2200); };

  const decide = useCallback(async (c: Choice) => {
    if (!item || busy) return;
    setBusy(true);
    try {
      await api.decideItem(item.item_id, c.action, c.label, note);
      flash(`${c.action === "approve" ? "Approved" : "Removed"} as ${labelText(c.label).toLowerCase()}`);
      setNote("");
      refresh();
      await next();
    } catch (e) { setError(e instanceof Error ? e.message : "Decision failed"); }
    finally { setBusy(false); }
  }, [item, busy, note, next, refresh]);

  const skip = useCallback(async () => {
    if (!item || busy) return;
    setBusy(true);
    try {
      skipped.current.push(item.item_id);
      await api.release(item.item_id);
      flash("Skipped. It's back in the queue for someone else.");
      await next();
    } finally { setBusy(false); }
  }, [item, busy, next]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) {
        if (e.key === "Escape") (e.target as HTMLElement).blur();
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const c = CHOICES.find((x) => x.key === e.key.toLowerCase());
      if (c) { e.preventDefault(); decide(c); }
      else if (e.key.toLowerCase() === "s") { e.preventDefault(); skip(); }
      else if (e.key.toLowerCase() === "n") { e.preventDefault(); noteRef.current?.focus(); }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [decide, skip]);

  if (item === undefined) return <p className="muted">Loading the queue</p>;

  return (
    <>
      <div className="page-head">
        <h1>Review queue</h1>
        <p>Highest-risk posts come first. Use the keyboard: A, O, R, H to decide, S to skip, N to add a note.</p>
      </div>
      {error && <p className="error" role="alert" style={{ marginBottom: 12 }}>{error}</p>}
      {item === null ? (
        <div className="panel empty">
          <h2>The queue is clear</h2>
          <p className="muted">New posts the model isn't sure about will appear here. {skipped.current.length > 0 && (
            <button className="btn" style={{ marginLeft: 8 }} onClick={() => { skipped.current = []; next(); }}>Show skipped posts</button>
          )}</p>
        </div>
      ) : (
        <div className="grid-2">
          <section className="panel queue-card" aria-label="Post under review">
            <div className="queue-meta">
              <strong style={{ color: "var(--ink)" }}>@{item.post.author}</strong>
              <span>posted {timeAgo(item.post.created_at)}</span>
              <span className="spacer" />
              <span>Model suggests</span><LabelPill label={item.post.predicted_label} />
            </div>
            <HighlightedText text={item.post.text} terms={item.post.explanation} />
            <div style={{ margin: "26px 0 6px" }}>
              <SeverityMeter score={item.post.harm_score} thresholds={thresholds} />
            </div>
            <label className="field" style={{ marginTop: 18 }}>
              Note for the audit log (optional)
              <input ref={noteRef} type="text" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="e.g. slur used as an insult" />
            </label>
            <div className="decide-bar" style={{ marginTop: 14 }}>
              {CHOICES.map((c) => (
                <button key={c.key} className={`btn ${c.cls}`} disabled={busy} onClick={() => decide(c)}>
                  {c.text} <kbd>{c.key.toUpperCase()}</kbd>
                </button>
              ))}
            </div>
            <div className="row" style={{ marginTop: 12 }}>
              <button className="btn" disabled={busy} onClick={skip}>Skip <kbd>S</kbd></button>
              <span className="spacer" />
              <Link className="small" to={`/posts/${item.post.id}`}>Open full record</Link>
            </div>
          </section>
          <aside className="stack">
            <div className="panel">
              <h3 style={{ marginBottom: 10 }}>Why it was flagged</h3>
              <TermList terms={item.post.explanation} />
            </div>
            <div className="panel">
              <h3 style={{ marginBottom: 10 }}>Model scores</h3>
              <dl className="facts">
                <dt>Clean</dt><dd>{pct(item.post.probabilities.clean)}</dd>
                <dt>Offensive</dt><dd>{pct(item.post.probabilities.offensive)}</dd>
                <dt>Hate speech</dt><dd>{pct(item.post.probabilities.hate)}</dd>
                <dt>Queue priority</dt><dd>{item.priority.toFixed(2)}</dd>
                <dt>Waiting</dt><dd>{timeAgo(item.enqueued_at).replace(" ago", "")}</dd>
                <dt>Model</dt><dd>{item.post.model_version}</dd>
              </dl>
            </div>
          </aside>
        </div>
      )}
      {toast && <div className="toast" role="status">{toast}</div>}
    </>
  );
}
