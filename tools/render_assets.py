"""Render the profile's SVG assets from one source.

    python tools/render_assets.py

Writes light and dark variants of the banner and every figure to assets/:
Fig. 0 system map, Fig. 1 ingestion pipeline, Fig. 2 retrieval path and
Fig. 3 identity path. Before writing anything it checks two things and exits
non-zero if either fails:

* every text colour meets WCAG AA contrast (4.5:1) on each GitHub page
  background the variant can appear on;
* every label fits inside its box, assuming a monospace advance of 0.6 em.

The style rules these drawings follow are documented in assets/README.md.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
REVISION = "2026.12"

THEMES = {
    "light": {"ink": "#1f2328", "muted": "#59636e", "hair": "#d1d9e0", "accent": "#c2410c"},
    "dark": {"ink": "#e6edf3", "muted": "#9198a1", "hair": "#3d444d", "accent": "#fb923c"},
}
# GitHub canvas colours: light; dark and dark dimmed.
PAGE_BACKGROUNDS = {"light": ("#ffffff",), "dark": ("#0d1117", "#212830")}
TEXT_TOKENS = ("ink", "muted", "accent")
MIN_TEXT_CONTRAST = 4.5

FONT = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
CHAR_WIDTH = 0.6  # advance width of one monospace glyph, in em

# name: (size px, weight, letter-spacing px, colour token)
TYPE = {
    "fig": (12, 600, 1.5, "accent"),
    "tag": (11, 400, 1.2, "muted"),
    "repo": (14, 600, 0, "ink"),
    "part": (13, 600, 0, "ink"),
    "body": (13, 400, 0, "muted"),
    "legend": (12, 400, 0, "muted"),
    "msg": (12, 400, 0, "muted"),
    "note": (13, 400, 0, "muted"),
    "balloon-n": (11, 600, 0, "accent"),
    "delta-n": (10, 600, 0, "accent"),
    "boundary-label": (11, 600, 1.2, "accent"),
    "b-sheet": (14, 600, 2, "accent"),
    "b-name": (64, 600, 2, "ink"),
    "b-role": (26, 400, 0, "ink"),
    "b-line": (17, 400, 0, "muted"),
    "b-cell-label": (10, 400, 1, "muted"),
    "b-cell-value": (13, 400, 0, "ink"),
}


class LayoutError(Exception):
    pass


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def text_width(text: str, style: str) -> float:
    size, _, tracking, _ = TYPE[style]
    return len(text) * (size * CHAR_WIDTH + tracking)


def check_fits(text: str, style: str, width: float) -> None:
    needed = text_width(text, style)
    if needed > width:
        raise LayoutError(f"{text!r} ({style}) needs {needed:.0f}px but only {width:.0f}px is available")


def stylesheet(theme: dict[str, str]) -> str:
    rules = [f"text{{font-family:{FONT}}}"]
    for name, (size, weight, tracking, token) in TYPE.items():
        rule = f".{name}{{font-size:{size}px;font-weight:{weight};fill:{theme[token]}"
        if tracking:
            rule += f";letter-spacing:{tracking}px"
        rules.append(rule + "}")
    t = theme
    rules += [
        f".frame{{fill:none;stroke:{t['hair']};stroke-width:1.5}}",
        f".node{{fill:none;stroke:{t['ink']};stroke-width:1.5}}",
        f".part-box{{fill:none;stroke:{t['hair']};stroke-width:1}}",
        f".rule{{fill:none;stroke:{t['hair']};stroke-width:1}}",
        f".edge{{fill:none;stroke:{t['muted']};stroke-width:1.5}}",
        f".arrow{{fill:{t['muted']}}}",
        ".dashed{stroke-dasharray:6 5}",
        f".boundary{{fill:none;stroke:{t['accent']};stroke-width:1.5;stroke-dasharray:1 6;stroke-linecap:round}}",
        f".balloon{{fill:none;stroke:{t['accent']};stroke-width:1.25}}",
        f".revision{{fill:none;stroke:{t['accent']};stroke-width:1.25;stroke-linejoin:round}}",
        f".proposed{{fill:none;stroke:{t['accent']};stroke-width:1.5;stroke-dasharray:6 5}}",
        f".arrow-accent{{fill:{t['accent']}}}",
        f".lifeline{{fill:none;stroke:{t['hair']};stroke-width:1}}",
        f".motif{{fill:none;stroke:{t['hair']};stroke-width:1;vector-effect:non-scaling-stroke}}",
        f".motif-boundary{{fill:none;stroke:{t['accent']};stroke-width:1.25;stroke-dasharray:1 4;"
        "stroke-linecap:round;vector-effect:non-scaling-stroke}",
    ]
    return "".join(rules)


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


class Canvas:
    """Collects SVG elements. In motif mode it keeps outlines only: no text,
    no arrowheads, no balloons, everything drawn as faint hairlines."""

    def __init__(self, motif: bool = False) -> None:
        self.motif = motif
        self.parts: list[str] = []

    def text(self, x: float, y: float, s: str, style: str, anchor: str | None = None) -> None:
        if self.motif:
            return
        anchor_attr = f' text-anchor="{anchor}"' if anchor else ""
        self.parts.append(f'<text x="{x:g}" y="{y:g}" class="{style}"{anchor_attr}>{escape(s)}</text>')

    def rect(self, box: Box, cls: str, dashed: bool = False) -> None:
        cls = "motif" if self.motif else cls + (" dashed" if dashed else "")
        self.parts.append(f'<rect x="{box.x:g}" y="{box.y:g}" width="{box.w:g}" height="{box.h:g}" class="{cls}"/>')

    def path(self, d: str, cls: str, dashed: bool = False, arrow: bool | str = False) -> None:
        """arrow: False, True (muted head) or "accent" (redline head)."""
        if self.motif:
            cls = "motif-boundary" if cls == "boundary" else "motif"
            arrow = False
        elif dashed:
            cls += " dashed"
        marker = ""
        if arrow:
            marker = f' marker-end="url(#{"arrow-accent" if arrow == "accent" else "arrow"})"'
        self.parts.append(f'<path d="{d}" class="{cls}"{marker}/>')

    def balloon(self, x: float, y: float, n: int) -> None:
        if self.motif:
            return
        self.parts.append(f'<circle cx="{x:g}" cy="{y:g}" r="9" class="balloon"/>')
        self.text(x, y + 4, str(n), "balloon-n", anchor="middle")

    def delta(self, x: float, y: float, n: int) -> None:
        """Revision triangle: ties a revision cloud to its entry in the revision note."""
        self.parts.append(f'<path d="M{x:g},{y - 9:g}L{x + 9:g},{y + 7:g}L{x - 9:g},{y + 7:g}Z" class="revision"/>')
        self.text(x, y + 4, str(n), "delta-n", anchor="middle")

    def cloud(self, box: Box, margin: float = 8, step: float = 14) -> None:
        """Revision cloud: a scalloped outline around a part of the drawing that a change affects."""
        x0, y0, x1, y1 = box.x - margin, box.y - margin, box.right + margin, box.bottom + margin
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        points = []
        for (ax, ay), (bx, by) in zip(corners, corners[1:]):
            n = max(1, round(math.hypot(bx - ax, by - ay) / step))
            points += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n)]
        points.append(points[0])
        r = step * 0.6
        arcs = "".join(f"A{r:.1f},{r:.1f} 0 0 1 {x:.1f},{y:.1f}" for x, y in points[1:])
        self.parts.append(f'<path d="M{points[0][0]:.1f},{points[0][1]:.1f}{arcs}Z" class="revision"/>')

    def svg(self) -> str:
        return "".join(self.parts)


def card(c: Canvas, x: float, y: float, w: float, tag: str, title: str, lines: list[str],
         next_lines: list[str] | None = None, dashed: bool = False, pad: float = 14) -> Box:
    """A repository node: type tag, repo name, facts on main, then planned work below a dashed rule."""
    next_lines = next_lines or []
    inner = w - 2 * pad
    check_fits(tag, "tag", inner)
    check_fits(title, "repo", inner)
    for line in lines + next_lines:
        check_fits(line, "body", inner)
    c.text(x + pad, y + 22, tag, "tag")
    c.text(x + pad, y + 42, title, "repo")
    yy = y + 42
    for line in lines:
        yy += 19
        c.text(x + pad, yy, line, "body")
    if next_lines:
        yy += 11
        c.path(f"M{x + pad:g},{yy:g}H{x + w - pad:g}", "rule", dashed=True)
        for line in next_lines:
            yy += 19
            c.text(x + pad, yy, line, "body")
    box = Box(x, y, w, yy - y + 14)
    c.rect(box, "node", dashed=dashed)
    return box


def part(c: Canvas, x: float, y: float, w: float, title: str, lines: list[str], pad: float = 12,
         cls: str = "part-box", dashed: bool = False) -> Box:
    """A component: inside the application node, or a stage in a process figure (cls="node")."""
    inner = w - 2 * pad
    check_fits(title, "part", inner)
    for line in lines:
        check_fits(line, "body", inner)
    c.text(x + pad, y + 22, title, "part")
    yy = y + 22
    for line in lines:
        yy += 19
        c.text(x + pad, yy, line, "body")
    box = Box(x, y, w, yy - y + 12)
    c.rect(box, cls, dashed=dashed)
    return box


IDS_PARTS = [
    ("Next.js 16 · React 19 · TS", ["role-based dashboard"]),
    ("FastAPI · SQLAlchemy · Alembic", ["JWT auth · roles · clearance"]),
    ("Celery ingestion · Redis", ["extract → classify → chunk → index"]),
    ("LangGraph supervisor", ["5 specialist agents", "state checkpointed in Postgres"]),
    ("Hybrid retrieval", ["pgvector + lexical · RRF · rerank"]),
    ("PostgreSQL 16 + pgvector", ["records · chunks · v1 views"]),
]
INGESTION, AGENTS, STORE = 2, 3, 5

MAP_W, MAP_H = 1000, 672


def draw_system_map(c: Canvas) -> None:
    """Fig. 0: how the repositories connect. Shared by the figure and the banner motif."""
    top = 84
    a_x, a_w = 20, 232            # libraries and research
    b_x, b_w = 316, 340           # the application
    p_x, p_w = b_x + 16, b_w - 32
    boundary_x = 696
    m_x, m_w = 736, 244           # MCP server and its clients

    # Application node with its components.
    c.text(b_x + 16, top + 22, "APPLICATION", "tag")
    c.text(b_x + 16, top + 42, "Intelligent-Document-Search", "repo")
    c.text(b_x + 16, top + 61, "multi-agent RAG document archive", "body")
    check_fits("multi-agent RAG document archive", "body", b_w - 32)
    y = top + 76
    parts = []
    for title, lines in IDS_PARTS:
        box = part(c, p_x, y, p_w, title, lines)
        parts.append(box)
        y = box.bottom + 10
    c.rect(Box(b_x, top, b_w, y - 10 + 16 - top), "node")
    ingestion, agents, store = parts[INGESTION], parts[AGENTS], parts[STORE]

    # Components that feed the application.
    depic = card(c, a_x, ingestion.y - 140, a_w, "LIBRARY", "DepicDocs",
                 ["table linearizer", "document segmenter · CLI", "LangChain · LlamaIndex"])
    classify = card(c, a_x, ingestion.bottom + 50, a_w, "ML RESEARCH", "doc_classifications",
                    ["TF-IDF · SetFit · BERTopic", "grouped 5-fold CV"])

    # MCP server across the trust boundary.
    mcp = card(c, m_x, 330, m_w, "MCP SERVER", "Document-Intelligence-MCP",
               ["MCP SDK · stdio + HTTP", "read-only Postgres pool", "tool contract snapshots",
                "layer rules enforced in CI"],
               next_lines=["next: retrieval tools", "next: token verification"])
    client = card(c, m_x, mcp.bottom + 44, m_w, "CLIENT", "Any MCP client", ["e.g. MCP Inspector"])

    # Edges, numbered to match the table under the figure in README.md.
    y1, y2 = ingestion.y + 18, ingestion.y + 36
    c.path(f"M{depic.right:g},{depic.cy:g}H282V{y1:g}H{p_x - 2:g}", "edge", arrow=True)
    c.balloon(268, (depic.cy + y1) / 2, 1)
    c.path(f"M{classify.right:g},{classify.cy:g}H300V{y2:g}H{p_x - 2:g}", "edge", arrow=True)
    c.balloon(286, (classify.cy + y2) / 2, 2)

    y3 = agents.cy
    c.path(f"M{p_x + p_w:g},{y3:g}H{m_x - 2:g}", "edge", dashed=True, arrow=True)
    c.balloon(676, y3 - 16, 3)

    y4 = mcp.bottom - 24
    c.path(f"M{m_x:g},{y4:g}H676V{store.cy:g}H{p_x + p_w + 2:g}", "edge", arrow=True)
    c.balloon(716, y4 - 16, 4)

    mid = m_x + m_w / 2
    c.path(f"M{mid:g},{client.y:g}V{mcp.bottom + 2:g}", "edge", arrow=True)

    # Trust boundary: the server reads through a read-only role, never with the orchestrator's rights.
    c.path(f"M{boundary_x},{top - 8}V{client.bottom:g}", "boundary")
    c.text(boundary_x, top - 14, "TRUST BOUNDARY", "boundary-label", anchor="middle")


def svg_document(width: int, height: int, theme: dict[str, str], title: str, desc: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">'
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>'
        f"<style>{stylesheet(theme)}</style>"
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0,1L9,5L0,9z" class="arrow"/></marker>'
        '<marker id="arrow-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0,1L9,5L0,9z" class="arrow-accent"/></marker></defs>'
        f"{body}</svg>\n"
    )


def render_system_map(theme: dict[str, str]) -> str:
    c = Canvas()
    c.text(20, 30, "FIG. 0 — SYSTEM MAP", "fig")

    # Legend, right-aligned with the drawing.
    items = [("on main", "edge", False), ("in progress", "edge", True), ("trust boundary", "boundary", False)]
    widths = [32 + text_width(label, "legend") for label, _, _ in items]
    x = MAP_W - 20 - sum(widths) - 24 * (len(items) - 1)
    for (label, cls, dashed), w in zip(items, widths):
        c.path(f"M{x:g},26H{x + 24:g}", cls, dashed=dashed)
        c.text(x + 32, 30, label, "legend")
        x += w + 24
    c.path(f"M20,46H{MAP_W - 20}", "rule")

    draw_system_map(c)
    c.text(MAP_W - 20, MAP_H - 12, f"patrick-john02 · fig. 0 · rev {REVISION}", "legend", anchor="end")
    desc = (
        "DepicDocs (1) and doc_classifications (2) feed the ingestion pipeline of Intelligent-Document-Search. "
        "Its LangGraph agents call Document-Intelligence-MCP across a trust boundary (3, in progress), "
        "and the MCP server reads PostgreSQL through read-only versioned views (4)."
    )
    return svg_document(MAP_W, MAP_H, theme, "System map: how my repositories connect", desc, c.svg())


BANNER_W, BANNER_H = 1200, 300


def render_banner(theme: dict[str, str]) -> str:
    c = Canvas()
    c.rect(Box(0.75, 0.75, BANNER_W - 1.5, BANNER_H - 1.5), "frame")
    for x in range(150, BANNER_W, 150):  # zone ticks, as on a drawing border
        c.path(f"M{x},1V9M{x},{BANNER_H - 1}V{BANNER_H - 9}", "rule")
    for y in (100, 200):
        c.path(f"M1,{y}H9M{BANNER_W - 1},{y}H{BANNER_W - 9}", "rule")

    lines = [
        (64, 86, "SHEET 01 · DOCUMENT INTELLIGENCE", "b-sheet"),
        (60, 160, "JOHN PATRICK", "b-name"),
        (64, 206, "Full-stack & AI engineer", "b-role"),
        (64, 242, "OCR → classification → hybrid retrieval → agents", "b-line"),
    ]
    for x, y, s, style in lines:
        check_fits(s, style, 840 - x)  # keep clear of the motif
        c.text(x, y, s, style)

    motif = Canvas(motif=True)
    draw_system_map(motif)
    scale = 0.28
    c.parts.append(f'<g transform="translate(860 22) scale({scale})">{motif.svg()}</g>')

    # Title block.
    cells = [("DRAWING", "patrick-john02", 150), ("SHEET", "01 / 01", 90), ("REVISION", REVISION, 110)]
    x, y, h = 810, 230, 48
    for label, value, w in cells:
        check_fits(label, "b-cell-label", w - 16)
        check_fits(value, "b-cell-value", w - 16)
        c.rect(Box(x, y, w, h), "frame")
        c.text(x + 8, y + 17, label, "b-cell-label")
        c.text(x + 8, y + 38, value, "b-cell-value")
        x += w

    desc = "John Patrick. Full-stack and AI engineer working on document intelligence: OCR, classification, hybrid retrieval and agents."
    return svg_document(BANNER_W, BANNER_H, theme, "John Patrick, full-stack and AI engineer", desc, c.svg())


FIG_W = 560  # case-study figures are drawn narrow so they stay legible on phones


def figure_frame(c: Canvas, height: int, number: int, title: str) -> None:
    label = f"FIG. {number} — {title}"
    check_fits(label, "fig", FIG_W - 40)
    c.text(20, 30, label, "fig")
    c.path(f"M20,46H{FIG_W - 20}", "rule")
    c.text(FIG_W - 20, height - 12, f"patrick-john02 · fig. {number} · rev {REVISION}", "legend", anchor="end")


# Fig. 1. The Celery chain in Intelligent-Document-Search rag/pipeline.py, as it runs on main.
INGESTION_STAGES = [
    ("upload", ["14 file types via the API", "Celery queues: default, ocr"]),
    ("extract", ["Kreuzberg · AnyDoc · PDF parsers", "RapidOCR fallback for scans"]),
    ("classify", ["tiered ensemble: rules · TF-IDF ·", "embeddings · SetFit · transformer"]),
    ("chunk", ["parent / child chunks", "tables linearized by DepicDocs"]),
    ("embed + index", ["pgvector embeddings", "+ full-text and trigram indexes"]),
    ("archive review", ["archiving agent proposes changes", "for human review"]),
]
FIG1_H = 536


def render_ingestion(theme: dict[str, str]) -> str:
    c = Canvas()
    figure_frame(c, FIG1_H, 1, "INGESTION PIPELINE")
    x, w, h, pitch, notes_x = 56, 180, 40, 64, 276
    stages: list[Box] = []
    for i, (title, notes) in enumerate(INGESTION_STAGES):
        box = Box(x, 72 + i * pitch, w, h)
        check_fits(title, "part", w - 28)
        c.rect(box, "node")
        c.text(x + 14, box.y + 25, title, "part")
        for j, note in enumerate(notes):
            check_fits(note, "note", FIG_W - 20 - notes_x)
            c.text(notes_x, box.y + 16 + 18 * j, note, "note")
        if stages:
            c.path(f"M{stages[-1].cx:g},{stages[-1].bottom:g}V{box.y - 2:g}", "edge", arrow=True)
        stages.append(box)
    extract, classify, chunk = stages[1], stages[2], stages[3]

    # Revision 1, ADR-001 (proposed): classify leaves the critical path.
    c.cloud(classify)
    c.delta(classify.right + 23, classify.cy, 1)
    c.path(f"M{extract.x:g},{extract.cy:g}H30V{chunk.cy:g}H{chunk.x - 2:g}", "proposed", arrow="accent")

    note_y = stages[-1].bottom + 40
    c.path(f"M20,{note_y - 24}H{FIG_W - 20}", "rule")
    c.delta(30, note_y - 4, 1)
    for j, line in enumerate(["ADR-001, proposed: take classify off the critical path.",
                              "Documents become searchable sooner; classify on request."]):
        check_fits(line, "note", FIG_W - 20 - 48)
        c.text(48, note_y + 18 * j, line, "note")
    desc = ("Upload, extract with OCR fallback, classify, chunk, embed and index, archive review. "
            "A revision cloud marks the classify stage: ADR-001 proposes moving it off the critical path.")
    return svg_document(FIG_W, FIG1_H, theme, "Fig. 1: ingestion pipeline", desc, c.svg())


# Fig. 2. search_documents in Intelligent-Document-Search tools/documents/search.py.
# Set this only from a published evaluation run; until then the figure says "not yet measured".
RETRIEVAL_RESULT: str | None = None  # e.g. "recall@5 0.84 · MRR 0.71"
FIG2_H = 600


def render_retrieval(theme: dict[str, str]) -> str:
    c = Canvas()
    figure_frame(c, FIG2_H, 2, "RETRIEVAL PATH")
    authorize = part(c, 150, 72, 260, "authorize", ["clearance → allowed versions"], cls="node")
    boundary_y = authorize.bottom + 22
    dense = part(c, 40, boundary_y + 23, 230, "dense", ["pgvector · top 20"], cls="node")
    lexical = part(c, 290, boundary_y + 23, 230, "lexical", ["FTS + trigram · top 20"], cls="node")
    fuse = part(c, 150, dense.bottom + 40, 260, "fuse", ["reciprocal rank fusion, k = 60"], cls="node")
    rerank = part(c, 150, fuse.bottom + 26, 260, "rerank", ["20 candidates → top 5"], cls="node")
    cite = part(c, 150, rerank.bottom + 26, 260, "cited chunks", ["optional parent context"], cls="node")

    split_y, merge_y = boundary_y + 11, dense.bottom + 20
    c.path(f"M{authorize.cx:g},{authorize.bottom:g}V{split_y:g}H{dense.cx:g}V{dense.y - 2:g}", "edge", arrow=True)
    c.path(f"M{authorize.cx:g},{split_y:g}H{lexical.cx:g}V{lexical.y - 2:g}", "edge", arrow=True)
    c.path(f"M{dense.cx:g},{dense.bottom:g}V{merge_y:g}H{fuse.cx:g}V{fuse.y - 2:g}", "edge", arrow=True)
    c.path(f"M{lexical.cx:g},{lexical.bottom:g}V{merge_y:g}H{fuse.cx:g}", "edge")
    c.path(f"M{fuse.cx:g},{fuse.bottom:g}V{rerank.y - 2:g}", "edge", arrow=True)
    c.path(f"M{rerank.cx:g},{rerank.bottom:g}V{cite.y - 2:g}", "edge", arrow=True)

    # Authorization happens before retrieval: nothing below this line can see other users' documents.
    c.path(f"M20,{boundary_y:g}H{FIG_W - 20}", "boundary")
    c.text(FIG_W - 20, boundary_y - 8, "TRUST BOUNDARY", "boundary-label", anchor="end")

    measured = RETRIEVAL_RESULT or "recall@5 · MRR: not yet measured"
    part(c, 120, cite.bottom + 36, 320, "evaluation", [measured], cls="node", dashed=RETRIEVAL_RESULT is None)
    desc = ("Clearance is resolved to allowed document versions before retrieval. Dense pgvector search and "
            "PostgreSQL full-text plus trigram search each return 20 candidates, fused with reciprocal rank "
            f"fusion (k = 60) and reranked to the top 5 cited chunks. Evaluation: {measured}.")
    return svg_document(FIG_W, FIG2_H, theme, "Fig. 2: retrieval path", desc, c.svg())


# Fig. 3. ADR-0003 as built so far: IDS tools/mcp_client.py signs the token on main;
# the MCP side (verification, scoped reads) is in progress, so those steps are dashed.
LIFELINES = [("LLM agent", "LangGraph", 62), ("IDS", "orchestrator", 192),
             ("MCP server", "tool host", 384), ("Postgres", "v1 views", 500)]
FIG3_H = 500


def render_identity(theme: dict[str, str]) -> str:
    c = Canvas()
    figure_frame(c, FIG3_H, 3, "IDENTITY PATH")
    head_y, head_h, bottom = 60, 46, 448
    llm, ids, mcp, pg = (x for *_, x in LIFELINES)
    notes = [  # (lifeline x, top y, width, lines, in progress)
        (llm, 128, 100, ["args only", "no identity"], False),
        (ids, 128, 132, ["user signed in:", "role · clearance"], False),
        (ids, 220, 132, ["signs RS256 JWT", "5-minute expiry"], False),
        (mcp, 304, 180, ["verify signature,", "iss · aud · exp · scope"], True),
    ]
    note_h = 42

    for title, sub, x in LIFELINES:
        check_fits(title, "part", 108 - 16)
        check_fits(sub, "msg", 108 - 16)
        c.rect(Box(x - 54, head_y, 108, head_h), "node")
        c.text(x, head_y + 20, title, "part", anchor="middle")
        c.text(x, head_y + 37, sub, "msg", anchor="middle")
        # Lifeline, broken where a note sits on it so the line never runs through text.
        y = head_y + head_h
        for top in sorted(t for nx, t, *_ in notes if nx == x):
            c.path(f"M{x},{y:g}V{top}", "lifeline")
            y = top + note_h
        c.path(f"M{x},{y:g}V{bottom}", "lifeline")

    for x, top, w, lines, dashed in notes:
        for line in lines:
            check_fits(line, "msg", w - 12)
        # In-progress notes get the stronger muted stroke so the dash stays visible on dark backgrounds.
        c.rect(Box(x - w / 2, top, w, note_h), "edge" if dashed else "part-box", dashed=dashed)
        for j, line in enumerate(lines):
            c.text(x, top + 17 + 16 * j, line, "msg", anchor="middle")

    def message(y: float, x1: float, x2: float, labels: list[tuple[float, str]], dashed: bool) -> None:
        end = x2 - 2 if x2 > x1 else x2 + 2
        c.path(f"M{x1},{y}H{end}", "edge", dashed=dashed, arrow=True)
        for cx, label in labels:
            c.text(cx, y - 7, label, "msg", anchor="middle")

    boundary_x = 280
    right_of_boundary = (boundary_x + mcp) / 2
    message(200, llm, ids, [((llm + ids) / 2, "tool call {query}")], dashed=False)
    message(284, ids, mcp, [((ids + boundary_x) / 2, "tool call"), (right_of_boundary, "+ bearer JWT")], dashed=True)
    message(376, mcp, pg, [((mcp + pg) / 2, "scoped SELECT")], dashed=True)
    message(414, mcp, ids, [(right_of_boundary, "cited chunks")], dashed=True)

    c.path(f"M{boundary_x},{head_y - 6}V{bottom + 4}", "boundary")
    c.text(boundary_x, bottom + 22, "TRUST BOUNDARY", "boundary-label", anchor="middle")
    desc = ("The LLM chooses only query arguments and never handles identity. IDS signs a five-minute RS256 token "
            "and attaches it as a bearer token on the MCP call. In progress: the MCP server verifies issuer, "
            "audience, expiry and scope, then reads only the versions the token allows.")
    return svg_document(FIG_W, FIG3_H, theme, "Fig. 3: identity path", desc, c.svg())


def check_contrast() -> list[str]:
    failures = []
    for name, theme in THEMES.items():
        for background in PAGE_BACKGROUNDS[name]:
            for token in TEXT_TOKENS:
                ratio = contrast(theme[token], background)
                status = "ok" if ratio >= MIN_TEXT_CONTRAST else "FAIL"
                print(f"  {name:5} {token:6} {theme[token]} on {background}: {ratio:5.2f}:1 {status}")
                if ratio < MIN_TEXT_CONTRAST:
                    failures.append(f"{name}/{token} on {background}")
    return failures


def main() -> int:
    print("Text contrast (WCAG AA needs 4.5:1):")
    failures = check_contrast()
    if failures:
        print("Contrast check failed: " + ", ".join(failures), file=sys.stderr)
        return 1
    renderers: dict[str, Callable[[dict[str, str]], str]] = {
        "banner": render_banner,
        "system-map": render_system_map,
        "fig-1-ingestion": render_ingestion,
        "fig-2-retrieval": render_retrieval,
        "fig-3-identity": render_identity,
    }
    try:
        outputs = {}
        for name, theme in THEMES.items():
            for stem, render in renderers.items():
                outputs[f"{stem}-{name}.svg"] = render(theme)
    except LayoutError as error:
        print(f"Layout check failed: {error}", file=sys.stderr)
        return 1
    OUT.mkdir(exist_ok=True)
    for filename, content in outputs.items():
        path = OUT / filename
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)} ({len(content.encode('utf-8')) / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
