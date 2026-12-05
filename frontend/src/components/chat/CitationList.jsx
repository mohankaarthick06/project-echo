import { ArrowUpRight, BookOpen, ChevronDown, Compass, FileText, X } from "lucide-react";
import { Link } from "react-router-dom";

export default function CitationList({ sources, activeIndex, related, projectId, example, lookupState,
  onSelect, onClose, sourceRefs, relatedRef, loading }) {
  return (
    <>
      <div className="chat-evidence-header">
        <div className="chat-section-title"><BookOpen size={17} /><h2>Sources</h2><span>{sources.length}</span></div>
        <button type="button" className="echo-icon-button chat-close-panel" aria-label="Close sources" onClick={onClose}><X size={17} /></button>
      </div>
      <div className="chat-panel-scroll chat-evidence-body">
        {sources.length > 0 ? (
          <>
            <p className="chat-evidence-intro">{example ? "Example documents for this walkthrough" : "Document excerpts retrieved for this answer"}</p>
            {sources.map((source, index) => {
              const open = activeIndex === index;
              const title = source.filename || source.source_name || "Untitled source";
              const page = source.page_number ?? null;
              return (
                <article key={`${source.chunk_id || source.document_id}-${index}`} className={`chat-source-card ${open ? "is-selected" : ""}`}
                  ref={(element) => { sourceRefs.current[index] = element; }}>
                  <button type="button" className="chat-source-toggle" aria-expanded={open} aria-controls={`echo-source-preview-${index}`}
                    onClick={() => onSelect(open ? null : index)}>
                    <span className="chat-source-index">{index + 1}</span>
                    <span className="chat-source-title"><strong>{title}</strong><small>{source.project_id || projectId}{page !== null ? ` · Page ${page}` : ""}</small></span>
                    <ChevronDown size={15} className="chat-source-chevron" />
                  </button>
                  {source.excerpt && <blockquote id={`echo-source-preview-${index}`} className={open ? "" : "is-truncated"}>{source.excerpt}</blockquote>}
                  {open && !source.excerpt && <p id={`echo-source-preview-${index}`} className="chat-source-detail">An excerpt is unavailable for this document.</p>}
                  <div className="chat-source-relevance">
                    <span><i />{open ? "Retrieval score" : "Relevance"}</span>
                    <strong>{Number.isFinite(source.score) ? source.score.toFixed(3) : "Unavailable"}</strong>
                  </div>
                  {open && (source.source_location || source.document_id) && (
                    <div className="chat-source-detail">
                      {source.source_location && <p>{source.source_location}</p>}
                      {source.document_id && !example && <p>Document ID {source.document_id}</p>}
                    </div>
                  )}
                </article>
              );
            })}
          </>
        ) : loading ? (
          <div className="chat-skeleton chat-source-skeleton" role="status" aria-label="Retrieving sources"><i /><i /><i /></div>
        ) : (
          <div className="chat-evidence-empty"><FileText size={23} /><p>No sources for this answer yet</p><small>Document excerpts will appear here when ECHO retrieves them.</small></div>
        )}

        {(related.length > 0 || sources.length > 0 || lookupState) && (
          <section className="chat-related" ref={relatedRef}>
            <div className="chat-section-title"><Compass size={16} /><h3>Related historical knowledge</h3></div>
            {related.map((item, index) => {
              const source = item.citations?.[0];
              const origin = item.scope?.project_id || source?.scope?.project_id;
              return (
                <article className="chat-related-card" key={`${source?.chunk_id || item.historical_issue}-${index}`}>
                  {origin && <small>{origin}</small>}
                  <strong>{item.historical_issue}</strong>
                  {item.documented_solution && <p>{item.documented_solution}</p>}
                  {source && <small><FileText size={12} /> {source.source_name}{source.page_number != null ? ` · Page ${source.page_number}` : ""}</small>}
                  {item.citations?.length > 1 && (
                    <details className="chat-related-sources">
                      <summary>Additional supporting sources</summary>
                      <ul>{item.citations.slice(1).map((citation, citationIndex) =>
                        <li key={`${citation.chunk_id}-${citationIndex}`}>{citation.source_name}{citation.page_number != null ? ` · Page ${citation.page_number}` : ""}</li>
                      )}</ul>
                    </details>
                  )}
                </article>
              );
            })}
            {!related.length && <p className="chat-related-empty">{lookupState === "loading"
              ? "Looking for similar incidents…" : lookupState === "unavailable" ? "Historical lookup is unavailable."
                : lookupState === "ready" ? "No verified historical matches were found." : "Ask a follow-up to search again."}</p>}
            {!example && <Link to="/discovery" className="chat-related-link">Open discovery <ArrowUpRight size={14} /></Link>}
          </section>
        )}
      </div>
    </>
  );
}
