import { ArrowRight, ArrowUpRight, BookOpen, ChevronDown, Compass, FileSearch, GitBranch, Search, SlidersHorizontal } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { extractApiError } from "../api/axios";
import { readDiscoveryAlert, requestDiscoveries, requestDiscoveryFeed, requestKnowledgeCatalog, requestSavedAlert } from "../api/knowledge";
import archiveCard from "../assets/echo-index-card.webp";
import DiscoveryComparison, { EvidenceList, MatchBadge } from "../components/discovery/DiscoveryComparison";
import { DiscoveryFeed, DiscoveryMetrics } from "../components/discovery/DiscoveryFeed";
import EvidenceDialog from "../components/ui/EvidenceDialog";
import { KnowledgeMode, KnowledgeSkeleton, KnowledgeState } from "../components/ui/KnowledgeStates";
import { useScope } from "../context/ScopeContext";
import { buildDiscoveryCatalog, catalogCategories, discoveryCounts } from "../features/knowledge/catalog";
import type { CatalogCategory, CatalogEntry } from "../features/knowledge/catalog";
import { sampleDiscoveries, sampleDocuments, sampleMemories } from "../features/knowledge/demo";
import { displayDate, valuesFrom, withinDays } from "../features/knowledge/format";
import type { DiscoveryMatch, EvidenceSource, IndexedDocument, MemoryRecord, WorkspaceScope } from "../features/knowledge/types";
import "./Knowledge.css";

type Feed = Awaited<ReturnType<typeof requestDiscoveryFeed>>;
type SearchResult = Awaited<ReturnType<typeof requestDiscoveries>>;
type Filters = { project: string; department: string; date: string; category: CatalogCategory | ""; rank: "relevance" | "newest" };
type SavedLocator = { notificationId: string } | { text: string; project: string };
type SavedPreferences = { saved: string[]; useful: string[]; locators: Record<string, SavedLocator> };
type DialogItem = { title: string; description: string; summary?: string; evidence: EvidenceSource[]; match?: DiscoveryMatch };

const initialFilters: Filters = { project: "", department: "", date: "", category: "", rank: "relevance" };
const categories = Object.entries(catalogCategories) as [CatalogCategory, string][];
const checkoutExample: DiscoveryMatch = {
  ...sampleDiscoveries[1],
  id: "sample-checkout-migration",
  title: "Database migration caused checkout timeouts",
  currentIssue: "A schema change is timing out checkout requests",
  outcome: undefined,
  relevance: 0.94,
};
const demoSearchWords = new Set(["and", "about", "what", "how", "did", "why", "that", "the", "for", "was", "during", "our", "has", "can", "with", "this", "which"]);

function fromStorage(key: string): SavedPreferences {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "null");
    return { saved: Array.isArray(value?.saved) ? value.saved : [], useful: Array.isArray(value?.useful) ? value.useful : [],
      locators: value?.locators && typeof value.locators === "object" ? value.locators : {} };
  } catch {
    return { saved: [], useful: [], locators: {} };
  }
}

function simulateExampleSearch(text: string, fixtures: DiscoveryMatch[]) {
  const tokens = text.toLowerCase().match(/[a-z0-9]+/g)?.filter((word) => word.length > 2 && !demoSearchWords.has(word)) || [];
  return fixtures.filter((record) => {
    const content = [record.title, record.currentIssue, record.solution, record.historicalProject, record.explanation].join(" ").toLowerCase();
    return tokens.some((word) => content.includes(word));
  });
}

