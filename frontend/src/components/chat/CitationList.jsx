import { useState } from "react";
import { ChevronDown, ChevronUp, FileText } from "lucide-react";

export default function CitationList({ citations = [] }) {
  const [expanded, setExpanded] = useState({});

  if (!citations || citations.length === 0) return null;

  const toggle = (key) => {
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="mt-3 space-y-2 border-t border-slate-800/80 pt-3">
      <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
        Sources ({citations.length})
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        {citations.map((c, idx) => {
          const key = `${c.document_id}_${c.chunk_id}_${idx}`;
          const isOpen = !!expanded[key];
          const filename = c.filename || c.source_name || "Unknown source";

          return (
            <div
              key={key}
              className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-xs"
            >
              <button
                type="button"
                onClick={() => toggle(key)}
                className="flex w-full items-center justify-between gap-2 text-left"
              >
                <div className="flex min-w-0 items-center gap-2">
                  <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded bg-indigo-500/20 text-[10px] font-semibold text-indigo-300">
                    {idx + 1}
                  </span>
                  <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <span className="truncate font-medium text-slate-200">
                    {filename}
                  </span>
                </div>
                <div className="flex shrink-0 items-center gap-2 text-[11px] text-slate-400">
                  {c.page_number != null && <span>p.{c.page_number}</span>}
                  {isOpen ? (
                    <ChevronUp className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" />
                  )}
                </div>
              </button>

              {isOpen && (
                <div className="mt-2 space-y-1.5 border-t border-slate-800/80 pt-2 text-[11px] text-slate-300">
                  <div className="flex flex-wrap gap-x-3 gap-y-1 text-slate-400">
                    <span>Doc: {c.document_id}</span>
                    <span>Chunk: {c.chunk_id}</span>
                    {c.source_location && <span>Loc: {c.source_location}</span>}
                    {c.score != null && (
                      <span>Score: {Number(c.score).toFixed(3)}</span>
                    )}
                  </div>
                  {c.excerpt && (
                    <p className="rounded bg-slate-950/70 p-2 text-slate-300 leading-relaxed">
                      {c.excerpt}
                    </p>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
