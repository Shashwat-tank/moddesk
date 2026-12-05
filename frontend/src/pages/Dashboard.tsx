import { Fragment, useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, type Overview, type QueueStats } from "../api";
import { ConfusionMatrix } from "../components/ConfusionMatrix";
import { pct } from "../components/ui";

const WINDOWS = [{ h: 24, text: "24 hours" }, { h: 24 * 7, text: "7 days" }];
const SERIES = [
  { key: "published", name: "Published", colour: "#2e7d6a" },
  { key: "in_review", name: "Sent to review", colour: "#b8710f" },
  { key: "removed", name: "Removed by moderator", colour: "#7b3a8c" },
  { key: "auto_removed", name: "Auto-removed", colour: "#b3264f" },
] as const;

function wait(seconds: number | null) {
  if (seconds == null) return "n/a";
  if (seconds < 90) return `${seconds}s`;
  if (seconds < 5400) return `${Math.round(seconds / 60)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}

export default function DashboardPage() {
  const [hours, setHours] = useState(24);
  const [data, setData] = useState<Overview | null>(null);
  const [queue, setQueue] = useState<QueueStats | null>(null);

  useEffect(() => {
    const load = () => { api.overview(hours).then(setData); api.queueStats().then(setQueue); };
    load();
    const id = window.setInterval(load, 15_000);
    return () => window.clearInterval(id);
  }, [hours]);

  if (!data || !queue) return <p className="muted">Loading</p>;
  const volume = hours > 48
    ? Object.values(data.volume.reduce<Record<string, Overview["volume"][number]>>((acc, v) => {
        const day = v.hour.slice(0, 10);
        const a = acc[day] ?? (acc[day] = { hour: day, published: 0, in_review: 0, removed: 0, auto_removed: 0 });
        a.published += v.published; a.in_review += v.in_review; a.removed += v.removed; a.auto_removed += v.auto_removed;
        return acc;
      }, {}))
    : data.volume;
  const windowTotal = data.volume.reduce((s, v) => s + v.published + v.in_review + v.removed + v.auto_removed, 0);
  const autoShare = windowTotal ? data.auto_removed_in_window / windowTotal : null;

  return (
    <>
      <div className="page-head">
        <h1>Dashboard</h1>
        <div className="seg" role="group" aria-label="Time window">
          {WINDOWS.map((w) => <button key={w.h} aria-pressed={hours === w.h} onClick={() => setHours(w.h)}>{w.text}</button>)}
        </div>
      </div>
      <div className="stats">
        <div className="stat"><strong>{windowTotal.toLocaleString()}</strong><span>posts screened</span></div>
        <div className="stat"><strong>{pct(autoShare)}</strong><span>removed automatically</span></div>
        <div className="stat"><strong>{queue.pending}</strong><span>waiting for review, oldest {wait(queue.oldest_waiting_seconds)}</span></div>
        <div className="stat"><strong>{pct(data.moderator_agreement)}</strong><span>of reviewed posts where moderators agreed with the model</span></div>
      </div>
      <section className="panel">
        <div className="row" style={{ marginBottom: 12 }}>
          <h2>What happened to each post</h2>
          <span className="spacer" />
          <span className="small muted">Median review wait {wait(data.median_review_seconds)}</span>
        </div>
        <div style={{ height: 280 }}>
          <ResponsiveContainer>
            <AreaChart data={volume} margin={{ left: -16, right: 8 }}>
              <CartesianGrid stroke="#e4e8ee" vertical={false} />
              <XAxis dataKey="hour" tickFormatter={(h: string) => (hours > 48 ? h.slice(5) : h.slice(11, 16))} tick={{ fontSize: 12, fill: "#7b8597" }} minTickGap={24} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#7b8597" }} />
              <Tooltip labelFormatter={(h: string) => (hours > 48 ? h : `${h.slice(0, 10)} ${h.slice(11, 16)} UTC`)} />
              <Legend wrapperStyle={{ fontSize: 13 }} />
              {SERIES.map((s) => (
                <Area key={s.key} type="monotone" dataKey={s.key} name={s.name} stackId="1" stroke={s.colour} fill={s.colour} fillOpacity={0.55} />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>
      <div className="grid-2" style={{ marginTop: 16, gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}>
        <section className="panel">
          <h2 style={{ marginBottom: 4 }}>Model versus moderators</h2>
          <p className="small muted" style={{ marginBottom: 14 }}>{data.decisions} rulings in this window. Off-diagonal cells are where people overruled the model.</p>
          <ConfusionMatrix labels={data.model_vs_moderator.labels} matrix={data.model_vs_moderator.matrix} rowTitle="Model" colTitle="Moderator" />
        </section>
        <section className="panel">
          <h2 style={{ marginBottom: 14 }}>Team</h2>
          <dl className="facts">
            {Object.entries(data.decisions_by_moderator).map(([name, n]) => (<Fragment key={name}><dt>{name}</dt><dd>{n} rulings</dd></Fragment>))}
            <dt>Restored on appeal</dt><dd>{data.appeals_restored} of {data.auto_removed_in_window} auto-removals</dd>
            <dt>Active model</dt><dd>{data.active_model.version}, macro-F1 {data.active_model.macro_f1?.toFixed(3)}</dd>
          </dl>
        </section>
      </div>
    </>
  );
}
