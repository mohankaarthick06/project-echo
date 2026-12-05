"""Separate manually labeled paraphrase cases for the unchanged Phase 7.3 ranker."""

from .evaluation_cases import Case, Record


CASES = (
    Case("beneficiary-review", "New payee setup leaves scheduled payouts stuck in review", ("beneficiary-gate",), (
        Record("beneficiary-gate", "Beneficiary onboarding blocked recurring disbursements in compliance approval", 0.89, 4,
               "Run the screening job at onboarding and release disbursements once approval posts."),
        Record("payout-export", "Scheduled payouts appeared twice in an exported reconciliation report", 0.80, 2),
    )),
    Case("signed-download-expiry", "Background workers keep retrying expired signed download links", ("download-refresh",), (
        Record("download-refresh", "Background workers retried expired signed download links after queue delays", 0.91, 6,
               "Sign a fresh link when a worker starts each attempt."),
        Record("download-quarantine", "Download links were blocked by antivirus quarantine", 0.87, 2),
    )),
    Case("calendar-dst", "Office calendar notifications fire an hour early after daylight saving changes", ("reminders-dst",), (
        Record("reminders-dst", "Meeting reminders arrived sixty minutes ahead of time after the DST transition", 0.90, 3,
               "Use the organizer's IANA time zone when recomputing recurring reminder times."),
        Record("calendar-sync", "The office calendar did not synchronize new meeting titles", 0.75),
    )),
    Case("linux-resume", "Linux desktop installers show a blank screen after resume", ("wayland-redraw",), (
        Record("wayland-redraw", "Linux desktop installers showed a blank screen after suspend and resume on Wayland", 0.92, 5,
               "Recreate the compositor surface when the machine wakes."),
        Record("desktop-proxy", "The desktop installer could not download packages through a proxy", 0.81, 1),
    )),
    Case("catalog-refresh", "Storefront search stops responding during inventory refresh", ("atomic-catalog",), (
        Record("atomic-catalog", "Product lookup timed out while the stock catalog was rebuilding", 0.91, 4,
               "Build the alternate catalog index and switch readers to it atomically."),
        Record("stock-view", "A storefront inventory tile showed stale quantities after checkout", 0.84),
    )),
    Case("billing-transfer-no-match", "Finalized billing statements appear twice after team ownership transfer", (), (
        Record("statement-attachments", "Billing statements attached twice when an invoice was submitted with a PDF", 0.89, 2),
        Record("transfer-reporting", "Team ownership transfer reset a filter in the reporting dashboard", 0.82),
    )),
)
