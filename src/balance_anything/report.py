"""One self-contained HTML report: no scripts to load, no network."""

from __future__ import annotations

from html import escape
from typing import Any

RATE_WORDS = ("_rate", ".nash.", ".viability.", "min_viability", ".winrate.", "top_share", "worst_matchup", ".spread", "exploitability")
STATUS = {
    "pass": ("✓", "pass", "In band, 95% interval included"),
    "edge": ("≈", "edge", "In band, but the 95% interval crosses a limit: more games would settle it"),
    "fail": ("✕", "fail", "Outside the band"),
    "missing": ("?", "fail", "No such metric was produced"),
}


def is_rate(name: str) -> bool:
    return any(w in name for w in RATE_WORDS)


def fmt(name: str, v: float | None) -> str:
    if v is None:
        return "–"
    if is_rate(name):
        return f"{100 * v:.1f}%"
    if abs(v) >= 100:
        return f"{v:.0f}"
    return f"{v:.2f}".rstrip("0").rstrip(".") if abs(v) >= 10 else f"{v:.3g}"


def band_text(name: str, lo: float | None, hi: float | None) -> str:
    if lo is None and hi is None:
        return "any"
    if lo is None:
        return f"≤ {fmt(name, hi)}"
    if hi is None:
        return f"≥ {fmt(name, lo)}"
    if lo == hi:
        return f"exactly {fmt(name, lo)}"
    return f"{fmt(name, lo)} – {fmt(name, hi)}"


CSS = """
:root{--bg:#f6f6f4;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--series:#257de0;--band:#d9e8fb;
--good:#0aac23;--goodink:#006c10;--warn:#fbb315;--warnink:#8a5a00;--crit:#dc3c3d;--critink:#b3261e;--mid:#efefef}
@media (prefers-color-scheme:dark){:root{--bg:#111;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;
--series:#338ced;--band:#1c3350;--goodink:#53c556;--warnink:#fbb315;--critink:#f0706f;--mid:#383838}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:28px;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:18px;margin:36px 0 12px}
h3{font-size:15px;margin:0 0 2px}.sub{color:var(--ink2);margin:0}
.card{background:var(--surface);border:1px solid var(--grid);border-radius:12px;padding:16px 18px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:20px}
.tile b{display:block;font-size:26px;font-variant-numeric:tabular-nums;line-height:1.2}
.tile span{color:var(--ink2);font-size:13px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{font-weight:500;color:var(--ink2);font-size:12.5px;text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid)}
td{padding:7px 8px;border-bottom:1px solid var(--grid);vertical-align:middle}
tr:last-child td{border-bottom:0}td.num,th.num{text-align:right}
code,.mono{font:13px ui-monospace,SFMono-Regular,Menlo,monospace}
.pill{display:inline-flex;align-items:center;gap:5px;font-size:12.5px;font-weight:600;white-space:nowrap}
.pill i{font-style:normal;display:inline-grid;place-items:center;width:18px;height:18px;border-radius:50%;color:#fff;font-size:11px}
.pass{color:var(--goodink)}.pass i{background:var(--good)}.edge{color:var(--warnink)}.edge i{background:var(--warn);color:#0b0b0b}
.fail{color:var(--critink)}.fail i{background:var(--crit)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}
svg{display:block;max-width:100%}svg text{fill:var(--ink2);font-size:11px}
.bar{fill:var(--series)}.bar:hover,.cell:hover{filter:brightness(1.15)}
.heat td{text-align:center;padding:0;border:2px solid var(--surface)}.heat .cell{padding:9px 4px;border-radius:4px;font-size:13px}
.heat th{text-align:center;border:0;font-size:12px;padding:6px 2px}.heat th.row{text-align:right;padding-right:8px;white-space:nowrap}
.legend{display:flex;align-items:center;gap:8px;color:var(--ink2);font-size:12px;margin-top:10px}
.ramp{width:160px;height:8px;border-radius:4px;background:linear-gradient(90deg,#dc3c3d,var(--mid),#2370cd)}
.tag{font-size:11.5px;border:1px solid var(--grid);border-radius:99px;padding:1px 8px;color:var(--ink2)}
.tag.dead{color:var(--critink);border-color:var(--crit)}
details{margin-top:28px;color:var(--ink2)}summary{cursor:pointer}footer{margin-top:40px;color:var(--ink2);font-size:13px}
.scroll{overflow-x:auto}
"""


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _heat(v: float) -> tuple[str, str]:
    """Background and ink for a win rate; red below 50%, gray at 50%, blue above."""
    mid, red, blue = (232, 232, 232), (220, 60, 61), (35, 112, 205)
    t = min(1.0, abs(v - 0.5) / 0.35)
    rgb = _mix(mid, blue if v >= 0.5 else red, t)
    lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return "#%02x%02x%02x" % rgb, "#0b0b0b" if lum > 150 else "#ffffff"