function DiscoveryWorkspace({ scope, exampleLink, refreshGlobal }: {
  scope: WorkspaceScope; exampleLink: string | null; refreshGlobal: () => Promise<void>;
}) {
  const defaultSample = scope.organizationId === "org_demo" && scope.projectId === "project_echo";
  const storageKey = "echo-discovery:" + JSON.stringify([scope.organizationId, scope.projectId, scope.principalId]);
  const [view, setView] = useState<boolean | null>(exampleLink ? true : null);
  const [feed, setFeed] = useState<Feed | null>(null);
  const [catalog, setCatalog] = useState<{ memories: MemoryRecord[] | null; documents: IndexedDocument[] | null } | null>(null);
  const [feedLoading, setFeedLoading] = useState(true);
  const [feedError, setFeedError] = useState("");
  const [moreLoading, setMoreLoading] = useState(false);
  const [filters, setFilters] = useState<Filters>(initialFilters);
  const [draft, setDraft] = useState(exampleLink === "checkout" ? checkoutExample.currentIssue || "" : "");
  const [searchProject, setSearchProject] = useState(scope.projectId);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [submitted, setSubmitted] = useState("");
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [savedOnly, setSavedOnly] = useState(false);
  const [preferences, setPreferences] = useState(() => fromStorage(storageKey));
  const [savedRecords, setSavedRecords] = useState<DiscoveryMatch[]>([]);
  const [savedLoading, setSavedLoading] = useState(false);
  const [savedError, setSavedError] = useState("");
  const [activeId, setActiveId] = useState(exampleLink === "checkout" ? checkoutExample.id : "");
  const [sampleReadIds, setSampleReadIds] = useState(new Set<string>());
  const [localReadIds, setLocalReadIds] = useState(new Set<string>());
  const [dialog, setDialog] = useState<DialogItem | null>(null);
  const [expandedGroups, setExpandedGroups] = useState(new Set<CatalogCategory>());
  const [requestedSearch, setRequestedSearch] = useState(false);
  const feedSequence = useRef(0);
  const activeSearch = useRef(0);
  const mounted = useRef(false);
  const comparisonRef = useRef<HTMLDivElement>(null);
  const sample = view ?? (defaultSample && !feed?.matches.length && !catalog?.memories?.length && !catalog?.documents?.length);
  const fixtures = exampleLink === "checkout" ? [checkoutExample, ...sampleDiscoveries.slice(1)] : sampleDiscoveries;
  const alerts = sample ? fixtures.map((row) => ({ ...row, read: row.read || sampleReadIds.has(row.id) }))
    : (feed?.matches || []).map((row) => ({ ...row, read: row.read || localReadIds.has(row.notificationId || "") }));
  const memories = sample ? sampleMemories : catalog?.memories || [];
  const documents = sample ? sampleDocuments : catalog?.documents || [];

  useEffect(() => {
    mounted.current = true;
    let current = true;
    requestKnowledgeCatalog(scope).then((data) => { if (current) setCatalog(data); });
    return () => {
      current = false;
      mounted.current = false;
      feedSequence.current++;
      activeSearch.current++;
    };
  }, [scope]);

  const loadFeed = useCallback(async (background = false) => {
    const sequence = ++feedSequence.current;
    if (!background) setFeedLoading(true);
    try {
      const data = await requestDiscoveryFeed(scope);
      if (feedSequence.current !== sequence) return;
      setFeed((previous) => {
        if (!background || !previous) return data;
        const freshIds = new Set(data.matches.map((row) => row.notificationId));
        return { matches: [...data.matches, ...previous.matches.filter((row) => !freshIds.has(row.notificationId))],
          cursor: previous.matches.length > data.matches.length ? previous.cursor : data.cursor };
      });
      setFeedError("");
    } catch (error) {
      if (feedSequence.current === sequence && !background) setFeedError(extractApiError(error, "Could not load discovery alerts"));
    } finally {
      if (feedSequence.current === sequence) setFeedLoading(false);
    }
  }, [scope]);

  useEffect(() => { void loadFeed(); }, [loadFeed]);
  useEffect(() => {
    if (sample || feedLoading || moreLoading) return;
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void loadFeed(true); }, 45000);
    return () => window.clearInterval(timer);
  }, [sample, feedLoading, moreLoading, loadFeed]);

  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify(preferences)); } catch { /* optional browser storage */ }
  }, [preferences, storageKey]);

  useEffect(() => {
    if (!savedOnly || sample) return;
    let current = true;
    const searches = new Map<string, Promise<SearchResult>>();
    const ids = preferences.saved.filter((id) => preferences.locators[id]);
    setSavedLoading(Boolean(ids.length));
    setSavedError("");
    const lookups = ids.map(async (id) => {
      const locator = preferences.locators[id];
      if ("notificationId" in locator) return requestSavedAlert(scope, locator.notificationId);
      const key = JSON.stringify(locator);
      const request = searches.get(key) || requestDiscoveries({ ...scope, projectId: locator.project }, locator.text);
      searches.set(key, request);
      const found = (await request).matches.find((record) => record.id === id);
      if (!found) throw new Error("No longer available");
      return found;
    });
    Promise.allSettled(lookups).then((records) => {
      if (!current) return;
      setSavedRecords(records.flatMap((record) => record.status === "fulfilled" ? [record.value] : []));
      if (records.some((record) => record.status === "rejected")) setSavedError("Some saved recommendations could not be confirmed in the workspace.");
      setSavedLoading(false);
    });
    return () => { current = false; };
  }, [preferences.locators, preferences.saved, sample, savedOnly, scope]);

  async function loadMore() {
    if (!feed?.cursor || moreLoading) return;
    const sequence = feedSequence.current;
    setMoreLoading(true);
    try {
      const data = await requestDiscoveryFeed(scope, feed.cursor);
      if (feedSequence.current !== sequence) return;
      setFeed((previous) => {
        const ids = new Set(previous?.matches.map((row) => row.notificationId));
        return { matches: [...(previous?.matches || []), ...data.matches.filter((row) => !ids.has(row.notificationId))], cursor: data.cursor };
      });
    } catch (error) {
      if (feedSequence.current === sequence) toast.error(extractApiError(error, "Could not load earlier alerts"));
    } finally {
      if (mounted.current) setMoreLoading(false);
    }
  }

  function changeView(example: boolean) {
    activeSearch.current++;
    setView(example);
    setActiveId("");
    setResult(null);
    setSearchError("");
    setSubmitted("");
    setRequestedSearch(false);
    setFilters(initialFilters);
    setSearchLoading(false);
    setSavedOnly(false);
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = draft.trim();
    if (!query || searchLoading) return;
    const searchId = ++activeSearch.current;
    setSearchError("");
    setResult(null);
    setActiveId("");
    setSearchLoading(true);
    setSubmitted(query);
    setRequestedSearch(true);
    setView(sample);
    setSavedOnly(false);
    try {
      const data = sample ? { matches: simulateExampleSearch(query, fixtures), unavailable: [] }
        : await requestDiscoveries({ ...scope, projectId: searchProject.trim() || scope.projectId }, query);
      if (activeSearch.current === searchId) setResult(data);
    } catch (error) {
      if (activeSearch.current === searchId) setSearchError(extractApiError(error, "Could not search historical knowledge"));
    } finally {
      if (activeSearch.current === searchId) setSearchLoading(false);
    }
  }

  async function selectAlert(match: DiscoveryMatch) {
    setActiveId(match.notificationId || match.id);
    if (window.matchMedia("(max-width: 1150px)").matches) comparisonRef.current?.scrollIntoView({ block: "start" });
    if (match.read) return;
    if (match.example) {
      setSampleReadIds((current) => new Set([...current, match.id]));
    } else if (match.notificationId) {
      const id = match.notificationId;
      setLocalReadIds((current) => new Set([...current, id]));
      try {
        await readDiscoveryAlert(scope, id);
        void refreshGlobal();
      } catch (error) {
        setLocalReadIds((current) => { const next = new Set(current); next.delete(id); return next; });
        toast.error(extractApiError(error, "Could not mark the alert as read"));
      }
    }
  }

  const allEntries = buildDiscoveryCatalog([...(result?.matches || []), ...alerts], memories, documents, sample);
  const projects = valuesFrom(allEntries, (entry) => entry.project);
  const departments = valuesFrom(allEntries, (entry) => entry.department);
  const matchesContext = (entry: { project?: string; department?: string; date?: string }) =>
    (!filters.project || entry.project === filters.project)
    && (!filters.department || (filters.department === "unrecorded" ? !entry.department : entry.department === filters.department))
    && withinDays(entry.date, filters.date);
  const compareRank = (a: { relevance?: number; date?: string }, b: { relevance?: number; date?: string }) => {
    const newest = (Date.parse(b.date || "") || 0) - (Date.parse(a.date || "") || 0);
    return filters.rank === "newest" ? newest : (b.relevance ?? -1) - (a.relevance ?? -1) || newest;
  };
  const matchContext = (match: DiscoveryMatch) => matchesContext({
    project: match.historicalProject, department: match.department, date: match.discoveredAt || match.resolvedAt || match.date,
  }) && (!filters.category || allEntries.some((entry) => entry.category === filters.category && entry.match?.id === match.id));
  const filteredAlerts = alerts.filter(matchContext).sort((a, b) => compareRank(
    { relevance: a.relevance, date: a.discoveredAt }, { relevance: b.relevance, date: b.discoveredAt },
  ));
  const searchMatches = result?.matches.filter(matchContext).sort(compareRank) || [];
  const savedMatches = [...new Map([...savedRecords.filter(matchContext), ...filteredAlerts, ...searchMatches]
    .filter((row) => Boolean(row.example) === sample && preferences.saved.includes(row.id)).map((row) => [row.id, row])).values()];
  const matches = savedOnly ? savedMatches : filteredAlerts;
  const feature = [...matches, ...searchMatches].find((row) => (row.notificationId || row.id) === activeId)
    || (savedOnly ? matches[0] : requestedSearch ? searchMatches[0] : matches[0]);
  const visibleEntries = allEntries.filter((entry) => matchesContext(entry) && (!filters.category || filters.category === entry.category))
    .sort(compareRank);
  const showCatalog = !savedOnly && (!requestedSearch || allEntries.length > 0);
  const metrics = discoveryCounts(sample ? alerts : feed ? alerts : null, sample ? memories : catalog?.memories ?? null);
  const hasFilters = Boolean(filters.project || filters.department || filters.date || filters.category);

  function togglePreference(kind: "saved" | "useful", match: DiscoveryMatch) {
    const has = preferences[kind].includes(match.id);
    setPreferences((current) => {
      const next = { ...current, [kind]: has ? current[kind].filter((item) => item !== match.id) : [...current[kind], match.id] };
      if (kind !== "saved" || match.example) return next;
      next.locators = { ...current.locators };
      if (has) delete next.locators[match.id];
      else if (match.notificationId) next.locators[match.id] = { notificationId: match.notificationId };
      else if (match.currentIssue) next.locators[match.id] = { text: match.currentIssue, project: match.currentProject };
      return next;
    });
    toast.success(kind === "saved" ? (has ? "Recommendation removed from saved" : "Recommendation saved in this browser")
      : has ? "Usefulness mark removed" : "Marked as useful in this browser");
  }

  function showSource(source: EvidenceSource, example: boolean) {
    setDialog({ title: source.title, description: example ? "Illustrative source" : "Source reference",
      summary: source.excerpt, evidence: [{ ...source, excerpt: undefined }] });
  }

  function showEntry(entry: CatalogEntry) {
    if (entry.match) {
      setDialog({ title: entry.match.title, description: sample ? "Illustrative historical discovery" : "Historical discovery",
        summary: entry.match.explanation, evidence: entry.evidence, match: entry.match });
    } else {
      setDialog({ title: entry.title, description: sample ? "Illustrative source record" : catalogCategories[entry.category],
        summary: entry.summary, evidence: entry.evidence });
    }
  }

  return (
    <div className="knowledge-page discovery-page">
      <header className="knowledge-page-heading">
        <div><h2>Forgotten Knowledge Discovery</h2><p>Past decisions and solutions, surfaced when your team needs them.</p></div>
        <KnowledgeMode sample={sample} onChange={changeView} />
      </header>
      <section className="discovery-hero">
        <div>
          <h3>Rediscover what your organization already knows.</h3>
          <p>Uncover forgotten decisions, historical solutions, and hidden connections before repeating past mistakes.</p>
          <form className="discovery-search" role="search" onSubmit={search}>
            <div className="discovery-search-box">
              <Search size={20} aria-hidden="true" />
              <input value={draft} onChange={(event) => setDraft(event.target.value)} aria-label="Describe a problem, incident, or topic"
                placeholder="Describe a problem, incident, or topic..." maxLength={8000} required />
              <button type="submit" className="echo-btn-primary" disabled={searchLoading} aria-label={searchLoading ? "Searching" : "Search discoveries"}>
                <span>{searchLoading ? "Searching…" : "Search discoveries"}</span><ArrowRight size={16} />
              </button>
            </div>
            {sample ? <span className="discovery-search-note">Search the illustrative sample records.</span>
              : <details className="discovery-project-scope">
                <summary><SlidersHorizontal size={13} /> Search project <strong>{searchProject || scope.projectId}</strong><ChevronDown size={13} /></summary>
                <label>Target project ID<input value={searchProject} className="echo-input" pattern="[A-Za-z0-9_\-]+" maxLength={64}
                  onChange={(event) => setSearchProject(event.target.value)} /></label>
              </details>}
          </form>
        </div>
        <img src={archiveCard} alt="" width={244} height={163} />
      </section>
      <DiscoveryMetrics metrics={metrics} />
      <div className="knowledge-filter-bar" aria-label="Discovery filters">
        <span><SlidersHorizontal size={15} /> Filters</span>
        <label><span className="sr-only">Sort by relevance</span><select aria-label="Sort discoveries" value={filters.rank}
          onChange={(event) => setFilters({ ...filters, rank: event.target.value as Filters["rank"] })}><option value="relevance">Most relevant</option><option value="newest">Most recent</option></select></label>
        <label><span className="sr-only">Project</span><select value={filters.project} onChange={(event) => setFilters({ ...filters, project: event.target.value })}>
          <option value="">All projects</option>{projects.map((project) => <option key={project}>{project}</option>)}</select></label>
        <label><span className="sr-only">Department</span><select value={filters.department} onChange={(event) => setFilters({ ...filters, department: event.target.value })}>
          <option value="">All departments</option>{departments.map((department) => <option key={department}>{department}</option>)}<option value="unrecorded">Department not recorded</option></select></label>
        <label><span className="sr-only">Date range</span><select value={filters.date} onChange={(event) => setFilters({ ...filters, date: event.target.value })}>
          <option value="">All dates</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last year</option></select></label>
        <label><span className="sr-only">Knowledge category</span><select value={filters.category} onChange={(event) =>
          setFilters({ ...filters, category: event.target.value as Filters["category"] })}>
          <option value="">All categories</option>{categories.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        {hasFilters && <button type="button" className="knowledge-clear" onClick={() => setFilters(initialFilters)}>Clear filters</button>}
      </div>

      {requestedSearch && (
        <section className="echo-card discovery-search-results">
          <div><h2>Search results</h2><strong>{submitted}</strong><button type="button" className="knowledge-clear" onClick={() => {
            activeSearch.current++;
            setResult(null); setSearchLoading(false); setRequestedSearch(false); setSearchError(""); setActiveId("");
          }}>Clear search</button></div>
          {searchLoading ? <KnowledgeSkeleton label="Searching historical records…" /> : searchError ? <p className="knowledge-error" role="alert">{searchError}</p>
            : searchMatches.length ? <ul>{searchMatches.map((match) => <li key={match.id}><button type="button" onClick={() => selectAlert(match)}>
              <BookOpen size={15} /><span>{match.title}</span><MatchBadge match={match} /><ArrowRight size={14} />
            </button></li>)}</ul> : <p className="knowledge-muted">No historical matches meet the search and filters.</p>}
          {!!result?.unavailable.length && <p className="knowledge-muted">Some search evidence was unavailable ({result.unavailable.join(", ")}).</p>}
        </section>
      )}

      <div className="discovery-main-grid">
        <div className="discovery-feature-slot" ref={comparisonRef}>
          {feature ? <DiscoveryComparison key={feature.notificationId || feature.id} match={feature}
            saved={preferences.saved.includes(feature.id)} useful={preferences.useful.includes(feature.id)}
            onSave={() => togglePreference("saved", feature)} onUseful={() => togglePreference("useful", feature)}
            onIncident={() => showEntry({ id: feature.id, title: feature.title, category: "incidents", evidence: feature.evidence, match: feature })}
            onSource={(source) => showSource(source, sample)} />
            : <section className="echo-card discovery-feature-empty">
              <span className="knowledge-icon-badge is-coral"><Compass size={23} /></span>
              {feedLoading && !requestedSearch ? <KnowledgeSkeleton label="Loading workspace discoveries…" />
                : <KnowledgeState title={requestedSearch ? "No match selected" : "Historical matches appear here"}>
                  {requestedSearch ? "Search another topic or select an alert from the feed." : "Describe a current issue or choose a discovery alert to review its evidence."}
                </KnowledgeState>}
              {!sample && !feedLoading && <button type="button" className="echo-btn-secondary" onClick={() => changeView(true)}>Explore sample discovery</button>}
            </section>}
        </div>
        <DiscoveryFeed matches={matches} active={feature?.notificationId || feature?.id} onOpen={selectAlert}
          loading={!sample && (savedOnly ? savedLoading : feedLoading)} error={sample ? undefined : savedOnly ? savedError : feedError}
          savedOnly={savedOnly} onSavedOnly={setSavedOnly}
          onRefresh={() => void loadFeed()} hasMore={!sample && Boolean(feed?.cursor)} onMore={loadMore}
          moreLoading={moreLoading} example={sample} />
      </div>

      {showCatalog && (
        <section className="discovery-catalog">
          <div className="discovery-catalog-heading"><div><h2>Explore related knowledge</h2>
            <p>Browse source records and relationships behind these discoveries.</p></div>
            <Link to={sample ? "/graph?example=nova" : "/graph"} className="knowledge-text-link"><GitBranch size={15} /> Open knowledge graph <ArrowUpRight size={14} /></Link>
          </div>
          <div className="discovery-catalog-grid">
            {categories.filter(([category]) => !filters.category || filters.category === category).map(([category, label]) => {
              const entries = [...new Map(visibleEntries.filter((entry) => entry.category === category).map((item) => [item.id, item])).values()];
              if (!entries.length && (!filters.category || category === "people")) return null;
              const expanded = expandedGroups.has(category);
              return <article className="echo-card discovery-catalog-card" key={category}>
                <div><span className="knowledge-icon-badge is-blue"><FileSearch size={16} /></span><h3>{label}</h3><span>{entries.length}</span></div>
                {entries.length ? <ul>{entries.slice(0, expanded ? undefined : 3).map((entry) => <li key={entry.id}>
                  <button type="button" onClick={() => showEntry(entry)}><span><strong>{entry.title}</strong>
                    <small>{[entry.project, displayDate(entry.date)].filter(Boolean).join(" · ") || "Source record"}</small></span><ArrowUpRight size={14} />
                  </button>
                </li>)}</ul> : <p className="knowledge-muted">No records meet these filters.</p>}
                {entries.length > 3 && <button type="button" className="knowledge-clear" aria-expanded={expanded} onClick={() => setExpandedGroups((current) => {
                  const next = new Set(current); if (next.has(category)) next.delete(category); else next.add(category); return next;
                })}>{expanded ? "Show fewer" : "Show all records"}</button>}
              </article>;
            })}
          </div>
          {!visibleEntries.length && <div className="echo-card"><KnowledgeState title="No related records match this view">
            {hasFilters ? "Clear a filter to see more records." : "Related records appear when sources are indexed and referenced in discoveries."}
          </KnowledgeState></div>}
        </section>
      )}
      <EvidenceDialog open={!!dialog} title={dialog?.title || "Evidence"} description={dialog?.description || "Source details"} onClose={() => setDialog(null)}>
        {dialog && <div className="knowledge-dialog-body">
          {dialog.summary && <p>{dialog.summary}</p>}
          {dialog.match && <>
            {dialog.match.resolvedAt && <p><strong>Resolved</strong> {displayDate(dialog.match.resolvedAt)}</p>}
            {dialog.match.rootCause && <p><strong>Root cause</strong> {dialog.match.rootCause}</p>}
            {dialog.match.solution && <p><strong>{dialog.match.example ? "Implemented solution" : "Documented solution"}</strong> {dialog.match.solution}</p>}
            {dialog.match.outcome && <p><strong>Documented outcome</strong> {dialog.match.outcome}</p>}
          </>}
          <h3>Supporting evidence</h3>
          <EvidenceList sources={dialog.evidence} example={sample} />
        </div>}
      </EvidenceDialog>
    </div>
  );
}

export default function Discovery() {
  const { organizationId, projectId, principalId, refreshNotifications } = useScope();
  const [params] = useSearchParams();
  const example = params.get("example");
  const key = JSON.stringify([organizationId, projectId, principalId, example]);
  const scope = useMemo(() => ({ organizationId, projectId, principalId }), [organizationId, projectId, principalId]);
  return <DiscoveryWorkspace key={key} scope={scope} exampleLink={example} refreshGlobal={refreshNotifications} />;
}
