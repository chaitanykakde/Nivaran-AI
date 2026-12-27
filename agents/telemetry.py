"""Redacted model observations. Local test runs leave the trace sink disabled."""
from nivaran_catalog.tracing import record_span


def generation(incident_id, stage, usage, result):
    tokens = {"input":usage.input_tokens,"output":usage.output_tokens}
    record_span(
        str(incident_id),f"{stage}.generate",as_type="generation",model=usage.model,
        output=result,usage_details={name:count for name,count in tokens.items() if count is not None} or None,
    )
