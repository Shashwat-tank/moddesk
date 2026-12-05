import type { Label } from "../api";
import { labelText } from "./ui";

/** Rows are one source of truth (e.g. model), columns the other (e.g. moderator).
 *  Cell shade scales with the share of its row, so mistakes stand out. */
export function ConfusionMatrix({ labels, matrix, rowTitle, colTitle }: { labels: Label[]; matrix: number[][]; rowTitle: string; colTitle: string }) {
  return (
    <table className="cm" aria-label={`${rowTitle} versus ${colTitle}`}>
      <thead>
        <tr><th className="side small muted">{rowTitle} \ {colTitle}</th>{labels.map((l) => <th key={l}>{labelText(l)}</th>)}</tr>
      </thead>
      <tbody>
        {matrix.map((row, i) => {
          const total = row.reduce((a, b) => a + b, 0) || 1;
          return (
            <tr key={labels[i]}>
              <th className="side">{labelText(labels[i])}</th>
              {row.map((v, j) => {
                const share = v / total;
                const colour = i === j ? `rgba(46,125,106,${0.1 + share * 0.6})` : `rgba(179,38,79,${share * 0.7})`;
                return <td key={j} className={i === j ? "diag" : ""} style={{ background: v ? colour : "#f2f4f7", color: share > 0.55 ? "#fff" : undefined }}>{v.toLocaleString()}</td>;
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
