const STORAGE_PREFIX = "echo-retrieval-days:";

function storageKey({ organizationId, projectId, principalId }) {
  return STORAGE_PREFIX + JSON.stringify([organizationId, projectId, principalId]);
}

function dayKey(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].join("-");
}

export function readRetrievalActivity(scope) {
  try {
    return JSON.parse(localStorage.getItem(storageKey(scope))) || {};
  } catch {
    return {};
  }
}

export function recordRetrieval(scope) {
  try {
    const activity = readRetrievalActivity(scope);
    const today = new Date();
    const oldest = new Date(today);
    oldest.setDate(oldest.getDate() - 29);
    const counts = Object.fromEntries(
      Array.from({ length: 30 }, (_, index) => {
        const date = new Date(oldest);
        date.setDate(oldest.getDate() + index);
        const key = dayKey(date);
        return [key, (activity[key] || 0) + Number(index === 29)];
      })
    );
    localStorage.setItem(storageKey(scope), JSON.stringify(counts));
  } catch {
    // Chat remains available when browser storage is disabled.
  }
}

export function getRetrievalSeries(scope, days) {
  const activity = readRetrievalActivity(scope);
  return Array.from({ length: days }, (_, index) => {
    const date = new Date();
    date.setDate(date.getDate() - days + index + 1);
    return {
      label: date.toLocaleDateString(undefined, { month: "short", day: "numeric" }),
      count: activity[dayKey(date)] || 0,
    };
  });
}
