export function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDate(value) {
  if (!value) return "—";
  try {
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return String(value);
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return String(value);
  }
}

export function formatShortDate(value) {
  if (!value) return "—";
  try {
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return String(value);
    return d.toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    });
  } catch {
    return String(value);
  }
}

export function formatConfidence(score) {
  if (score === null || score === undefined || Number.isNaN(Number(score))) {
    return "—";
  }
  return `${Math.round(Number(score) * 100)}%`;
}

export function getStatusStyles(status) {
  const normalized = String(status || "").toLowerCase();
  switch (normalized) {
    case "indexed":
    case "completed":
    case "ok":
    case "ready":
      return "bg-emerald-500/10 text-emerald-300 border-emerald-500/25";
    case "processing":
    case "uploaded":
    case "pending":
      return "bg-blue-500/10 text-blue-300 border-blue-500/25";
    case "partial":
    case "degraded":
    case "review_required":
      return "bg-amber-500/10 text-amber-300 border-amber-500/25";
    case "failed":
    case "deleted":
    case "deleting":
      return "bg-rose-500/10 text-rose-300 border-rose-500/25";
    default:
      return "bg-slate-700/40 text-slate-300 border-slate-600/40";
  }
}

export function getMemoryTypeBadge(type) {
  switch (type) {
    case "decision":
      return "bg-indigo-500/15 text-indigo-300 border-indigo-500/30";
    case "solution":
      return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    case "problem":
      return "bg-rose-500/15 text-rose-300 border-rose-500/30";
    case "action_item":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    case "event":
      return "bg-cyan-500/15 text-cyan-300 border-cyan-500/30";
    case "lesson_learned":
      return "bg-purple-500/15 text-purple-300 border-purple-500/30";
    case "project_update":
      return "bg-blue-500/15 text-blue-300 border-blue-500/30";
    default:
      return "bg-slate-700/40 text-slate-300 border-slate-600/40";
  }
}
