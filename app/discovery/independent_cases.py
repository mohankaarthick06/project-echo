"""Fresh synthetic labels for the backend handoff evaluation."""

from .evaluation_cases import Case, Record


CASES = (
    Case("container-eviction", "Kubernetes pods evict during ephemeral disk pressure", ("disk-emptydir",), (
        Record("disk-emptydir", "Kubernetes pods evicted during ephemeral disk pressure from unbounded emptyDir logs", 0.91, 3,
               "Limit ephemeral storage and rotate logs."),
        Record("pod-quota", "Kubernetes pods were denied because the namespace exhausted CPU quota", 0.86, 2),
    )),
    Case("duplicate-redemption", "Shoppers redeem the same discount twice through concurrent checkout", ("voucher-atomic",), (
        Record("voucher-atomic", "Simultaneous order placement consumed one promotional voucher multiple times", 0.89, 4,
               "Claim each voucher with a transactional uniqueness constraint."),
        Record("discount-label", "The same discount appeared twice on a checkout label but charged correctly", 0.93, 2),
    )),
    Case("lost-offset", "Kafka consumer deployment reprocesses orders after offset reset", ("offset-commit",), (
        Record("offset-commit", "Kafka consumer deployment caused an offset reset that reprocessed orders", 0.94, 6),
        Record("sensitive-offset", "Kafka consumer deployment reprocesses orders after offset reset", 0.99, 1,
               project="restricted"),
    )),
    Case("pdf-fonts", "Japanese characters become boxes in generated PDF statements", ("font-subset",), (
        Record("font-subset", "CJK glyphs were replaced by tofu in exported account documents", 0.92, 1,
               "Embed a font that covers the statement's character set."),
        Record("statement-sort", "Japanese PDF statements appeared out of order in the export archive", 0.82, 5),
    )),
    Case("clock-drift-no-match", "Cold room telemetry drifts by a minute after firmware update", (), (
        Record("drift-browser", "Browser animation drifts when client clock time changes", 0.88, 2),
        Record("cold-defrost", "Cold room telemetry gaps coincided with nightly defrost cycles", 0.92, 8),
    )),
    Case("restricted-receipts", "Expense approval loses receipt attachments after manager reassignment", (), (
        Record("foreign-receipts", "Expense approval loses receipt attachments after manager reassignment", 0.99, 8,
               organization="other_eval"),
        Record("receipt-export", "Receipts exported as TIFF were unreadable on mobile", 0.83, 6),
    )),
)
