import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AuditEntry } from "../api";
import { timeAgo } from "../components/ui";

function describe(e: AuditEntry) {
  const d = e.detail as Record<string, string | number>;
  switch (e.action) {
    case "auto_removed": return `auto-removed (harm ${d.harm})`;
    case "post_approved": return `approved as ${d.label}${d.from === "auto_removed" ? ", restoring an auto-removal" : ""}`;
    case "post_removed": return `removed as ${d.label}`;
    case "retrain_started": return `started training ${d.version}`;
    case "model_promoted": return `promoted ${d.version}: ${d.reason}`;
    case "model_rejected": return `rejected ${d.version}: ${d.reason}`;
    case "model_activated": return `switched to ${d.version}`;
    case "model_registered": return `registered ${d.version}`;
    default: return e.action.replace(/_/g, " ");
  }
}

export default function AuditPage() {
  const [rows, setRows] = useState<AuditEntry[]>([]);
  const [done, setDone] = useState(false);

  const more = (before?: number) => api.audit(before).then((r) => { setRows((x) => (before ? [...x, ...r] : r)); setDone(r.length < 50); });
  useEffect(() => { more(); }, []);

  return (
    <>
      <div className="page-head">
        <h1>Audit log</h1>
        <p>Every removal, restore and model change, newest first.</p>
      </div>
      <div className="panel" style={{ padding: 0 }}>
        <table className="data">
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Post</th><th>Note</th></tr></thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.id}>
                <td className="muted" style={{ whiteSpace: "nowrap" }}>{timeAgo(e.created_at)}</td>
                <td><strong>{e.actor}</strong></td>
                <td>{describe(e)}</td>
                <td>{e.post_id && <Link to={`/posts/${e.post_id}`}>{e.post_id}</Link>}</td>
                <td className="muted">{typeof e.detail.note === "string" ? e.detail.note : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!done && rows.length > 0 && (
        <div className="row" style={{ justifyContent: "center", marginTop: 12 }}>
          <button className="btn" onClick={() => more(rows[rows.length - 1].id)}>Load older entries</button>
        </div>
      )}
    </>
  );
}
