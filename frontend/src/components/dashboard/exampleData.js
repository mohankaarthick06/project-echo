export const exampleDiscovery = {
  historical_issue: "Database migration caused checkout timeouts",
  documented_solution: "Backfill in small batches, then add the constraint after peak traffic to avoid locking the checkout table.",
  relevance_score: 0.94,
  citations: [{ source_name: "Checkout migration postmortem", scope: { project_id: "Project Atlas" } }],
};

const exampleDate = (daysAgo) => {
  const date = new Date();
  date.setDate(date.getDate() - daysAgo);
  return date.toISOString();
};

export const exampleDocuments = [
  { id: "sample-1", source_name: "Platform architecture review.pdf", knowledge_type: "Architecture", created_at: exampleDate(0) },
  { id: "sample-2", source_name: "Checkout migration postmortem.docx", knowledge_type: "Incident report", created_at: exampleDate(1) },
  { id: "sample-3", source_name: "Engineering onboarding guide.pdf", knowledge_type: "Team handbook", created_at: exampleDate(2) },
];

export const exampleMemories = [
  { memory_id: "sample-m1", memory_type: "decision", content: "Adopt phased migrations for high-traffic services.", timestamp: exampleDate(0) },
  { memory_id: "sample-m2", memory_type: "project_update", content: "Project Atlas completed its checkout rollout.", timestamp: exampleDate(1) },
  { memory_id: "sample-m3", memory_type: "lesson_learned", content: "Published database migration guidance for service owners.", timestamp: exampleDate(2) },
];

export const exampleRelationships = [
  { source_id: "Project Atlas", source_type: "project", target_id: "Postmortem", target_type: "document" },
  { source_id: "Project Atlas", source_type: "project", target_id: "Checkout", target_type: "technology" },
  { source_id: "Project Atlas", source_type: "project", target_id: "Migration plan", target_type: "decision" },
  { source_id: "Project Atlas", source_type: "project", target_id: "Runbook", target_type: "document" },
  { source_id: "Project Atlas", source_type: "project", target_id: "Timeouts", target_type: "issue" },
  { source_id: "Postmortem", source_type: "document", target_id: "Timeouts", target_type: "issue" },
  { source_id: "Checkout", source_type: "technology", target_id: "Migration plan", target_type: "decision" },
];

export const exampleRetrievalCounts = [
  26, 32, 25, 41, 34, 51, 53, 45, 36, 52, 47, 44, 56, 49, 59,
  48, 55, 47, 62, 56, 65, 54, 71, 51, 58, 47, 72, 66, 82, 75,
];
