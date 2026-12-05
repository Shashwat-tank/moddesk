import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type AuditEntry, type Label, type PostDetail } from "../api";
import { HighlightedText, LabelPill, SeverityMeter, StatusPill, TermList, labelText, pct, timeAgo } from "../components/ui";
import { useSession } from "../session";

export default function PostPage() {
  const { id } = useParams();
  const { thresholds, refresh } = useSession();
  const [post, setPost] = useState<PostDetail | null>(null);
  const [history, setHistory] = useState<AuditEntry[]>([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  const load = () => {
    api.post(Number(id)).then(setPost).catch((e) => setError(e.message));
    fetchHistory();
  };
  const fetchHistory = () => api.auditForPost(Number(id)).then(setHistory).catch(() => {});
  useEffect(load, [id]);

  async function rule(action: "approve" | "remove", label: Label) {
    setError("");
    try { await api.decidePost(Number(id), action, label, note); setNote(""); refresh(); load(); }
    catch (e) { setError(e instanceof Error ? e.message : "Decision failed"); }
  }

  if (error && !post) return <p className="error">{error}</p>;
  if (!post) return <p className="muted">Loading</p>;
  const removed = post.status === "removed" || post.status === "auto_removed";

  return (
    <>
      <div className="page-head">
        <h1>Post {post.id}</h1>
        <Link className="small" to="/posts">Back to all posts</Link>
      </div>
      <div className="grid-2">
        <div className="stack">
          <section className="panel queue-card">
            <div className="queue-meta">
              <strong style={{ color: "var(--ink)" }}>@{post.author}</strong>
              <span>posted {timeAgo(post.created_at)}</span>
              <span className="spacer" />
              <StatusPill status={post.status} />
            </div>
            <HighlightedText text={post.text} terms={post.explanation} />
            <div style={{ marginTop: 26 }}><SeverityMeter score={post.harm_score} thresholds={thresholds} /></div>
          </section>
          <section className="panel">
            <h3 style={{ marginBottom: 6 }}>{removed ? "Restore this post" : "Change the outcome"}</h3>
            <p className="small muted" style={{ marginBottom: 12 }}>
              {post.status === "auto_removed"
                ? "The model removed this post automatically. If the author appealed and the removal was wrong, restore it. Your label becomes training data."
                : "Rule on this post directly. The decision is logged and used as training data."}
            </p>
            <input type="text" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note, e.g. appeal: quoting the slur to criticise it" aria-label="Note" />
            <div className="row" style={{ marginTop: 10 }}>
              <button className="btn btn-approve" onClick={() => rule("approve", "clean")}>Approve as clean</button>
              <button className="btn" onClick={() => rule("approve", "offensive")}>Allow, offensive</button>
              <button className="btn" onClick={() => rule("remove", "offensive")}>Remove, offensive</button>
              <button className="btn btn-remove" onClick={() => rule("remove", "hate")}>Remove, hate</button>
            </div>
            {error && <p className="error" style={{ marginTop: 8 }}>{error}</p>}
          </section>
          <section className="panel">
            <h3 style={{ marginBottom: 10 }}>History</h3>
            {history.length === 0 ? <p className="small muted">No actions yet.</p> : (
              <table className="data">
                <tbody>
                  {history.map((h) => (
                    <tr key={h.id}>
                      <td style={{ width: 110 }} className="muted">{timeAgo(h.created_at)}</td>
                      <td><strong>{h.actor}</strong> {h.action.replace(/_/g, " ").replace("post ", "")}
                        {typeof h.detail.label === "string" && <> as {labelText(h.detail.label as Label).toLowerCase()}</>}
                        {typeof h.detail.note === "string" && h.detail.note && <span className="muted">: "{h.detail.note}"</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
        <aside className="stack">
          <div className="panel">
            <h3 style={{ marginBottom: 10 }}>Why it scored this way</h3>
            <TermList terms={post.explanation} />
          </div>
          <div className="panel">
            <h3 style={{ marginBottom: 10 }}>Model output</h3>
            <dl className="facts">
              <dt>Prediction</dt><dd><LabelPill label={post.predicted_label} /></dd>
              <dt>Clean</dt><dd>{pct(post.probabilities.clean)}</dd>
              <dt>Offensive</dt><dd>{pct(post.probabilities.offensive)}</dd>
              <dt>Hate speech</dt><dd>{pct(post.probabilities.hate)}</dd>
              <dt>Scored by</dt><dd>{post.model_version}</dd>
            </dl>
          </div>
        </aside>
      </div>
    </>
  );
}
