from __future__ import annotations

from shift_handoff.schemas import ExportPeriod, HandoffExportResponse, HandoffRecord


def _indent_summary_for_markdown(summary: str) -> str:
    normalized = summary.replace("\r\n", "\n").replace("\r", "\n")
    return "\n  ".join(normalized.split("\n"))


def format_markdown_briefing(
    handoffs: list[HandoffRecord],
    *,
    since: str,
    until: str,
    title: str = "Shift Handoff Briefing",
) -> str:
    header_lines = [
        f"# {title}",
        "",
        f"**Period:** {since} to {until}",
        f"**Total handoffs:** {len(handoffs)}",
        "",
    ]

    if not handoffs:
        return "\n".join([*header_lines, "No handoffs recorded in this period.", ""])

    bullet_lines = [
        f"- **[{item.severity.upper()}]** `{item.timestamp}` ({item.author_id}): "
        f"{_indent_summary_for_markdown(item.summary)}"
        for item in handoffs
    ]
    return "\n".join([*header_lines, *bullet_lines, ""])


def format_json_briefing(
    handoffs: list[HandoffRecord],
    *,
    since: str,
    until: str,
    title: str = "Shift Handoff Briefing",
) -> HandoffExportResponse:
    return HandoffExportResponse(
        title=title,
        period=ExportPeriod(since=since, until=until),
        count=len(handoffs),
        handoffs=handoffs,
    )
