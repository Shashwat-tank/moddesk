import { useEffect, useState } from "react";
import { api, type Scores } from "../api";
import { HighlightedText, LabelPill, SeverityMeter, TermList, pct } from "../components/ui";
import { useSession } from "../session";

const EXAMPLES = [
  "Congrats on the new job, you earned it!",
  "This take is so dumb, did you even read the article?",
  "Shut up, nobody asked for your stupid opinion.",
  "Th1s is such tr4sh, you idiooot",
];
const ACTION_TEXT = { publish: "Would be published", review: "Would go to a moderator", auto_remove: "Would be removed automatically" };

export default function PlaygroundPage() {
  const { thresholds } = useSession();
  const [text, setText] = useState(EXAMPLES[1]);
  const [scores, setScores] = useState<Scores | null>(null);

  useEffect(() => {
    if (!text.trim()) { setScores(null); return; }
    const id = window.setTimeout(() => api.classify(text).then(setScores).catch(() => {}), 250);
    return () => window.clearTimeout(id);
  }, [text]);

  return (
    <>
      <div className="page-head">
        <h1>Try the model</h1>
        <p>Type anything to see how the live model scores it. Nothing here is saved.</p>
      </div>
      <div className="grid-2">
        <section className="panel queue-card">
          <textarea value={text} onChange={(e) => setText(e.target.value)} aria-label="Text to score" maxLength={5000} />
          <div className="row" style={{ marginTop: 10 }}>
            {EXAMPLES.map((e) => <button key={e} className="btn small" onClick={() => setText(e)}>{e.length > 28 ? `${e.slice(0, 28)}…` : e}</button>)}
          </div>
          {scores && (
            <>
              <div style={{ marginTop: 30 }}><SeverityMeter score={scores.harm} thresholds={thresholds} /></div>
              <div className="row" style={{ marginTop: 20 }}>
                <strong>{ACTION_TEXT[scores.action]}</strong><span className="spacer" /><LabelPill label={scores.label} />
              </div>
              <div style={{ marginTop: 16 }}><HighlightedText text={text} terms={scores.explanation} /></div>
            </>
          )}
        </section>
        <aside className="stack">
          {scores && (
            <>
              <div className="panel">
                <h3 style={{ marginBottom: 10 }}>Words that raised the score</h3>
                <TermList terms={scores.explanation} />
              </div>
              <div className="panel">
                <h3 style={{ marginBottom: 10 }}>Class probabilities</h3>
                <dl className="facts">
                  <dt>Clean</dt><dd>{pct(scores.probabilities.clean)}</dd>
                  <dt>Offensive</dt><dd>{pct(scores.probabilities.offensive)}</dd>
                  <dt>Hate speech</dt><dd>{pct(scores.probabilities.hate)}</dd>
                  <dt>Model</dt><dd>{scores.model_version}</dd>
                </dl>
              </div>
            </>
          )}
        </aside>
      </div>
    </>
  );
}
