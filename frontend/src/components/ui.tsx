import type { Label, Status, Term, Thresholds } from "../api";

const LABEL_TEXT: Record<Label, string> = { clean: "Clean", offensive: "Offensive", hate: "Hate speech" };
const STATUS: Record<Status, { text: string; cls: string }> = {
  published: { text: "Published", cls: "pill-clean" },
  in_review: { text: "In review", cls: "pill-offensive" },
  removed: { text: "Removed", cls: "pill-hate" },
  auto_removed: { text: "Auto-removed", cls: "pill-hate" },
};

export function LabelPill({ label }: { label: Label }) {
  return <span className={`pill pill-${label}`}>{LABEL_TEXT[label]}</span>;
}

export function StatusPill({ status }: { status: Status }) {
  const s = STATUS[status];
  return <span className={`pill ${s.cls}`}>{s.text}</span>;
}

export const labelText = (l: Label) => LABEL_TEXT[l];

function severityColour(score: number, t: Thresholds) {
  return score >= t.auto_remove ? "var(--hate)" : score >= t.review ? "var(--offensive)" : "var(--clean)";
}

/** Harm score against the policy thresholds: where a post sits and why it went where it went. */
export function SeverityMeter({ score, thresholds, compact = false }: { score: number; thresholds: Thresholds; compact?: boolean }) {
  const pct = (v: number) => `${(v * 100).toFixed(2)}%`;
  const colour = severityColour(score, thresholds);
  if (compact) {
    return (
      <div className="meter compact" title={`Harm ${score.toFixed(2)}`} aria-label={`Harm score ${score.toFixed(2)}`}>
        <div className="meter-track" style={{ background: "#e9edf2" }} />
        <div className="meter-fill" style={{ width: pct(score), background: colour }} />
      </div>
    );
  }
  return (
    <div className="meter" role="img" aria-label={`Harm score ${score.toFixed(2)}. Review from ${thresholds.review.toFixed(2)}, auto-remove from ${thresholds.auto_remove.toFixed(2)}.`}>
      <div className="meter-track">
        <div className="meter-zone publish" style={{ width: pct(thresholds.review) }} />
        <div className="meter-zone review" style={{ width: pct(thresholds.auto_remove - thresholds.review) }} />
        <div className="meter-zone auto" style={{ flex: 1 }} />
      </div>
      <div className="meter-tick" style={{ left: pct(thresholds.review) }} />
      <div className="meter-tick" style={{ left: pct(thresholds.auto_remove) }} />
      <div className="meter-needle" style={{ left: pct(score) }} />
      <div className="meter-value" style={{ left: `clamp(24px, ${pct(score)}, calc(100% - 24px))`, color: colour }}>
        Harm {score.toFixed(2)}
      </div>
      <div className="meter-legend" aria-hidden>
        <span><i style={{ background: "var(--clean)" }} />Publish below {thresholds.review.toFixed(2)}</span>
        <span><i style={{ background: "var(--offensive)" }} />Review from {thresholds.review.toFixed(2)}</span>
        <span><i style={{ background: "var(--hate)" }} />Auto-remove from {thresholds.auto_remove.toFixed(2)}</span>
      </div>
    </div>
  );
}

/** Post text with the words that drove the score underlined, thicker for stronger words. */
export function HighlightedText({ text, terms }: { text: string; terms: Term[] }) {
  const words = terms.filter((t) => !t.term.includes(" "));
  if (!words.length) return <p className="post-text">{text}</p>;
  const max = Math.max(...words.map((w) => w.weight));
  const weightOf = new Map(words.map((w) => [w.term.toLowerCase(), w.weight]));
  const escaped = words.map((w) => w.term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`\\b(${escaped.join("|")})\\b`, "gi");
  const parts = text.split(re);
  return (
    <p className="post-text">
      {parts.map((part, i) => {
        const w = weightOf.get(part.toLowerCase());
        if (w === undefined) return <span key={i}>{part}</span>;
        const thickness = 1.5 + 3 * (w / max);
        return <mark key={i} style={{ ["--w" as string]: `${thickness}px` }} title={`Contribution ${w.toFixed(2)}`}>{part}</mark>;
      })}
    </p>
  );
}

export function TermList({ terms }: { terms: Term[] }) {
  if (!terms.length) return <p className="small muted">No single word stands out; the score comes from the overall wording.</p>;
  const max = Math.max(...terms.map((t) => t.weight));
  return (
    <div className="terms">
      {terms.map((t) => (
        <span className="term" key={t.term}>
          {t.term}
          <span className="term-bar" style={{ width: `${8 + 32 * (t.weight / max)}px` }} />
        </span>
      ))}
    </div>
  );
}

export function timeAgo(iso: string) {
  const s = Math.max(0, (Date.now() - new Date(iso + "Z").getTime()) / 1000);
  if (s < 60) return `${Math.floor(s)}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export const pct = (v: number | null | undefined, digits = 1) => (v == null ? "n/a" : `${(v * 100).toFixed(digits)}%`);
