"""Annotated parameter types shared by the MCP tools.

Each alias carries a JSON-schema ``description`` (and, where useful, an
``enum`` or example) so MCP clients and models see self-describing input
schemas. Validation stays lenient where tools already return a friendly
``isError`` result for bad values (``match_type``, ``resolution``): the enum
is advertised in the schema but checked in the tool body.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

MATCH_TYPES = ["exact_match", "fuzzy_match", "multi_to_one"]
RESOLUTIONS = ["RESOLVED_CONFIRM", "RESOLVED_REJECT", "WITHDRAWN"]

MatchId = Annotated[
    str,
    Field(
        description=(
            "Match id as returned by run_recon_pass / propose_match or listed in "
            "the recon://matches/{state} resource."
        )
    ),
]
EntryId = Annotated[
    str,
    Field(description="GL or SL entry id, e.g. 'GL-2025-04-0001'. See recon://entries."),
]
GlEntryId = Annotated[
    str, Field(description="The general-ledger entry id, e.g. 'GL-2025-04-0001'.")
]
SlEntryIds = Annotated[
    list[str],
    Field(
        min_length=1,
        description="One or more sub-ledger entry ids, e.g. ['SL-2025-04-0001'].",
    ),
]
MatchTypeParam = Annotated[
    str,
    Field(
        description="Matching strategy that justifies the proposal.",
        json_schema_extra={"enum": MATCH_TYPES},
    ),
]
OptionalRationale = Annotated[
    str | None,
    Field(
        description=(
            "Why this action is justified. Recorded verbatim in the audit log; "
            "required by policy for above-materiality confirms."
        )
    ),
]
Rationale = Annotated[
    str,
    Field(description="Why this action is justified. Recorded verbatim in the audit log."),
]
ActorRef = Annotated[
    str | None,
    Field(
        description=(
            "An actor id such as 'human:controller'. This names another actor; it "
            "never changes who *you* are (identity is bound by the transport)."
        )
    ),
]
IsoTimestamp = Annotated[
    str | None,
    Field(description="ISO-8601 date or timestamp, e.g. '2025-04-30' or '2025-04-30T17:00:00Z'."),
]
InvoiceId = Annotated[str, Field(description="Vendor invoice id, e.g. 'INV-001'.")]
PaymentRunId = Annotated[
    str, Field(description="Payment run id as returned by ap_propose_payment_run.")
]
InvoicePayload = Annotated[
    dict[str, Any],
    Field(
        description=(
            "A complete Invoice object (invoice_id, vendor_id, po_id, currency, lines, "
            "totals ...). PDF/EDI parsing happens upstream in your ingestion adapter."
        )
    ),
]
