import { Activity, ArrowUpRight, Bell, FileText, GitBranch, History, Inbox, Sparkles } from "lucide-react";
import type { DiscoveryMatch } from "../../features/knowledge/types";
import { displayDate } from "../../features/knowledge/format";
import { KnowledgeSkeleton, KnowledgeState } from "../ui/KnowledgeStates";
import { MatchBadge } from "./DiscoveryComparison";

export function DiscoveryMetrics({ metrics }: {
  metrics: readonly [number | null, number | null, number | null, number | null];
}) {
  const items = [
    { title: "Historical incidents indexed", note: "Indexed memory records", Icon: History, color: "blue" },
    { title: "Forgotten knowledge rediscovered", note: "Unique matches in loaded alerts", Icon: Sparkles, color: "coral" },
    { title: "Cross-project connections", note: "Project pairs in loaded alerts", Icon: GitBranch, color: "blue" },
    { title: "Relevant historical solutions", note: "Documented solutions in loaded alerts", Icon: FileText, color: "green" },
  ];
  return <div className="discovery-metrics" aria-label="Discovery metrics">
    {items.map(({ title, note, Icon, color }, index) => (
      <article className="echo-card discovery-metric" key={title}>
        <span className={`knowledge-icon-badge is-${color}`}><Icon size={17} /></span>
        <div><h2>{title}</h2><strong>{metrics[index]?.toLocaleString() ?? "—"}</strong><p>{note}</p></div>
      </article>
    ))}
  </div>;
}

export function DiscoveryFeed({ matches, active, onOpen, loading, error, savedOnly, onSavedOnly, onRefresh, hasMore, onMore, moreLoading, example }: {
  matches: DiscoveryMatch[]; active?: string; onOpen: (match: DiscoveryMatch) => void; loading: boolean; error?: string;
  savedOnly: boolean; onSavedOnly: (value: boolean) => void; onRefresh: () => void; hasMore: boolean; onMore: () => void;
  moreLoading: boolean; example: boolean;
}) {
  return (
    <section className="echo-card discovery-feed">
      <div className="discovery-feed-heading">
        <span className="knowledge-icon-badge is-blue"><Bell size={17} /></span>
        <div><h2>Proactive discovery</h2><p>Matches surfaced from new workspace activity.</p></div>
        {!example && <button className="echo-icon-button" type="button" onClick={onRefresh} aria-label="Refresh discovery alerts" disabled={loading}><Activity size={17} /></button>}
      </div>
      <div className="discovery-feed-controls" role="group" aria-label="Alert view">
        <button type="button" aria-pressed={!savedOnly} onClick={() => onSavedOnly(false)}>All alerts</button>
        <button type="button" aria-pressed={savedOnly} onClick={() => onSavedOnly(true)}>Saved</button>
        <span>{matches.length}</span>
      </div>
      {error && <p className="knowledge-error" role="alert">{error}</p>}
      {loading && !matches.length ? <KnowledgeSkeleton label="Loading discovery alerts…" /> : matches.length ? (
        <ul className="discovery-feed-list">
          {matches.map((match) => (
            <li key={match.notificationId || match.id}>
              <button type="button" aria-current={active === (match.notificationId || match.id) ? "true" : undefined} onClick={() => onOpen(match)}>
                <span className="discovery-feed-timestamp">{!match.read && <i aria-label="Unread" />}{displayDate(match.discoveredAt) || "Saved recommendation"}<ArrowUpRight size={14} /></span>
                <strong>{match.title}</strong>
                <span>{match.historicalProject || "Historical source"}{match.historicalProject && match.historicalProject !== match.currentProject ? ` → ${match.currentProject}` : ""}</span>
                <MatchBadge match={match} />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <KnowledgeState title={savedOnly ? "No saved recommendations" : "No discovery alerts match"}>
          <><Inbox size={16} aria-hidden="true" /> {savedOnly ? "Save a recommendation to revisit it here." : "New matches will appear when the workspace records relevant activity."}</>
        </KnowledgeState>
      )}
      {hasMore && !savedOnly && <button type="button" className="echo-btn-secondary discovery-more" disabled={moreLoading} onClick={onMore}>{moreLoading ? "Loading alerts…" : "Load earlier alerts"}</button>}
    </section>
  );
}
