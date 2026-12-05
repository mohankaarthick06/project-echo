import { ArrowRight, ArrowUpRight, Bookmark, BookOpen, Check, ChevronRight, Compass, FileText, GitBranch, Sparkles, ThumbsUp } from "lucide-react";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import { displayDate } from "../../features/knowledge/format";
import type { DiscoveryMatch, EvidenceSource } from "../../features/knowledge/types";

export function MatchBadge({ match }: { match: DiscoveryMatch }) {
  if (typeof match.relevance !== "number" || !Number.isFinite(match.relevance)) return null;
  return <span className="knowledge-chip knowledge-chip-blue" title={match.example
    ? "Illustrative similarity between the two issues"
    : "Ranking score for how relevant the historical record is to the current issue"}>
    {Math.round(match.relevance * 100)}% {match.example ? "similarity" : "relevance"}
  </span>;
}

export function EvidenceList({ sources, example = false, onSelect }: {
  sources: EvidenceSource[]; example?: boolean; onSelect?: (source: EvidenceSource) => void;
}) {
  if (!sources.length) return <p className="knowledge-muted">No source references were provided.</p>;
  return (
    <ul className="knowledge-evidence-list" aria-label={example ? "Illustrative sources" : "Supporting sources"}>
      {sources.map((source, index) => {
        const label = <><FileText size={15} /><span><strong>{source.title}</strong><small>{[source.project, source.page != null ? `Page ${source.page}` : ""].filter(Boolean).join(" · ")}</small></span></>;
        return (
          <li key={`${source.documentId || source.title}:${source.chunkId || source.page}:${index}`}>
            {onSelect ? <button type="button" onClick={() => onSelect(source)}>{label}<ChevronRight size={13} /></button>
              : <div>{label}</div>}
            {!onSelect && source.excerpt && <blockquote>{source.excerpt}</blockquote>}
            {!onSelect && source.chunkId && <small className="knowledge-source-id">Source chunk {source.chunkId}</small>}
          </li>
        );
      })}
    </ul>
  );
}

export default function DiscoveryComparison({ match, saved, useful, onSave, onUseful, onIncident, onSource }: {
  match: DiscoveryMatch; saved: boolean; useful: boolean; onSave: () => void; onUseful: () => void;
  onIncident: () => void; onSource: (source: EvidenceSource) => void;
}) {
  const reduced = useReducedMotion();
  const graphParams = new URLSearchParams(match.example ? { example: "nova", entity: "sample-timeout" }
    : { entity: match.evidence[0]?.documentId || match.title });
  const ask = "/chat?" + new URLSearchParams({
    ...(match.example ? { example: "payment" } : {}),
    q: `What did the records say about "${match.title}" and its documented resolution?`,
  });
  const title = match.outcome ? "A similar issue was solved before."
    : match.solution ? "A prior solution was documented" : "A related historical record surfaced";
  return (
    <motion.article className="echo-card discovery-comparison"
      initial={reduced ? false : { opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduced ? 0 : 0.2 }}>
      <div className="discovery-feature-heading">
        <span className="knowledge-icon-badge is-coral"><Compass size={20} /></span>
        <div><h2>{title}</h2><p>{match.example ? "Illustrative cross-project discovery" : "Evidence from a historical record"}</p></div>
        <MatchBadge match={match} />
      </div>
      <div className="discovery-compare-row">
        <div className="discovery-compare-card">
          <small>Current issue</small>
          <strong>{match.currentIssue || "Issue context unavailable"}</strong>
          <span>{match.currentProject}</span>
        </div>
        <span className="discovery-compare-arrow" aria-hidden="true"><ArrowRight size={17} /></span>
        <div className="discovery-compare-card is-match">
          <small>Historical match</small>
          <strong>{match.title}</strong>
          <span>{match.historicalProject || "Source project unavailable"}{match.resolvedAt ? ` · Resolved ${displayDate(match.resolvedAt)}`
            : match.date ? ` · Record dated ${displayDate(match.date)}` : ""}</span>
        </div>
      </div>
      <div className="discovery-findings">
        <div><h3>Documented root cause</h3><p>{match.rootCause || "Root cause is unavailable in the recommendation. Review the cited record."}</p></div>
        <div><h3>{match.example ? "Previously implemented solution" : "Documented solution"}</h3>
          <p>{match.solution || "No documented solution was supplied with this record."}</p></div>
      </div>
      <div className={`discovery-outcome ${match.outcome ? "has-outcome" : ""}`}>
        {match.outcome ? <Check size={18} /> : <BookOpen size={17} />}
        <div><h3>Documented outcome</h3><p>{match.outcome || "The available recommendation does not report an outcome."}</p>
          <small>{match.example ? "Similarity describes the match between issues. The outcome describes the historical load test."
            : "Relevance scores rank matches. The cited records provide evidence of effectiveness when outcomes are documented."}</small>
        </div>
      </div>
      <section className="discovery-feature-evidence">
        <h3>Supporting evidence</h3>
        <EvidenceList sources={match.evidence} example={match.example} onSelect={onSource} />
      </section>
      <div className="discovery-feature-actions">
        <button type="button" className="echo-btn-primary" onClick={onIncident}>View historical incident <ArrowUpRight size={14} /></button>
        <Link to={`/graph?${graphParams}`} className="echo-btn-secondary"><GitBranch size={15} /> Explore knowledge connections</Link>
        <Link to={ask} className="echo-btn-secondary"><Sparkles size={15} /> Ask AI about this solution</Link>
        <button type="button" className="echo-btn-secondary discovery-save" aria-pressed={saved} onClick={onSave}><Bookmark size={15} />{saved ? "Recommendation saved" : "Save recommendation"}</button>
        <button type="button" className="echo-btn-secondary discovery-save" aria-pressed={useful} onClick={onUseful}><ThumbsUp size={15} />{useful ? "Marked as useful" : "Mark as useful"}</button>
      </div>
    </motion.article>
  );
}
