from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from .render_svg import render_observation_svg, render_seed_svg


def build_visual_report_html(
    *,
    round_id: str,
    prediction_dir: Path,
    seed_sections: list[dict[str, Any]],
) -> str:
    sections = "".join(_render_seed_section(section) for section in seed_sections)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Astar Island Report {escape(round_id)}</title>
  <style>
    :root {{
      --bg: #f6f3ea;
      --panel: #fffdf8;
      --ink: #14213d;
      --muted: #5b6475;
      --accent: #8b5cf6;
      --border: #d6d3cb;
      --shadow: 0 10px 25px rgba(20, 33, 61, 0.08);
      --mono: "Cascadia Code", "Consolas", monospace;
      --sans: "Segoe UI", "Arial", sans-serif;
    }}
    body {{
      margin: 0;
      background:
        radial-gradient(circle at top left, rgba(139, 92, 246, 0.08), transparent 28%),
        linear-gradient(180deg, #fbfaf7 0%, var(--bg) 100%);
      color: var(--ink);
      font-family: var(--sans);
    }}
    .page {{
      max-width: 1600px;
      margin: 0 auto;
      padding: 32px 24px 48px;
    }}
    .hero {{
      margin-bottom: 24px;
      padding: 24px 28px;
      background: var(--panel);
      border: 1px solid var(--border);
      box-shadow: var(--shadow);
    }}
    .hero h1 {{
      margin: 0 0 8px;
      font-size: 30px;
    }}
    .meta {{
      color: var(--muted);
      font-size: 14px;
      line-height: 1.6;
    }}
    .seed-card {{
      background: var(--panel);
      border: 1px solid var(--border);
      box-shadow: var(--shadow);
      margin-bottom: 24px;
      padding: 20px;
      overflow-x: auto;
    }}
    .seed-header {{
      display: flex;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
      margin-bottom: 12px;
    }}
    .seed-header h2 {{
      margin: 0;
      font-size: 22px;
    }}
    .seed-summary {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
      margin: 12px 0 18px;
    }}
    .metric {{
      padding: 12px;
      background: #f8f7f3;
      border: 1px solid var(--border);
    }}
    .metric .label {{
      display: block;
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .metric .value {{
      display: block;
      font-size: 18px;
      margin-top: 4px;
      font-family: var(--mono);
    }}
    .seed-svg {{
      width: 100%;
      height: auto;
      min-width: 980px;
    }}
    .panel-title {{
      font-size: 14px;
      font-weight: 700;
      fill: var(--ink);
    }}
    .panel-note, .legend-text {{
      font-size: 12px;
      fill: var(--muted);
    }}
    .legend-title {{
      font-size: 12px;
      font-weight: 700;
      fill: var(--ink);
    }}
    .query-list {{
      margin-top: 14px;
      font-family: var(--mono);
      font-size: 13px;
      color: var(--muted);
    }}
    .query-list code {{
      font-family: inherit;
    }}
    .observation-strip {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px;
      margin-top: 14px;
    }}
    .observation-card {{
      background: #f8f7f3;
      border: 1px solid var(--border);
      padding: 10px;
    }}
    .observation-svg {{
      width: 100%;
      height: auto;
    }}
    details {{
      margin-top: 14px;
      background: #f8f7f3;
      border: 1px solid var(--border);
      padding: 10px 12px;
    }}
    summary {{
      cursor: pointer;
      font-weight: 600;
    }}
    pre {{
      overflow-x: auto;
      font-size: 12px;
      line-height: 1.4;
      font-family: var(--mono);
      white-space: pre-wrap;
    }}
  </style>
</head>
<body>
  <div class="page">
    <section class="hero">
      <h1>Astar Island Visual Report</h1>
      <div class="meta">
        <div>Round: <strong>{escape(round_id)}</strong></div>
        <div>Prediction directory: <code>{escape(str(prediction_dir))}</code></div>
        <div>Seeds rendered: <strong>{len(seed_sections)}</strong></div>
      </div>
    </section>
    {sections}
  </div>
</body>
</html>"""


def _render_seed_section(section: dict[str, Any]) -> str:
    payload = section["prediction_payload"]
    metadata = payload.get("metadata", {})
    validation = metadata.get("validation", {})
    report = metadata.get("report", {})
    queries = metadata.get("query_plan", [])
    svg = render_seed_svg(payload, section["observations"])
    observations_html = _render_observations(section["observations"])
    debug_json = escape(section["debug_json"])
    query_text = ", ".join(
        f"#{index}@({item['x']},{item['y']},{item['w']},{item['h']}) {item.get('reason', 'n/a')}"
        for index, item in enumerate(queries)
    ) or "No queries recorded."
    return f"""
    <section class="seed-card">
      <div class="seed-header">
        <h2>Seed {payload['seed_index']}</h2>
        <div class="meta">
          <div>Prediction file: <code>{escape(section['prediction_file'])}</code></div>
        </div>
      </div>
      <div class="seed-summary">
        <div class="metric"><span class="label">Queries used</span><span class="value">{metadata.get('queries_used', 0)}</span></div>
        <div class="metric"><span class="label">Observed cells</span><span class="value">{report.get('observed_cells', 0)}</span></div>
        <div class="metric"><span class="label">Min probability</span><span class="value">{validation.get('min_probability', 0.0):.3f}</span></div>
        <div class="metric"><span class="label">Max sum error</span><span class="value">{validation.get('max_sum_error', 0.0):.6f}</span></div>
      </div>
      {svg}
      <div class="query-list"><strong>Query plan:</strong> <code>{escape(query_text)}</code></div>
      {observations_html}
      <details>
        <summary>Debug metadata</summary>
        <pre>{debug_json}</pre>
      </details>
    </section>
    """


def _render_observations(observations: list[dict[str, Any]]) -> str:
    if not observations:
        return "<div class=\"query-list\"><strong>Observed queries:</strong> <code>None cached locally.</code></div>"

    cards = "".join(
        _render_observation_card(observation)
        for observation in observations
    )
    return (
        "<div class=\"query-list\"><strong>Observed queries:</strong> "
        "<code>Cached viewport results from /simulate.</code></div>"
        f"<div class=\"observation-strip\">{cards}</div>"
    )


def _render_observation_card(observation: dict[str, Any]) -> str:
    if "grid" in observation:
        return f"<div class=\"observation-card\">{render_observation_svg(observation)}</div>"

    viewport = observation.get("viewport", {})
    viewport_text = (
        f"viewport=({viewport.get('x', '?')},{viewport.get('y', '?')},"
        f"{viewport.get('w', '?')},{viewport.get('h', '?')})"
    )
    return (
        "<div class=\"observation-card\">"
        "<div class=\"panel-title\">Cached observation metadata</div>"
        f"<div class=\"query-list\"><code>{escape(viewport_text)}</code></div>"
        "</div>"
    )