def _band_svg(row: dict[str, Any]) -> str:
    """Track with the allowed band, the 95% interval and the estimate."""
    if row["status"] == "missing":
        return ""
    lo, hi, v, cl, ch = row["low"], row["high"], row["value"], row["ci_low"], row["ci_high"]
    pts = [x for x in (lo, hi, v, cl, ch) if x is not None]
    a, b = min(pts), max(pts)
    pad = (b - a) * 0.18 or max(abs(b), 1.0) * 0.1
    a, b = a - pad, b + pad
    W, H = 240, 26

    def x(val: float) -> float:
        return 4 + (W - 8) * (val - a) / (b - a)

    x0 = x(lo) if lo is not None else 0
    x1 = x(hi) if hi is not None else W
    color = {"pass": "var(--good)", "edge": "var(--warn)", "fail": "var(--crit)"}[row["status"]]
    name = row["metric"]
    tip = f"{name}: {fmt(name, v)} (95% {fmt(name, cl)} to {fmt(name, ch)}); band {band_text(name, lo, hi)}"
    return (
        f'<svg width="{W}" height="{H}" role="img" aria-label="{escape(tip)}"><title>{escape(tip)}</title>'
        f'<line x1="0" x2="{W}" y1="13" y2="13" stroke="var(--grid)" stroke-width="2"/>'
        f'<rect x="{x0:.1f}" y="6" width="{max(x1 - x0, 2):.1f}" height="14" rx="4" fill="var(--band)"/>'
        f'<line x1="{x(cl):.1f}" x2="{x(ch):.1f}" y1="13" y2="13" stroke="{color}" stroke-width="2"/>'
        f'<circle cx="{x(v):.1f}" cy="13" r="5" fill="{color}" stroke="var(--surface)" stroke-width="2"/></svg>'
    )


def _hist_svg(h: dict[str, Any]) -> str:
    counts, lo, hi = h["counts"], h["lo"], h["hi"]
    W, H, base = 420, 150, 124
    n, top, total = len(counts), max(counts) or 1, sum(counts) or 1
    step = (W - 8) / n
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Distribution of {escape(h["metric"])}">',
             f'<line x1="4" x2="{W - 4}" y1="{base}" y2="{base}" stroke="var(--grid)"/>']
    for i, c in enumerate(counts):
        if not c:
            continue
        bh = max(2.0, (base - 10) * c / top)
        a, b = lo + (hi - lo) * i / n, lo + (hi - lo) * (i + 1) / n
        label = f"{(a + b) / 2:g}" if b - a == 1 else f"{a:.3g} to {b:.3g}"
        parts.append(
            f'<rect class="bar" x="{4 + i * step + 1:.1f}" y="{base - bh:.1f}" width="{max(step - 2, 1):.1f}" '
            f'height="{bh:.1f}" rx="2"><title>{escape(h["metric"])} {label}: {c} matches ({100 * c / total:.1f}%)</title></rect>')
    lo_label, hi_label = (lo + 0.5, hi - 0.5) if (hi - lo) / n == 1 else (lo, hi)
    parts.append(f'<text x="4" y="{H - 8}">{lo_label:.3g}</text>')
    parts.append(f'<text x="{W - 4}" y="{H - 8}" text-anchor="end">{hi_label:.3g}</text>')
    parts.append(f'<text x="{W / 2}" y="{H - 8}" text-anchor="middle">{escape(h["metric"])}</text></svg>')
    return "".join(parts)


def _share_svg(value: float, lo: float, hi: float, tip: str) -> str:
    W = 200
    return (
        f'<svg width="{W}" height="18" role="img" aria-label="{escape(tip)}"><title>{escape(tip)}</title>'
        f'<line x1="0" x2="{W}" y1="17" y2="17" stroke="var(--grid)"/>'
        f'<rect class="bar" x="0" y="3" width="{max(W * value, 1):.1f}" height="12" rx="3"/>'
        f'<line x1="{W * lo:.1f}" x2="{W * hi:.1f}" y1="9" y2="9" stroke="var(--ink)" stroke-width="1.5"/></svg>'
    )


