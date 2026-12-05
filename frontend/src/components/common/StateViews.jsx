import { AlertTriangle, Inbox, Loader2, RefreshCw } from "lucide-react";
import { getStatusStyles } from "../../utils/formatters";

export function LoadingState({ label = "Loading organizational data..." }) {
  return (
    <div className="echo-card flex flex-col items-center justify-center gap-3 py-14 text-slate-400">
      <Loader2 className="h-6 w-6 animate-spin text-indigo-400" />
      <p className="text-sm">{label}</p>
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title, description, action = null }) {
  return (
    <div className="echo-card flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-slate-400">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      {description && (
        <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-400">
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ title = "Unable to load data", message, onRetry = null }) {
  return (
    <div className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-5">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
        <div className="flex-1">
          <h3 className="text-sm font-semibold text-rose-200">{title}</h3>
          {message && <p className="mt-1 text-xs text-rose-300/90">{message}</p>}
        </div>
        {onRetry && (
          <button type="button" onClick={onRetry} className="echo-btn-secondary py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

export function StatusBadge({ status, label = null }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize ${getStatusStyles(
        status
      )}`}
    >
      {label || status || "unknown"}
    </span>
  );
}
