import { Activity, Network, RotateCcw } from "lucide-react";
import type { ReactNode } from "react";

export function KnowledgeMode({ sample, onChange }: { sample: boolean; onChange: (sample: boolean) => void }) {
  return (
    <div className="knowledge-mode" role="group" aria-label="Data view">
      <button type="button" aria-pressed={!sample} onClick={() => onChange(false)}><Activity size={14} /> Live workspace</button>
      <button type="button" aria-pressed={sample} onClick={() => onChange(true)}><Network size={14} /> Sample data</button>
    </div>
  );
}

export function KnowledgeState({ title, children, onRetry }: { title: string; children?: ReactNode; onRetry?: () => void }) {
  return (
    <div className="knowledge-state">
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {onRetry && <button type="button" onClick={onRetry} className="echo-btn-secondary"><RotateCcw size={15} /> Retry</button>}
    </div>
  );
}

export function KnowledgeSkeleton({ label }: { label: string }) {
  return <div className="knowledge-skeleton" role="status"><span>{label}</span><i /><i /><i /></div>;
}
