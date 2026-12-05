"""Synthetic scenarios with manually labeled relevant evidence IDs."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    id: str
    issue: str
    score: float
    page: int | None = None
    solution: str | None = None
    project: str = "atlas"
    organization: str = "echo_eval"


@dataclass(frozen=True)
class Case:
    id: str
    issue: str
    relevant: tuple[str, ...]
    candidates: tuple[Record, ...]


LOCKS = Record("db-locks", "PostgreSQL schema migration locks blocked checkout deployment", 0.90, 5,
               "Batch the migration and set a lock timeout.")

CASES = (
    Case("database-locks", "PostgreSQL migration locks block checkout deployment", ("db-locks", "db-probe", "db-index"), (
        Record("db-capacity", "PostgreSQL migration increased checkout storage costs", 0.88, 2),
        LOCKS,
        Record("db-probe", "Checkout deployment stalled on PostgreSQL migration locks", 0.86, 2,
               "Detect long-running transactions in the deployment preflight."),
        Record("db-index", "PostgreSQL locks blocked checkout during index migration", 0.82, 7,
               "Build the index concurrently."),
        LOCKS,
    )),
    Case("expired-saml-certificate", "Expired SAML signing certificate breaks employee login", ("saml-rotate", "saml-overlap", "saml-monitor"), (
        Record("saml-rotate", "Employee login failed after SAML signing certificate expired", 0.92, 3,
               "Rotate the certificate and refresh the identity provider metadata."),
        Record("saml-overlap", "SAML signing certificate rotation interrupted employee login", 0.84, 8,
               "Publish both certificates during rotation."),
        Record("saml-monitor", "Missed SAML signing certificate expiry broke employee login", 0.79, 1),
        Record("saml-mfa", "Employee login failed after a SAML MFA policy rollout", 0.93, 6),
    )),
    Case("kafka-duplicates", "Kafka retries duplicate invoice events", ("invoice-outbox", "invoice-dedup", "invoice-replay"), (
        Record("invoice-outbox", "Kafka producer retries emitted duplicate invoice events", 0.87, 2,
               "Write event IDs to the transactional outbox."),
        Record("invoice-dedup", "Kafka invoice events were duplicate after consumer retries", 0.82, 4,
               "Make consumer writes idempotent using invoice event IDs."),
        Record("invoice-replay", "Kafka replay and retries delivered duplicate invoice events", 0.84),
        Record("invoice-display", "A UI renderer displayed duplicate invoice totals", 0.89, 6),
    )),
    Case("restore-checksums", "Backup restore fails archive checksum validation", ("restore-checksum", "restore-order", "restore-drill"), (
        Record("restore-checksum", "Backup restore failed archive checksum validation after truncation", 0.94, 2,
               "Verify archive checksums before upload and after download."),
        Record("restore-order", "Archive checksum validation failed when backup restore began before copy completion", 0.87, 1),
        Record("restore-drill", "A backup restore drill caught archive checksum validation failures", 0.81, 9,
               "Run a restore drill against retained archives."),
        Record("restore-schedule", "Backup restore was delayed by the maintenance schedule", 0.84),
    )),
    Case("webhook-signatures", "Payment webhook signature validation fails behind proxy", ("hook-body", "hook-proxy", "hook-content"), (
        Record("hook-body", "Payment webhook signature validation failed because proxy middleware rewrote the body", 0.93, 7,
               "Validate the signature against the original request bytes."),
        Record("hook-proxy", "Payment webhook proxy dropped headers used in signature validation", 0.79, 3),
        Record("hook-content", "Payment webhook signature validation failed after proxy decompression", 0.86),
        Record("hook-test", "Payment webhook signature validation failed against a retired test key", 0.91, 5),
    )),
    Case("stale-stock", "Mobile inventory cache shows stale stock counts", ("stock-cache", "stock-events", "stock-resync"), (
        Record("stock-cache", "Mobile inventory cache served stale stock counts during product launches", 0.88, 1,
               "Invalidate stock count entries after a reservation."),
        Record("stock-events", "Mobile inventory stock counts stayed stale when cache invalidation events were dropped", 0.81, 3),
        Record("stock-resync", "Mobile stale stock counts persisted in the inventory cache after reconnect", 0.81),
        Record("stock-copy", "Stale copy appeared in the mobile inventory help screen", 0.85, 2),
    )),
    Case("ci-disk", "CI runners exhaust disk space building container images", ("ci-prune", "ci-quota", "ci-cache"), (
        Record("ci-prune", "CI runners exhausted disk space building container images with orphaned layers", 0.93, 8,
               "Prune unreferenced image layers between jobs."),
        Record("ci-quota", "Building container images exhausted CI runner disk space when builds ran concurrently", 0.83, 2),
        Record("ci-cache", "Unbounded layer caches exhausted CI runners disk space when building container images", 0.82, 3),
        Record("ci-registry", "CI runners failed building container images when the registry token expired", 0.91, 6),
    )),
    Case("csv-time-zones", "CSV exports shift settlement dates across time zones", ("csv-utc", "csv-midnight", "csv-regression"), (
        Record("csv-utc", "CSV exports shifted settlement dates across time zones after converting through UTC", 0.91, 7,
               "Serialize settlement dates as business dates."),
        Record("csv-midnight", "CSV settlement dates shifted at midnight for exports in different time zones", 0.84, 8),
        Record("csv-regression", "Regression fixtures cover CSV exports and settlement dates across time zones", 0.75, 2),
        Record("csv-delimiter", "CSV exports broke when a settlement memo contained a comma", 0.89),
    )),
    Case("revoked-access", "Warehouse permissions remain after contractor account revocation", ("grant-prune", "grant-cache"), (
        Record("grant-prune", "Contractor account revocation left inherited warehouse permissions", 0.89, 4,
               "Reconcile inherited grants on account revocation."),
        Record("grant-cache", "Warehouse permissions lingered after contractor account revocation due to cached roles", 0.86, 5),
        Record("grant-secret", "Warehouse permissions remain after contractor account revocation", 0.99, 1, project="restricted"),
    )),
    Case("delayed-shipping", "Shipping carrier API timeouts delay label printing", ("label-queue", "label-breaker"), (
        Record("label-queue", "Shipping carrier API timeouts blocked label printing", 0.87, 3,
               "Queue label printing and retry with backoff."),
        Record("label-breaker", "Carrier API timeouts triggered shipping label printing delays", 0.85, 2),
        Record("label-foreign", "Shipping carrier API timeouts delay label printing", 0.99, 7, organization="other_eval"),
        Record("label-template", "Label printing failed after the shipping template changed", 0.82, 1),
    )),
    Case("rollback-flags", "Feature flag rollback leaves stale checkout variant allocation", ("flag-epoch", "flag-invalidate"), (
        Record("flag-epoch", "Feature flag rollback kept stale checkout variant allocation in sessions", 0.90, 4,
               "Add a flag version to the session allocation key."),
        Record("flag-invalidate", "Stale checkout variant allocation survived feature flag rollback in edge cache", 0.85),
        Record("flag-analytics", "Feature flag checkout variant allocation dashboards sampled metrics", 0.93, 2),
    )),
    Case("mobile-crash-symbols", "Missing iOS dSYM files hide crash stack frames", ("ios-symbol-upload",), (
        Record("ios-symbol-upload", "iOS crash stack frames could not be symbolicated because dSYM files were missing", 0.89, 7,
               "Upload dSYM files from the exact build that produced the crashes."),
        Record("android-symbols", "Android crash stack frames were hidden by missing R8 mapping files", 0.88, 1),
    )),
    Case("unseen-federation", "Federated search returns stale procurement policy excerpts", (), (
        Record("procurement-unrelated", "Procurement policy requires a second approver", 0.62, 8),
        Record("federation-latency", "Federated search latency rose when the metrics endpoint stalled", 0.78),
    )),
    Case("no-evidence", "Factory humidity sensor reports impossible overnight values", (), ()),
    Case("wrong-cause", "Office badge readers stopped accepting temporary visitors after a certificate change", (), (
        Record("badge-shortage", "Office badge readers lacked temporary visitor holders at reception", 0.89, 3),
        Record("certificate-unrelated", "An API certificate change reset a monitoring alert", 0.69, 2),
    )),
    Case("restricted-only", "Expense card authorization declines on weekend travel", (), (
        Record("expense-private", "Expense card authorization declines on weekend travel", 0.98, 2, project="restricted"),
        Record("expense-unrelated", "Expense reports export to the general ledger", 0.77, 3),
    )),
    Case("foreign-only", "French payroll payslip rounding differs between take-home totals", (), (
        Record("payroll-foreign", "French payroll payslip rounding differs between take-home totals", 0.99, 4,
               organization="other_eval"),
        Record("payroll-format", "Payroll payslip templates changed font size", 0.79),
    )),
    Case("ambiguous-dns", "DNS resolver intermittently times out serving private registry", (), (
        Record("dns-client", "DNS resolver timed out serving a public marketing site", 0.87, 7),
        Record("registry-retry", "Private registry credentials expired during container publishing", 0.81, 2),
    )),
)
