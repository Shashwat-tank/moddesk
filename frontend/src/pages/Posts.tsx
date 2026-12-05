import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type Post } from "../api";
import { LabelPill, SeverityMeter, StatusPill, timeAgo } from "../components/ui";
import { useSession } from "../session";

const FILTERS = [
  { value: "", text: "All" },
  { value: "in_review", text: "In review" },
  { value: "auto_removed", text: "Auto-removed" },
  { value: "removed", text: "Removed" },
  { value: "published", text: "Published" },
];
const PAGE = 25;

export default function PostsPage() {
  const { thresholds } = useSession();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const q = params.get("q") ?? "";
  const page = Number(params.get("page") ?? 0);
  const [data, setData] = useState<{ total: number; items: Post[] } | null>(null);
  const [search, setSearch] = useState(q);
  const nav = useNavigate();

  useEffect(() => {
    api.posts({ status, q, limit: PAGE, offset: page * PAGE }).then(setData);
  }, [status, q, page]);

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next);
  };

  return (
    <>
      <div className="page-head">
        <h1>All posts</h1>
        <p>{data ? `${data.total.toLocaleString()} posts` : ""}</p>
      </div>
      <div className="row" style={{ marginBottom: 14 }}>
        <div className="seg" role="group" aria-label="Filter by status">
          {FILTERS.map((f) => (
            <button key={f.value} aria-pressed={status === f.value} onClick={() => set({ status: f.value })}>{f.text}</button>
          ))}
        </div>
        <span className="spacer" />
        <form onSubmit={(e) => { e.preventDefault(); set({ q: search }); }} style={{ width: 280 }}>
          <input type="search" placeholder="Search text or author" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search posts" />
        </form>
      </div>
      <div className="panel" style={{ padding: 0 }}>
        <table className="data">
          <thead>
            <tr><th>Post</th><th>Author</th><th>Model</th><th>Harm</th><th>Status</th><th className="num">When</th></tr>
          </thead>
          <tbody>
            {data?.items.map((p) => (
              <tr key={p.id} className="link" onClick={() => nav(`/posts/${p.id}`)}>
                <td><div className="clip"><a href={`/posts/${p.id}`} onClick={(e) => e.preventDefault()} style={{ textDecoration: "none" }}>{p.text}</a></div></td>
                <td>@{p.author}</td>
                <td><LabelPill label={p.predicted_label} /></td>
                <td><SeverityMeter compact score={p.harm_score} thresholds={thresholds} /></td>
                <td><StatusPill status={p.status} /></td>
                <td className="num muted">{timeAgo(p.created_at)}</td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr><td colSpan={6} className="muted" style={{ padding: 30, textAlign: "center" }}>No posts match. Try another filter or search.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {data && data.total > PAGE && (
        <div className="row" style={{ marginTop: 12, justifyContent: "flex-end" }}>
          <span className="small muted">Page {page + 1} of {Math.ceil(data.total / PAGE)}</span>
          <button className="btn" disabled={page === 0} onClick={() => set({ page: String(page - 1) })}>Previous</button>
          <button className="btn" disabled={(page + 1) * PAGE >= data.total} onClick={() => set({ page: String(page + 1) })}>Next</button>
        </div>
      )}
    </>
  );
}
