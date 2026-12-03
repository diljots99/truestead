"""The PDF renderer (T059): WeasyPrint, escaped templates, a stamp on every page.

WeasyPrint needs Pango and a bundled font in the image, so it is imported lazily. Where it is not
installed the export fails in plain words, and no partial file is kept.
"""

from __future__ import annotations

from html import escape
from typing import Any


class RendererUnavailable(RuntimeError):
    """The PDF engine is not installed in this environment."""


def build_html(report: dict[str, Any]) -> str:
    """Escaped HTML for the report. Every dynamic value goes through `escape`."""
    stamp = report["stamp"]
    footer = escape(
        f"Generated {stamp['generated_at']} · {stamp['data_state']}"
        f"{' · to date' if stamp['to_date'] else ''}{' · incomplete' if stamp['incomplete'] else ''}"
        f" · {stamp['result_hash'][:12]}"
    )
    parts = [
        "<html><head><meta charset='utf-8'><style>"
        "@page { size: A4; margin: 18mm 14mm 20mm 14mm; "
        f"@bottom-left {{ content: '{footer}'; font-size: 8pt; }} "
        "@bottom-right { content: 'Page ' counter(page) ' of ' counter(pages); font-size: 8pt; } }"
        "body { font-family: 'Noto Sans', sans-serif; font-size: 9pt; }"
        "table { width: 100%; border-collapse: collapse; } th, td { padding: 2px 4px; }"
        "thead { display: table-header-group; } td.n, th.n { text-align: right; }"
        "h1 { font-size: 14pt; } h2 { font-size: 11pt; page-break-after: avoid; }"
        "section { page-break-before: always; } section:first-of-type { page-break-before: auto; }"
        "</style></head><body>"
    ]
    for statement in report["statements"]:
        parts.append(f"<section><h1>{escape(statement['title'])}</h1><table><thead><tr><th></th>")
        for column in statement["columns"]:
            parts.append(f"<th class='n'>{escape(column['label'])}</th>")
        parts.append("</tr></thead><tbody>")
        for section in statement["sections"]:
            parts.append(
                f"<tr><th colspan='{len(statement['columns']) + 1}'>{escape(section['label'])}</th></tr>"
            )
            for line in section["lines"]:
                pad = 8 * int(line["level"])
                parts.append(f"<tr><td style='padding-left:{pad}px'>{escape(line['label'])}</td>")
                parts.extend(
                    f"<td class='n'>{escape(v) if v is not None else 'Unknown'}</td>"
                    for v in line["values"]
                )
                parts.append("</tr>")
        parts.append("</tbody></table>")
        parts.extend(
            f"<p>{escape(n['severity'].title())}: {escape(n['text'])}</p>"
            for n in statement["notes"]
        )
        parts.append("</section>")
    failed = [c for c in report["checks"] if not c["ok"]]
    parts.append("<section><h1>Checks</h1>")
    parts.extend(
        f"<p>{escape(c['name'])}: {'OK' if c['ok'] else 'FAILED'}</p>" for c in report["checks"]
    )
    if failed:
        parts.append("<p><strong>Some checks failed. Do not rely on this report.</strong></p>")
    parts.append("</section></body></html>")
    return "".join(parts)


def render(report: dict[str, Any]) -> bytes:
    try:
        from weasyprint import HTML  # type: ignore[import-not-found,unused-ignore]
    except Exception as exc:  # ImportError or a missing native library
        raise RendererUnavailable(
            "PDF export isn't set up on this server yet. Export to Excel instead."
        ) from exc
    pdf: bytes = HTML(string=build_html(report)).write_pdf()
    return pdf
