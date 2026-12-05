import { useEffect, useState } from "react";
import { api, type ModelVersion } from "../api";
import { ConfusionMatrix } from "../components/ConfusionMatrix";
import { labelText, pct, timeAgo } from "../components/ui";
import { useSession } from "../session";

const STATUS_CLS: Record<string, string> = {
  active: "pill-clean", training: "pill-offensive", rejected: "pill-hate", failed: "pill-hate", retired: "pill-neutral",
};

export default function ModelsPage() {
  const { me, refresh } = useSession();
  const [models, setModels] = useState<ModelVersion[]>([]);
  const [status, setStatus] = useState<{ training: boolean; moderator_labels: number } | null>(null);
  const [error, setError] = useState("");

  const load = () => {
    api.models().then(setModels);
    api.modelStatus().then(setStatus);
  };
  useEffect(load, []);
  useEffect(() => {
    if (!status?.training) return;
    const id = window.setInterval(() => { load(); refresh(); }, 3000);
    return () => window.clearInterval(id);
  }, [status?.training]);

  async function retrain() {
    setError("");
    try { await api.retrain(); load(); } catch (e) { setError(e instanceof Error ? e.message : "Could not start training"); }
  }
  async function activate(v: string) {
    setError("");
    try { await api.activate(v); load(); refresh(); } catch (e) { setError(e instanceof Error ? e.message : "Could not switch model"); }
  }

  const active = models.find((m) => m.status === "active");
  const m = active?.metrics;
  const isAdmin = me?.role === "admin";

  return (
    <>
      <div className="page-head">
        <h1>Models</h1>
        <div className="row">
          {status && <span className="small muted">{status.moderator_labels} moderator rulings available as training data</span>}
          {isAdmin && (
            <button className="btn btn-primary" onClick={retrain} disabled={status?.training}>
              {status?.training ? "Training a new model" : "Retrain with moderator rulings"}
            </button>
          )}
        </div>
      </div>
      {error && <p className="error" style={{ marginBottom: 12 }}>{error}</p>}
      {active && m && (
        <div className="grid-2" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}>
          <section className="panel">
            <h2 style={{ marginBottom: 4 }}>Active model {active.version}</h2>
            <p className="small muted" style={{ marginBottom: 16 }}>
              TF-IDF word and character features with logistic regression, trained on {m.train_size?.toLocaleString()} labelled posts
              {m.extra_labels ? ` including ${m.extra_labels} moderator rulings` : ""}. Scores below are on a held-out test set the model never saw.
            </p>
            <div className="stats" style={{ gridTemplateColumns: "repeat(2, 1fr)" }}>
              <div className="stat"><strong>{pct(m.policy?.auto_remove_precision)}</strong><span>of auto-removals are correct</span></div>
              <div className="stat"><strong>{pct(m.policy?.harmful_recall)}</strong><span>of harmful posts caught</span></div>
              <div className="stat"><strong>{m.macro_f1?.toFixed(3)}</strong><span>macro-F1 across 3 classes</span></div>
              <div className="stat"><strong>{m.harmful_roc_auc?.toFixed(3)}</strong><span>ROC AUC, harmful vs clean</span></div>
            </div>
            <table className="data">
              <thead><tr><th>Class</th><th className="num">Precision</th><th className="num">Recall</th><th className="num">F1</th><th className="num">Test posts</th></tr></thead>
              <tbody>
                {m.per_class && Object.entries(m.per_class).map(([label, c]) => (
                  <tr key={label}><td>{labelText(label as "clean")}</td><td className="num">{pct(c.precision)}</td><td className="num">{pct(c.recall)}</td><td className="num">{c.f1.toFixed(3)}</td><td className="num">{c.support.toLocaleString()}</td></tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="panel">
            <h2 style={{ marginBottom: 4 }}>How the policy uses it</h2>
            <p className="small muted" style={{ marginBottom: 14 }}>
              Thresholds are tuned on validation data, assuming {pct(m.policy?.assumed_harmful_rate, 0)} of real traffic is harmful.
              Posts scoring {active.thresholds.auto_remove.toFixed(2)} or more are removed automatically; {active.thresholds.review.toFixed(2)} or more go to a moderator.
            </p>
            <dl className="facts" style={{ marginBottom: 18 }}>
              <dt>Published straight away</dt><dd>{pct(m.policy?.published_share)} of traffic</dd>
              <dt>Sent to review</dt><dd>{pct(m.policy?.review_share)}</dd>
              <dt>Auto-removed</dt><dd>{pct(m.policy?.auto_removed_share)}</dd>
              {m.model_selection && <><dt>Regularisation</dt><dd>C = {m.model_selection.chosen}, picked by validation macro-F1</dd></>}
              <dt>Training time</dt><dd>{m.train_seconds}s</dd>
            </dl>
            {m.confusion_matrix && <ConfusionMatrix labels={m.confusion_matrix.labels} matrix={m.confusion_matrix.matrix} rowTitle="True" colTitle="Predicted" />}
          </section>
        </div>
      )}
      <section className="panel" style={{ marginTop: 16, padding: 0 }}>
        <table className="data">
          <thead><tr><th>Version</th><th>Status</th><th className="num">Macro-F1</th><th className="num">Harmful recall</th><th>Notes</th><th className="num">Created</th>{isAdmin && <th />}</tr></thead>
          <tbody>
            {models.map((v) => (
              <tr key={v.version}>
                <td><strong>{v.version}</strong></td>
                <td><span className={`pill ${STATUS_CLS[v.status] ?? "pill-neutral"}`}>{v.status}</span></td>
                <td className="num">{v.metrics.macro_f1?.toFixed(3) ?? "n/a"}</td>
                <td className="num">{pct(v.metrics.policy?.harmful_recall)}</td>
                <td className="small muted" style={{ maxWidth: 380 }}>{v.note}</td>
                <td className="num muted">{timeAgo(v.created_at)}</td>
                {isAdmin && <td>{(v.status === "retired" || v.status === "rejected") && <button className="btn" onClick={() => activate(v.version)}>{v.status === "retired" ? "Roll back to this" : "Activate anyway"}</button>}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