def _pill(status: str) -> str:
    icon, cls, tip = STATUS[status]
    return f'<span class="pill {cls}" title="{escape(tip)}"><i>{icon}</i>{status}</span>'


def _bands_table(rows: list[dict[str, Any]]) -> str:
    out = ['<div class="card scroll"><table><tr><th>Status</th><th>Metric</th><th class="num">Measured</th>'
           '<th class="num">95% interval</th><th class="num">Band</th><th></th></tr>']
    for r in rows:
        n = r["metric"]
        if r["status"] == "missing":
            out.append(f'<tr><td>{_pill("missing")}</td><td><code>{escape(n)}</code></td><td colspan="4" class="sub">not produced by any scenario</td></tr>')
            continue
        out.append(
            f'<tr><td>{_pill(r["status"])}</td><td><code>{escape(n)}</code></td><td class="num"><b>{fmt(n, r["value"])}</b></td>'
            f'<td class="num">{fmt(n, r["ci_low"])} – {fmt(n, r["ci_high"])}</td>'
            f'<td class="num">{band_text(n, r["low"], r["high"])}</td><td>{_band_svg(r)}</td></tr>')
    out.append("</table></div>")
    return "".join(out)


def render(result: dict[str, Any], rows: list[dict[str, Any]], title: str, games_played: int,
           version: str, tuned: dict[str, Any] | None = None) -> str:
    d, metrics = result["detail"], result["metrics"]
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("pass", "edge", "fail", "missing")}
    bad = counts["fail"] + counts["missing"]
    verdict = ("No bands set" if not rows else "All bands hold" if not bad and not counts["edge"]
               else f"{bad} band{'s' if bad != 1 else ''} out of range" if bad
               else "In range, some too close to call")
    vcls = "" if not rows else "fail" if bad else "edge" if counts["edge"] else "pass"
    h = [f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>{escape(title)} · balance report</title><style>{CSS}</style><main>',
         f'<h1>{escape(title)}</h1><p class="sub">Balance report for <b>{escape(d["game"])}</b> · seed <code>{escape(str(d["seed"]))}</code></p>',
         '<div class="tiles">',
         f'<div class="card tile"><b class="{vcls}">{escape(verdict)}</b><span>{counts["pass"]} pass · {counts["edge"]} edge · {bad} fail</span></div>',
         f'<div class="card tile"><b>{games_played:,}</b><span>simulated matches</span></div>',
         ]
    if d["scenarios"]:
        h.append(f'<div class="card tile"><b>{len(d["scenarios"])}</b><span>scenario{"s" if len(d["scenarios"]) != 1 else ""}</span></div>')
    if d["meta"]:
        m = d["meta"]
        h.append(f'<div class="card tile"><b>{len(m["options"]) - len(m["dead"])} of {len(m["options"])}</b><span>options worth picking</span></div>')
    h.append("</div>")

    if rows:
        h.append("<h2>Bands</h2>" + _bands_table(rows))
        h.append('<p class="sub" style="margin-top:8px;font-size:13px">The shaded range is the band the designer set. '
                 'The dot is the measured value and the line through it is its 95% interval.</p>')

    if tuned:
        h.append("<h2>Tuning</h2><div class=\"card scroll\"><table><tr><th>Parameter</th><th class=\"num\">Before</th><th class=\"num\">After</th></tr>")
        for k in tuned["best"]:
            h.append(f'<tr><td><code>{escape(k)}</code></td><td class="num">{tuned["start"][k]}</td><td class="num"><b>{tuned["best"][k]}</b></td></tr>')
        h.append(f'</table></div><p class="sub" style="margin-top:8px;font-size:13px">{tuned["evaluations"]} settings tried; '
                 'the bands above are measured on seeds the search never saw.</p>')

    if d["scenarios"]:
        h.append('<h2>Scenarios</h2><div class="grid2">')
        for name, sc in d["scenarios"].items():
            h.append(f'<div class="card"><h3>{escape(name)}</h3><p class="sub" style="font-size:13px">'
                     f'{escape(" vs ".join(sc["agents"]))} · {sc["games"]:,} matches'
                     + (f' · {escape(sc["note"])}' if sc.get("note") else "") + "</p><table>")
            keys = [k for k in metrics if k.startswith(name + ".") and (k.endswith("win_rate") or k.endswith("draw_rate") or k.endswith(".mean"))]
            for k in keys:
                m = metrics[k]
                h.append(f'<tr><td><code>{escape(k[len(name) + 1:])}</code></td><td class="num"><b>{fmt(k, m["value"])}</b></td>'
                         f'<td class="num sub">{fmt(k, m["lo"])} – {fmt(k, m["hi"])}</td></tr>')
            h.append("</table>" + _hist_svg(sc["histogram"]) + "</div>")
        h.append("</div>")

    if d["meta"]:
        m = d["meta"]
        opts = m["options"]
        wide = ' style="grid-template-columns:1fr"' if len(opts) > 4 else ""
        h.append(f'<h2>Meta</h2><div class="grid2"{wide}><div class="card scroll"><h3>Matchups</h3>'
                 '<p class="sub" style="font-size:13px">Win rate of the row against the column.</p><table class="heat"><tr><th></th>')
        h += [f"<th>{escape(o)}</th>" for o in opts]
        h.append("</tr>")
        for a, oa in enumerate(opts):
            h.append(f'<tr><th class="row">{escape(oa)}</th>')
            for b, ob in enumerate(opts):
                v = m["matrix"][a][b]
                if a == b:
                    h.append('<td><div class="cell sub">–</div></td>')
                    continue
                bg, ink = _heat(v)
                h.append(f'<td><div class="cell" style="background:{bg};color:{ink}" '
                         f'title="{escape(oa)} beats {escape(ob)} in {100 * v:.1f}% of {m["games"][a][b]} matches">{100 * v:.0f}</div></td>')
            h.append("</tr>")
        h.append('</table><div class="legend"><span>loses</span><div class="ramp"></div><span>wins</span></div></div>')
        h.append('<div class="card scroll"><h3>What a field of good players brings</h3>'
                 '<p class="sub" style="font-size:13px">Share of each option at equilibrium; the thin line is the 5–95% range under sampling noise.</p>'
                 '<table><tr><th>Option</th><th></th><th class="num">Share</th><th class="num">Vs the field</th><th></th></tr>')
        for a in sorted(range(len(opts)), key=lambda i: -m["nash"][i]):
            o = opts[a]
            nm = metrics[f"meta.nash.{o}"]
            tip = f"{o}: {100 * nm['value']:.1f}% of the field (5–95%: {100 * nm['lo']:.1f}% to {100 * nm['hi']:.1f}%)"
            tag = '<span class="tag dead" title="Loses to the field by more than the margin">✕ dead</span>' if o in m["dead"] else '<span class="tag">viable</span>'
            h.append(f'<tr><td>{escape(o)}</td><td>{_share_svg(nm["value"], nm["lo"], nm["hi"], tip)}</td>'
                     f'<td class="num"><b>{100 * nm["value"]:.1f}%</b></td><td class="num">{100 * m["viability"][a]:.1f}%</td><td>{tag}</td></tr>')
        h.append("</table></div></div>")

    h.append("<details><summary>Parameters in effect</summary><div class=\"card scroll\" style=\"margin-top:10px\"><table>")
    h += [f'<tr><td><code>{escape(str(k))}</code></td><td class="num">{escape(str(v))}</td></tr>' for k, v in d["params"].items()]
    h.append("</table></div></details><details><summary>All metrics</summary><div class=\"card scroll\" style=\"margin-top:10px\"><table>"
             "<tr><th>Metric</th><th class=\"num\">Value</th><th class=\"num\">95% interval</th></tr>")
    for k, mm in metrics.items():
        h.append(f'<tr><td><code>{escape(k)}</code></td><td class="num">{fmt(k, mm["value"])}</td>'
                 f'<td class="num">{fmt(k, mm["lo"])} – {fmt(k, mm["hi"])}</td></tr>')
    h.append(f'</table></div></details><footer>Made with <a href="https://github.com/Egecan33/balance-anything" style="color:inherit">Balance-Anything</a> {escape(version)}. '
             'Same seed, same numbers.</footer></main></html>')
    return "".join(h)
