"""Dashboard as code: one self-contained HTML file with inline SVG, built from
the SQLite store. No JavaScript, so it opens anywhere and diffs in review."""
import html
from . import store


def _bars(rows, w=520, h=120):
    if not rows:
        return "<p>no data</p>"
    mx = max(t for _d, t, _s in rows) or 1
    bw = w / len(rows)
    out = [f'<svg viewBox="0 0 {w} {h + 18}" role="img" aria-label="builds per day">']
    for i, (d, t, s) in enumerate(rows):
        th, sh = t / mx * h, s / mx * h
        x = i * bw + 2
        out.append(f'<rect x="{x:.1f}" y="{h - th:.1f}" width="{bw - 4:.1f}" height="{th:.1f}" fill="#e5484d"/>')
        out.append(f'<rect x="{x:.1f}" y="{h - sh:.1f}" width="{bw - 4:.1f}" height="{sh:.1f}" fill="#30a46c"/>')
        out.append(f'<text x="{x + 2:.1f}" y="{h + 12}" font-size="8" fill="#888">{html.escape(d[5:])}</text>')
    out.append("</svg>")
    return "".join(out)


def render(db):
    pr = store.pass_rate(db)
    du = store.durations(db)
    cats = store.failure_categories(db)
    flk = store.flaky_list(db) if hasattr(store, "flaky_list") else []
    rows = "".join(f"<tr><td>{html.escape(c)}</td><td>{n}</td></tr>" for c, n in cats) or "<tr><td colspan=2>none</td></tr>"
    frows = "".join(f"<tr><td>{html.escape(t)}</td><td>{n}</td></tr>" for t, n in flk) or "<tr><td colspan=2>none</td></tr>"
    f = lambda v: "n/a" if v is None else f"{v:.1f}"
    return f"""<!doctype html><meta charset=utf-8><title>sival-ci dashboard</title>
<style>body{{font:14px system-ui;margin:2rem;max-width:760px}}td,th{{padding:2px 12px 2px 0;text-align:left}}</style>
<h1>Build and regression health</h1>
<p>Pass rate {'n/a' if pr is None else f'{pr:.0%}'} over {du['n']} builds. Duration p50 {f(du['p50'])} s, p95 {f(du['p95'])} s.</p>
{_bars(store.daily(db))}
<h2>Failure categories</h2><table>{rows}</table>
<h2>Flaky tests (pass and fail on the same revision)</h2><table>{frows}</table>"""
