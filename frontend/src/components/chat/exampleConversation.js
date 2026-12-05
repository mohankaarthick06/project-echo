export const exampleId = "echo-example-payment";
export const exampleQuestion = "Why did our payment API experience timeout errors during peak traffic?";

const sources = [
  {
    filename: "Payment API incident report.pdf",
    document_id: "atlas-example-incident",
    chunk_id: "atlas-example-root-cause",
    project_id: "Project Atlas",
    page_number: 4,
    source_location: "Root cause analysis",
    score: 0.96,
    excerpt: "During peak checkout traffic, all available database connections were in use. Payment API requests queued while waiting for a connection and reached the upstream timeout.",
  },
  {
    filename: "Atlas payment service runbook.pdf",
    document_id: "atlas-example-runbook",
    chunk_id: "atlas-example-remediation",
    project_id: "Project Atlas",
    page_number: 12,
    source_location: "Connection pool remediation",
    score: 0.91,
    excerpt: "The team introduced transaction-level pooling and bounded connection acquisition time. Payment requests that could not acquire a connection quickly were rejected with a retryable response.",
  },
  {
    filename: "Peak traffic validation notes.pdf",
    document_id: "atlas-example-validation",
    chunk_id: "atlas-example-outcome",
    project_id: "Project Atlas",
    page_number: 3,
    source_location: "Load test findings",
    score: 0.87,
    excerpt: "The team repeated the peak-traffic load test after rollout. Connection acquisition stayed below the timeout threshold and the test recorded no pool-related payment timeouts.",
  },
];

export const exampleMessages = [
  { role: "user", content: exampleQuestion, citations: [] },
  {
    role: "assistant",
    content: [
      "A similar issue occurred in **Project Atlas**. The historical incident report identifies **database connection pool exhaustion** as the root cause. [1]",
      "### Historical root cause\nPeak checkout traffic consumed every available database connection. Requests waited for a connection until the upstream gateway timed out. [1]",
      "### Implemented solution\n- Introduced transaction-level connection pooling to reuse database connections. [2]\n- Set a time limit for acquiring a connection and returned a retryable response when the pool was full. [2]",
      "### Documented outcome\nThe follow-up load test reproduced peak traffic without any pool-related payment timeouts. [3]",
    ].join("\n\n"),
    citations: sources,
    related: [{
      historical_issue: "Payment API timeouts during peak checkout",
      documented_solution: "Use transaction-level pooling and bound connection acquisition time to keep requests from backing up.",
      relevance_score: 0.94,
      scope: { project_id: "Project Atlas" },
      citations: [{ source_name: sources[0].filename, page_number: 4, scope: { project_id: "Project Atlas" } }],
    }],
  },
];

export const exampleFollowups = [
  "How did Atlas validate the fix?",
  "Which pool metrics should we monitor?",
  "What changed in the payment service runbook?",
];
