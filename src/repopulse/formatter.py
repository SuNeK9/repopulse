"""Output formatting helpers for terminal tables, Markdown, HTML, CSV, JSON, YAML, and SARIF."""

from __future__ import annotations

import csv
import html
import io
import json
import math
import re
from typing import Any, Sequence
from urllib.parse import quote

from repopulse.analyzer import SecretFinding
from repopulse.scanner import FileMetrics


def format_bytes(size_bytes: int) -> str:
    """Format a byte count into a human-readable string.

    Raises:
        ValueError: If ``size_bytes`` is negative; a byte count cannot be
            below zero, so a negative value signals a caller bug rather
            than a size worth rendering.
    """
    if size_bytes < 0:
        raise ValueError(f"size_bytes must be non-negative, got {size_bytes}")
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size_bytes)
    unit_index = 0

    while value >=  1024 and unit_index < len(units) - 1:
        value /= 1024.0
        unit_index += 1

    if unit_index == 0:
        return f"{int(value)} B"
    return f"{value:.2f} {units[unit_index]}"


def format_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Render a plain-text ASCII table with numeric columns right-aligned."""
    def _is_numeric(value: Any) -> bool:
        if isinstance(value, str):
            try:
                float(value)
            except ValueError:
                return False
            return True
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    str_headers = [str(h) for h in headers]
    str_rows = []
    widths = [len(h) for h in str_headers]
    numeric = [True] * len(widths)
    for row in rows:
        str_row = []
        for idx, value in enumerate(row):
            cell = str(value)
            str_row.append(cell)
            if idx < len(widths):
                widths[idx] = max(widths[idx], len(cell))
                if numeric[idx] and value is not None and cell.strip():
                    numeric[idx] = _is_numeric(value)
        str_rows.append(str_row)

    def _render_line(cells: Sequence[str]) -> str:
        return " | ".join(
            cell.rjust(widths[idx]) if numeric[idx] else cell.ljust(widths[idx])
            for idx, cell in enumerate(cells)
        )

    separator = "-+-".join("-" * w for w in widths)
    lines = [_render_line(str_headers), separator]
    lines.extend(_render_line(row) for row in str_rows)
    return "\n".join(lines)


def format_markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Render a GitHub-Flavored Markdown table."""
    def escape_cell(value: Any) -> str:
        text = str(value).replace("|", r"\|")
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")

    header_line = "| " + " | ".join(map(escape_cell, headers)) + " |"
    divider_line = "| " + " | ".join("---" for _ in headers) + " |"
    body_lines = ["| " + " | ".join(map(escape_cell, row)) + " |" for row in rows]
    return "\n".join([header_line, divider_line, *body_lines])


def format_html_table(title: str, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Render a captioned table with repository data treated as text."""
    headings = "".join(f'<th scope="col">{html.escape(str(h))}</th>' for h in headers)
    lines = [
        "<table>",
        f"<caption>{html.escape(title)}</caption>",
        f"<thead><tr>{headings}</tr></thead>",
        "<tbody>",
    ]
    for row in rows:
        cells = "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row)
        lines.append(f"<tr>{cells}</tr>")
    lines.extend(["</tbody>", "</table>"])
    return "\n".join(lines)


def format_html_report(title: str, tables: Sequence[str], note: str = "") -> str:
    """Wrap tables from format_html_table in one standalone document."""
    heading = html.escape(title)
    content = "\n".join(f'<div class="scroll">{table}</div>' for table in tables)
    footer = f"<p>{html.escape(note)}</p>" if note else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{heading}</title>
<style>
body {{ max-width: 60rem; margin: 2rem auto; padding: 0 1rem; color: #172b40; font: 1rem/1.5 system-ui, sans-serif; }}
.scroll {{ overflow-x: auto; margin-bottom: 1.5rem; }}
table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
caption {{ text-align: left; font-weight: bold; color: #12645f; padding-bottom: .5rem; }}
th, td {{ text-align: left; padding: .5rem .75rem; border-bottom: 1px solid #d7e1e4; }}
th {{ background: #eaf3f3; }}
</style>
</head>
<body>
<h1>{heading}</h1>
{content}
{footer}
</body>
</html>"""


def format_csv(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Render tabular data as CSV text."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(map(str, headers))
    writer.writerows(map(str, row) for row in rows)
    return output.getvalue().removesuffix("\n")


def format_json(payload: Any) -> str:
    """Serialize structured report output as pretty-printed JSON."""
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, float):
        if math.isnan(value):
            return ".nan"
        if math.isinf(value):
            return ".inf" if value > 0 else "-.inf"
        # Some YAML readers require a decimal point in scientific notation.
        mantissa, separator, exponent = repr(value).partition("e")
        if separator and "." not in mantissa:
            return f"{mantissa}.0e{exponent}"

    # JSON quoting preserves numeric-looking strings and escapes quotes and
    # newlines. Also escape characters YAML treats as line breaks or controls.
    return re.sub(
        r"[\x7f-\x9f\u2028\u2029\ufffe\uffff]",
        lambda match: f"\\u{ord(match[0]):04x}",
        json.dumps(value, ensure_ascii=False),
    )


def format_yaml(payload: Any) -> str:
    """Render the JSON-compatible report tree as indented YAML."""
    lines = []

    def emit(value: Any, indent: str, prefix: str) -> None:
        if not isinstance(value, (dict, list)) or not value:
            separator = " " if prefix else ""
            lines.append(indent + prefix + separator + _yaml_scalar(value))
            return
        if prefix:
            lines.append(indent + prefix)
            indent += "  "
        if isinstance(value, dict):
            for key, item in value.items():
                emit(item, indent, _yaml_scalar(key) + ":")
        else:
            for item in value:
                emit(item, indent, "-")

    emit(payload, "", "")
    return "\n".join(lines)


def format_sarif(secrets: Sequence[SecretFinding], large_files: Sequence[FileMetrics]) -> str:
    """Serialize audit findings as SARIF 2.1.0 without including matched source text."""
    rules = [
        {"id": "potential-secret", "shortDescription": {"text": "Potential hardcoded secret"}},
        {"id": "large-file", "shortDescription": {"text": "File exceeds the configured size limit"}},
    ]
    results = []

    def add_result(rule_id: str, message: str, path: str, line: int | None = None) -> None:
        location: dict[str, Any] = {"artifactLocation": {"uri": quote(path)}}
        if line is not None:
            location["region"] = {"startLine": line}
        results.append({
            "ruleId": rule_id,
            "level": "warning",
            "message": {"text": message},
            "locations": [{"physicalLocation": location}],
        })

    for secret in secrets:
        add_result("potential-secret", f"Potential secret: {secret.rule}", secret.file, secret.line)
    for file in large_files:
        add_result(
            "large-file",
            f"File size ({format_bytes(file.size_bytes)}) exceeds the configured limit.",
            file.relative_path.as_posix(),
        )

    run = {"tool": {"driver": {"name": "repopulse", "rules": rules}}, "results": results}
    return format_json({"version": "2.1.0", "runs": [run]})
