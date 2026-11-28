#!/usr/bin/env python3
"""
Casegoods CAD Mono — Bespoke Squircle-Architectural Monospace Typeface Generator
Designed exclusively as the technical & structural companion to Casegoods Sans
for Casegoods Omaha (casegoodsomaha.com).

Aesthetic DNA:
  - Strict fixed-pitch 600-unit architectural grid (echoing the Modular Mortise Wall)
  - Squircle / rounded-rectangle bowls mirroring the CG monogram & 9px CAD UI radius
  - Crisp 90° mortise crossbar on 'G', horizontal mortise ear on 'g', architectural flat terminals
  - Unambiguous engineering disambiguation: slashed squircle '0', flagged '1', serifed 'I' & 'l'
  - Architectural rounded-square dots on i, j, punctuation & bullets
  - Full Rhino CAD symbol & fraction set (¼ ½ ¾ ⅛ ⅜ ⅝ ⅞, ′ ″, °, ±, ×, ÷, Ø, → ← ↑ ↓, U+E000 CG Mark)

Outputs 3 harmonized weights (Regular 400, Medium 500, Bold 700)
in .otf (CFF cubic), .ttf (TrueType quadratic), and .woff2 (Brotli webfont).
"""

import math
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

# ==============================================================================
# 1. GLOBAL METRICS & MONOSPACE WEIGHT CONFIGURATION
# ==============================================================================

UPM = 1000
ADV = 600       # Strict fixed-pitch monospace cell width
CAP = 700       # Matches Casegoods Sans cap height for seamless inline pairing
XHT = 514       # Slightly taller x-height for crisp small-size CAD/UI clarity
ASC = 750
DESC = -220
OS = 8          # Tighter architectural overshoot for flat-crowned squircle bowls

HHEA_ASC = 820
HHEA_DESC = -250
HHEA_LINEGAP = 0


@dataclass(frozen=True)
class MonoWeightSpec:
    name: str
    ps_suffix: str
    weight_class: int
    sw: float       # Vertical stem width
    sh: float       # Horizontal stroke thickness (subtle optical compensation)
    r_cap: float    # Squircle corner radius for uppercase bowls
    r_xht: float    # Squircle corner radius for lowercase bowls
    kappa: float    # Corner Bezier tension (0.60 = crisp architectural squircle)


WEIGHTS: List[MonoWeightSpec] = [
    MonoWeightSpec("Regular", "Regular", 400, sw=56.0,  sh=52.0, r_cap=148.0, r_xht=116.0, kappa=0.60),
    MonoWeightSpec("Medium",  "Medium",  500, sw=78.0,  sh=72.0, r_cap=150.0, r_xht=118.0, kappa=0.60),
    MonoWeightSpec("Bold",    "Bold",    700, sw=106.0, sh=96.0, r_cap=154.0, r_xht=120.0, kappa=0.60),
]


# ==============================================================================
# 2. ROBUST WINDING-SAFE BOOLEAN & SQUIRCLE GEOMETRY ENGINE
# ==============================================================================

def _ensure_winding(p: pathops.Path, clockwise: bool = False) -> pathops.Path:
    """Normalize any input path under the Non-Zero Winding Rule (FillType.WINDING).

    clockwise=False -> CFF/PostScript convention (outer CCW +, hole CW -, island CCW +)
    clockwise=True  -> TrueType convention (outer CW -, hole CCW +, island CW -)
    """
    out = pathops.Path()
    out.fillType = pathops.FillType.WINDING
    p.draw(out.getPen())
    res = pathops.simplify(out, fix_winding=True, clockwise=clockwise)
    res.fillType = pathops.FillType.WINDING
    return res


def p_union(paths: Sequence[pathops.Path]) -> pathops.Path:
    valid = [_ensure_winding(p) for p in paths if p is not None]
    if not valid:
        empty = pathops.Path()
        empty.fillType = pathops.FillType.WINDING
        return empty
    acc = valid[0]
    for nxt in valid[1:]:
        acc = pathops.op(acc, nxt, pathops.PathOp.UNION, fix_winding=True)
        acc = _ensure_winding(acc)
    return acc


def p_diff(base: pathops.Path, cut: pathops.Path) -> pathops.Path:
    res = pathops.op(_ensure_winding(base), _ensure_winding(cut), pathops.PathOp.DIFFERENCE, fix_winding=True)
    return _ensure_winding(res)


def p_intersect(a: pathops.Path, b: pathops.Path) -> pathops.Path:
    res = pathops.op(_ensure_winding(a), _ensure_winding(b), pathops.PathOp.INTERSECTION, fix_winding=True)
    return _ensure_winding(res)


def p_translate(p: pathops.Path, dx: float, dy: float) -> pathops.Path:
    out = pathops.Path()
    out.fillType = pathops.FillType.WINDING
    pen = out.getPen()
    for verb, pts in p:
        if verb == pathops.PathVerb.MOVE:
            pen.moveTo((pts[0][0] + dx, pts[0][1] + dy))
        elif verb == pathops.PathVerb.LINE:
            pen.lineTo((pts[0][0] + dx, pts[0][1] + dy))
        elif verb == pathops.PathVerb.CUBIC:
            pen.curveTo(
                (pts[0][0] + dx, pts[0][1] + dy),
                (pts[1][0] + dx, pts[1][1] + dy),
                (pts[2][0] + dx, pts[2][1] + dy),
            )
        elif verb == pathops.PathVerb.QUAD:
            pen.qCurveTo(*((pt[0] + dx, pt[1] + dy) for pt in pts))
        elif verb == pathops.PathVerb.CLOSE:
            pen.closePath()
    return out


def p_scale(p: pathops.Path, sx: float, sy: float, cx: float = 0.0, cy: float = 0.0) -> pathops.Path:
    out = pathops.Path()
    out.fillType = pathops.FillType.WINDING
    pen = out.getPen()
    def tf(pt):
        return (cx + (pt[0] - cx) * sx, cy + (pt[1] - cy) * sy)
    for verb, pts in p:
        if verb == pathops.PathVerb.MOVE:
            pen.moveTo(tf(pts[0]))
        elif verb == pathops.PathVerb.LINE:
            pen.lineTo(tf(pts[0]))
        elif verb == pathops.PathVerb.CUBIC:
            pen.curveTo(tf(pts[0]), tf(pts[1]), tf(pts[2]))
        elif verb == pathops.PathVerb.QUAD:
            pen.qCurveTo(*(tf(pt) for pt in pts))
        elif verb == pathops.PathVerb.CLOSE:
            pen.closePath()
    return _ensure_winding(out)


def p_rotate(p: pathops.Path, deg: float, cx: float = 0.0, cy: float = 0.0) -> pathops.Path:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    def tf(pt):
        x, y = pt[0] - cx, pt[1] - cy
        return (cx + x * c - y * s, cy + x * s + y * c)
    out = pathops.Path()
    out.fillType = pathops.FillType.WINDING
    pen = out.getPen()
    for verb, pts in p:
        if verb == pathops.PathVerb.MOVE:
            pen.moveTo(tf(pts[0]))
        elif verb == pathops.PathVerb.LINE:
            pen.lineTo(tf(pts[0]))
        elif verb == pathops.PathVerb.CUBIC:
            pen.curveTo(tf(pts[0]), tf(pts[1]), tf(pts[2]))
        elif verb == pathops.PathVerb.QUAD:
            pen.qCurveTo(*(tf(pt) for pt in pts))
        elif verb == pathops.PathVerb.CLOSE:
            pen.closePath()
    return _ensure_winding(out)


def p_bounds(p: pathops.Path) -> Tuple[float, float, float, float]:
    b = p.bounds
    return b if b is not None else (0.0, 0.0, 0.0, 0.0)


def rect(x0: float, y0: float, x1: float, y1: float) -> pathops.Path:
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo((x0, y0))
    pen.lineTo((x0, y1))
    pen.lineTo((x1, y1))
    pen.lineTo((x1, y0))
    pen.closePath()
    return _ensure_winding(p)


def poly(points: Sequence[Tuple[float, float]]) -> pathops.Path:
    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo(points[0])
    for pt in points[1:]:
        pen.lineTo(pt)
    pen.closePath()
    return _ensure_winding(p)


def round_rect(
    x0: float, y0: float, x1: float, y1: float,
    r_tl: float, r_tr: Optional[float] = None,
    r_br: Optional[float] = None, r_bl: Optional[float] = None,
    kappa: float = 0.60,
) -> pathops.Path:
    """Architectural squircle rounded rectangle with per-corner radius control under Non-Zero Winding Rule."""
    if r_tr is None: r_tr = r_tl
    if r_br is None: r_br = r_tl
    if r_bl is None: r_bl = r_tl
    mw = (x1 - x0) * 0.5
    mh = (y1 - y0) * 0.5
    r_tl = max(0.0, min(r_tl, mw, mh))
    r_tr = max(0.0, min(r_tr, mw, mh))
    r_br = max(0.0, min(r_br, mw, mh))
    r_bl = max(0.0, min(r_bl, mw, mh))

    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo((x0 + r_tl, y1))
    pen.lineTo((x1 - r_tr, y1))
    if r_tr > 0.5:
        k = r_tr * (1.0 - kappa)
        pen.curveTo((x1 - k, y1), (x1, y1 - k), (x1, y1 - r_tr))
    pen.lineTo((x1, y0 + r_br))
    if r_br > 0.5:
        k = r_br * (1.0 - kappa)
        pen.curveTo((x1, y0 + k), (x1 - k, y0), (x1 - r_br, y0))
    pen.lineTo((x0 + r_bl, y0))
    if r_bl > 0.5:
        k = r_bl * (1.0 - kappa)
        pen.curveTo((x0 + k, y0), (x0, y0 + k), (x0, y0 + r_bl))
    pen.lineTo((x0, y1 - r_tl))
    if r_tl > 0.5:
        k = r_tl * (1.0 - kappa)
        pen.curveTo((x0, y1 - k), (x0 + k, y1), (x0 + r_tl, y1))
    pen.closePath()
    return _ensure_winding(p)


def squircle_ring(
    x0: float, y0: float, x1: float, y1: float,
    sw: float, sh: float,
    r_tl: float, r_tr: Optional[float] = None,
    r_br: Optional[float] = None, r_bl: Optional[float] = None,
    kappa: float = 0.60,
) -> pathops.Path:
    """Hollow architectural squircle ring with proportional inner corner radii."""
    if r_tr is None: r_tr = r_tl
    if r_br is None: r_br = r_tl
    if r_bl is None: r_bl = r_tl
    outer = round_rect(x0, y0, x1, y1, r_tl, r_tr, r_br, r_bl, kappa=kappa)
    avg_s = (sw + sh) * 0.5
    ir_tl = max(6.0, r_tl - avg_s * 0.88) if r_tl > 0.5 else 0.0
    ir_tr = max(6.0, r_tr - avg_s * 0.88) if r_tr > 0.5 else 0.0
    ir_br = max(6.0, r_br - avg_s * 0.88) if r_br > 0.5 else 0.0
    ir_bl = max(6.0, r_bl - avg_s * 0.88) if r_bl > 0.5 else 0.0
    inner = round_rect(x0 + sw, y0 + sh, x1 - sw, y1 - sh, ir_tl, ir_tr, ir_br, ir_bl, kappa=max(0.55, kappa - 0.02))
    return p_diff(outer, inner)


def dot_box(cx: float, cy: float, size: float) -> pathops.Path:
    """Casegoods architectural rounded-square dot (echoing 9px CAD cards & Mortise Wall slots)."""
    h = size * 0.5
    return round_rect(cx - h, cy - h, cx + h, cy + h, r_tl=size * 0.30, kappa=0.60)


def diag_bar(
    x0: float, y0: float, x1: float, y1: float,
    width: float,
    mode: str = "horiz",
    clip_y0: Optional[float] = None,
    clip_y1: Optional[float] = None,
    clip_x0: Optional[float] = None,
    clip_x1: Optional[float] = None,
) -> pathops.Path:
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return rect(x0, y0, x0 + width, y0 + width)
    if mode == "horiz":
        hw = width * 0.5
        bar = poly([(x0 - hw, y0), (x0 + hw, y0), (x1 + hw, y1), (x1 - hw, y1)])
    else:
        nx, ny = -dy / length, dx / length
        ux, uy = dx / length, dy / length
        hw = width * 0.5
        ext = width * 1.4 if any(v is not None for v in (clip_y0, clip_y1, clip_x0, clip_x1)) else 0.0
        ax0, ay0 = x0 - ux * ext, y0 - uy * ext
        ax1, ay1 = x1 + ux * ext, y1 + uy * ext
        bar = poly([
            (ax0 + nx * hw, ay0 + ny * hw),
            (ax0 - nx * hw, ay0 - ny * hw),
            (ax1 - nx * hw, ay1 - ny * hw),
            (ax1 + nx * hw, ay1 + ny * hw),
        ])
    if any(v is not None for v in (clip_y0, clip_y1, clip_x0, clip_x1)):
        cx0 = -2000.0 if clip_x0 is None else clip_x0
        cx1 = 3000.0 if clip_x1 is None else clip_x1
        cy0 = -2000.0 if clip_y0 is None else clip_y0
        cy1 = 3000.0 if clip_y1 is None else clip_y1
        bar = p_intersect(bar, rect(cx0, cy0, cx1, cy1))
    return bar


def eval_cubic(p0, p1, p2, p3, t: float) -> Tuple[float, float]:
    mt = 1.0 - t
    mt2, t2 = mt * mt, t * t
    return (
        mt2 * mt * p0[0] + 3 * mt2 * t * p1[0] + 3 * mt * t2 * p2[0] + t2 * t * p3[0],
        mt2 * mt * p0[1] + 3 * mt2 * t * p1[1] + 3 * mt * t2 * p2[1] + t2 * t * p3[1],
    )


def eval_cubic_deriv(p0, p1, p2, p3, t: float) -> Tuple[float, float]:
    mt = 1.0 - t
    return (
        3 * mt * mt * (p1[0] - p0[0]) + 6 * mt * t * (p2[0] - p1[0]) + 3 * t * t * (p3[0] - p2[0]),
        3 * mt * mt * (p1[1] - p0[1]) + 6 * mt * t * (p2[1] - p1[1]) + 3 * t * t * (p3[1] - p2[1]),
    )


def elliptical_offset(nx: float, ny: float, hx: float, hy: float) -> Tuple[float, float]:
    d = math.hypot(hx * nx, hy * ny)
    return ((hx * hx * nx) / d, (hy * hy * ny) / d) if d > 1e-9 else (0.0, 0.0)


def unit(dx: float, dy: float) -> Tuple[float, float]:
    l = math.hypot(dx, dy)
    return (dx / l, dy / l) if l > 1e-9 else (1.0, 0.0)


def cubic_from_pts_tans(p0, t0, p1, t1, s0: float, s1: float):
    return (
        p0,
        (p0[0] + t0[0] * s0, p0[1] + t0[1] * s0),
        (p1[0] - t1[0] * s1, p1[1] - t1[1] * s1),
        p1,
    )


def stroke_cubic_chain(segments, sw_x: float, sw_y: float, subdivs: int = 10) -> pathops.Path:
    hx, hy = sw_x * 0.5, sw_y * 0.5
    left_pts, right_pts, base_tans = [], [], []
    for s_idx, seg in enumerate(segments):
        start_i = 0 if s_idx == 0 else 1
        for i in range(start_i, subdivs + 1):
            t = i / subdivs
            pt = eval_cubic(*seg, t)
            d = eval_cubic_deriv(*seg, t)
            dl = math.hypot(d[0], d[1])
            if dl < 1e-6:
                t2 = min(1.0, t + 1e-4) if t < 0.5 else max(0.0, t - 1e-4)
                d = eval_cubic_deriv(*seg, t2)
                dl = max(1e-6, math.hypot(d[0], d[1]))
            tx, ty = d[0] / dl, d[1] / dl
            ox, oy = elliptical_offset(-ty, tx, hx, hy)
            left_pts.append((pt[0] + ox, pt[1] + oy))
            right_pts.append((pt[0] - ox, pt[1] - oy))
            base_tans.append((tx, ty))

    def refine_tans(pts):
        out = []
        n = len(pts)
        for i in range(n):
            if i == 0:
                out.append(base_tans[0])
            elif i == n - 1:
                out.append(base_tans[-1])
            else:
                dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
                l = math.hypot(dx, dy)
                out.append((dx / l, dy / l) if l > 1e-6 else base_tans[i])
        return out

    lt, rt = refine_tans(left_pts), refine_tans(right_pts)

    def emit(pen, pts, tans, rev=False):
        idxs = list(range(len(pts)))
        if rev:
            idxs.reverse()
        for k in range(len(idxs) - 1):
            i0, i1 = idxs[k], idxs[k + 1]
            p0, p1 = pts[i0], pts[i1]
            t0 = (-tans[i0][0], -tans[i0][1]) if rev else tans[i0]
            t1 = (-tans[i1][0], -tans[i1][1]) if rev else tans[i1]
            h = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / 3.0
            pen.curveTo((p0[0] + t0[0] * h, p0[1] + t0[1] * h), (p1[0] - t1[0] * h, p1[1] - t1[1] * h), p1)

    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo(left_pts[0])
    emit(pen, left_pts, lt, False)
    pen.lineTo(right_pts[-1])
    emit(pen, right_pts, rt, True)
    pen.closePath()
    return _ensure_winding(p)


def center_in_cell(p: Optional[pathops.Path], bias_x: float = 0.0) -> Optional[pathops.Path]:
    """Center glyph strictly inside the 600-unit monospace architectural cell."""
    if p is None:
        return None
    x0, _, x1, _ = p_bounds(p)
    dx = (ADV - (x1 - x0)) * 0.5 - x0 + bias_x
    return p_translate(p, dx, 0.0)


# ==============================================================================
# 3. COMPLETE MONOSPACE GLYPH LIBRARY (181 GLYPHS, FIXED 600 UPM)
# ==============================================================================

def build_mono_glyphs(w: MonoWeightSpec) -> Dict[str, Optional[pathops.Path]]:
    sw = w.sw
    sh = w.sh
    K = w.kappa
    rc = w.r_cap
    rx = w.r_xht

    # Standard body box inside the 600-unit cell: x in [72..528] => width 456 (generous architectural rhythm!)
    BW = 456.0
    # Slightly wider box for wide multi-stem letters (M, W, m, w)
    WW = 496.0
    # Optical stem thinning on 3-stem / 4-diagonal mono glyphs so visual density stays uniform
    sw_m = sw * 0.88
    sh_m = sh * 0.90

    glyphs: Dict[str, Optional[pathops.Path]] = {}

    # .notdef & space
    glyphs[".notdef"] = center_in_cell(squircle_ring(0, 0, BW, CAP, sw, sh, r_tl=72, kappa=K))
    glyphs["space"] = None

    # ------------------------------------------------------------------
    # UPPERCASE A - Z (Squircle-Architectural Precision)
    # ------------------------------------------------------------------

    # A — crisp architectural flat apex, straight structural legs
    A_w = BW + 14
    A_apex = sw * 1.10
    A_l = diag_bar(0, 0, A_w * 0.5 - A_apex * 0.04, CAP, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP)
    A_r = diag_bar(A_w, 0, A_w * 0.5 + A_apex * 0.04, CAP, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP)
    bar_y = 224
    bt = bar_y / CAP
    A_bar = rect((A_w * 0.5) * bt, bar_y, A_w - (A_w * 0.5) * bt, bar_y + sh)
    glyphs["A"] = center_in_cell(p_union([A_l, A_r, A_bar]))

    # B — crisp stacked architectural squircle D-bowls
    B_mid = 368
    b_top = squircle_ring(0, B_mid - sh * 0.5, BW - 14, CAP, sw, sh, r_tl=0, r_tr=126, r_br=122, r_bl=0, kappa=K)
    b_bot = squircle_ring(0, 0, BW, B_mid + sh * 0.5, sw, sh, r_tl=0, r_tr=132, r_br=136, r_bl=0, kappa=K)
    glyphs["B"] = center_in_cell(p_union([b_top, b_bot]))

    # C — signature Casegoods squircle with crisp horizontal-cut open aperture
    C_full = squircle_ring(0, -OS, BW, CAP + OS, sw, sh, r_tl=rc, kappa=K)
    # Open right flank cleanly between y=185..515 (crisp flat architectural terminals!)
    C_open = p_diff(C_full, rect(BW - sw - 24, 185, BW + 20, 515))
    glyphs["C"] = center_in_cell(C_open)

    # D — crisp architectural squircle D
    glyphs["D"] = center_in_cell(squircle_ring(0, 0, BW, CAP, sw, sh, r_tl=0, r_tr=rc + 12, r_br=rc + 12, r_bl=0, kappa=K))

    # E
    E_w = BW - 18
    glyphs["E"] = center_in_cell(p_union([
        rect(0, 0, sw, CAP),
        rect(0, CAP - sh, E_w, CAP),
        rect(0, 364 - sh * 0.5, E_w * 0.86, 364 + sh * 0.5),
        rect(0, 0, E_w, sh),
    ]))

    # F
    glyphs["F"] = center_in_cell(p_union([
        rect(0, 0, sw, CAP),
        rect(0, CAP - sh, E_w, CAP),
        rect(0, 364 - sh * 0.5, E_w * 0.84, 364 + sh * 0.5),
    ]))

    # G — ICONIC CASEGOODS MONO 'G': squircle frame + exact midline CG mortise notch bar!
    G_ring = p_diff(squircle_ring(0, -OS, BW, CAP + OS, sw, sh, r_tl=rc, kappa=K), rect(BW - sw - 24, 350, BW + 20, 515))
    G_bar = rect(BW * 0.50, 350 - sh * 0.5, BW, 350 + sh * 0.5)
    glyphs["G"] = center_in_cell(p_union([G_ring, G_bar]))

    # H
    glyphs["H"] = center_in_cell(p_union([
        rect(0, 0, sw, CAP),
        rect(BW - sw, 0, BW, CAP),
        rect(0, 364 - sh * 0.5, BW, 364 + sh * 0.5),
    ]))

    # I — unambiguous monospace architectural slab bars
    I_w = 330
    glyphs["I"] = center_in_cell(p_union([
        rect(I_w * 0.5 - sw * 0.5, 0, I_w * 0.5 + sw * 0.5, CAP),
        rect(0, CAP - sh, I_w, CAP),
        rect(0, 0, I_w, sh),
    ]))

    # J — squircle architectural bottom bend + subtle top cap bar
    J_w = BW - 32
    J_hook = p_intersect(
        squircle_ring(0, -OS, J_w, CAP + OS, sw, sh, r_tl=0, r_tr=0, r_br=rc, r_bl=rc, kappa=K),
        rect(-5, -OS - 5, J_w + 5, 225)
    )
    J_stem = rect(J_w - sw, 220, J_w, CAP)
    J_top = rect(J_w * 0.34, CAP - sh, J_w, CAP)
    glyphs["J"] = center_in_cell(p_union([J_hook, J_stem, J_top]))

    # K — architectural joinery K
    K_w = BW - 4
    K_stem = rect(0, 0, sw, CAP)
    K_up = diag_bar(sw * 0.65, 255, K_w - sw * 0.45, CAP, sw * 1.01, mode="horiz", clip_y0=225, clip_y1=CAP, clip_x0=0)
    kt = (384.0 - 255.0) / (CAP - 255.0)
    kjx = sw * 0.65 + (K_w - sw * 0.45 - sw * 0.65) * kt
    K_lo = diag_bar(kjx, 384, K_w, 0, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=394)
    glyphs["K"] = center_in_cell(p_union([K_stem, K_up, K_lo]))

    # L
    glyphs["L"] = center_in_cell(p_union([rect(0, 0, sw, CAP), rect(0, 0, E_w, sh)]))

    # M — wide 496-unit monospace M with optical stem compensation
    M_mid = WW * 0.5
    M_vbot = 68 + sw * 0.25
    M_l = rect(0, 0, sw_m, CAP)
    M_r = rect(WW - sw_m, 0, WW, CAP)
    M_d1 = diag_bar(sw_m * 0.5, CAP, M_mid, M_vbot, sw_m * 0.98, mode="horiz", clip_y0=M_vbot, clip_y1=CAP)
    M_d2 = diag_bar(WW - sw_m * 0.5, CAP, M_mid, M_vbot, sw_m * 0.98, mode="horiz", clip_y0=M_vbot, clip_y1=CAP)
    glyphs["M"] = center_in_cell(p_union([M_l, M_r, p_intersect(p_union([M_d1, M_d2]), rect(0, M_vbot, WW, CAP))]))

    # N
    N_l = rect(0, 0, sw, CAP)
    N_r = rect(BW - sw, 0, BW, CAP)
    N_d = p_intersect(diag_bar(sw * 0.5, CAP, BW - sw * 0.5, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP), rect(0, 0, BW, CAP))
    glyphs["N"] = center_in_cell(p_union([N_l, N_r, N_d]))

    # O — pure architectural Casegoods squircle!
    O_path = squircle_ring(0, -OS, BW, CAP + OS, sw, sh, r_tl=rc, kappa=K)
    glyphs["O"] = center_in_cell(O_path)

    # P — squircle upper bowl
    P_mid = 305
    P_bowl = squircle_ring(0, P_mid, BW - 6, CAP, sw, sh, r_tl=0, r_tr=138, r_br=138, r_bl=0, kappa=K)
    P_path = p_union([rect(0, 0, sw, CAP), P_bowl])
    glyphs["P"] = center_in_cell(P_path)

    # Q — squircle O + 45° CAD section leader tail
    Q_tail = diag_bar(BW * 0.58, 178, BW + 12, -46, sw * 0.88, mode="perp")
    glyphs["Q"] = center_in_cell(p_union([O_path, Q_tail]))

    # R — P bowl + crisp architectural leg
    R_leg = diag_bar(BW * 0.62, P_mid + sh * 0.5, BW + 4, 0, sw * 1.03, mode="horiz", clip_y0=0, clip_y1=P_mid + sh * 0.65)
    glyphs["R"] = center_in_cell(p_union([P_path, R_leg]))

    # S — architectural squircle S with crisp vertical terminal lips
    S_mid = 362.0
    S_top_ring = squircle_ring(8, S_mid - sh * 0.5, BW - 8, CAP + OS, sw, sh, r_tl=126, r_tr=126, r_br=0, r_bl=118, kappa=K)
    S_top_open = p_diff(S_top_ring, rect(BW * 0.5, S_mid - sh * 0.5 - 5, BW + 10, CAP - 172))
    S_bot_ring = squircle_ring(0, -OS, BW, S_mid + sh * 0.5, sw, sh, r_tl=0, r_tr=126, r_br=132, r_bl=132, kappa=K)
    S_bot_open = p_diff(S_bot_ring, rect(-10, 174, BW * 0.5, S_mid + sh * 0.5 + 5))
    S_mid_bar = rect(116, S_mid - sh * 0.5, BW - 116, S_mid + sh * 0.5)
    S_path = p_union([S_top_open, S_bot_open, S_mid_bar])
    glyphs["S"] = center_in_cell(S_path)

    # T
    T_w = BW + 16
    glyphs["T"] = center_in_cell(p_union([rect(0, CAP - sh, T_w, CAP), rect(T_w * 0.5 - sw * 0.5, 0, T_w * 0.5 + sw * 0.5, CAP)]))

    # U — squircle bottom arch
    U_arc = p_intersect(
        squircle_ring(0, -OS, BW, CAP, sw, sh, r_tl=0, r_tr=0, r_br=rc, r_bl=rc, kappa=K),
        rect(-5, -OS - 5, BW + 5, 250)
    )
    glyphs["U"] = center_in_cell(p_union([rect(0, 245, sw, CAP), rect(BW - sw, 245, BW, CAP), U_arc]))

    # V
    V_w = BW + 14
    V_l = diag_bar(0, CAP, V_w * 0.5 - sw * 0.04, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP)
    V_r = diag_bar(V_w, CAP, V_w * 0.5 + sw * 0.04, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["V"] = center_in_cell(p_union([V_l, V_r]))

    # W — 496-unit monospace W with optical thinning
    W_q = WW * 0.25
    W_my = CAP - 90
    W_1 = diag_bar(0, CAP, W_q, 0, sw_m * 1.00, mode="horiz", clip_y0=0, clip_y1=CAP)
    W_2 = diag_bar(W_q, 0, WW * 0.5, W_my, sw_m * 0.96, mode="horiz", clip_y0=0, clip_y1=W_my)
    W_3 = diag_bar(WW * 0.5, W_my, WW - W_q, 0, sw_m * 0.96, mode="horiz", clip_y0=0, clip_y1=W_my)
    W_4 = diag_bar(WW - W_q, 0, WW, CAP, sw_m * 1.00, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["W"] = center_in_cell(p_union([W_1, W_2, W_3, W_4]))

    # X
    X_1 = diag_bar(sw * 0.5, CAP, BW - sw * 0.5, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP)
    X_2 = diag_bar(BW - sw * 0.5, CAP, sw * 0.5, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["X"] = center_in_cell(p_union([X_1, X_2]))

    # Y
    Y_w = BW + 12
    Y_mid = 325
    Y_cx = Y_w * 0.5
    glyphs["Y"] = center_in_cell(p_union([
        rect(Y_cx - sw * 0.5, 0, Y_cx + sw * 0.5, Y_mid + sh * 0.15),
        diag_bar(sw * 0.45, CAP, Y_cx - sw * 0.02, Y_mid - sw * 0.05, sw * 1.01, mode="horiz", clip_y0=Y_mid - sw * 0.1, clip_y1=CAP),
        diag_bar(Y_w - sw * 0.45, CAP, Y_cx + sw * 0.02, Y_mid - sw * 0.05, sw * 1.01, mode="horiz", clip_y0=Y_mid - sw * 0.1, clip_y1=CAP),
    ]))

    # Z
    Z_w = BW - 10
    glyphs["Z"] = center_in_cell(p_union([
        rect(0, CAP - sh, Z_w, CAP),
        rect(0, 0, Z_w, sh),
        diag_bar(Z_w - sw * 0.52, CAP - sh * 0.45, sw * 0.52, sh * 0.45, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=CAP),
    ]))

    # ------------------------------------------------------------------
    # LOWERCASE a - z (Squircle Modular CAD Geometry)
    # ------------------------------------------------------------------
    LW = 434.0  # Lowercase architectural module width inside 600 cell

    # Helper: seamless squircle bowl + straight vertical stem (outer UNION minus inner)
    def sq_bowl_stem(bw: float, stem: pathops.Path, y0: float = -OS, y1: float = XHT + OS, r: float = rx) -> pathops.Path:
        outer = p_union([round_rect(0, y0, bw, y1, r_tl=r, kappa=K), stem])
        ir = max(6.0, r - (sw + sh) * 0.44)
        inner = round_rect(sw, y0 + sh, bw - sw, y1 - sh, r_tl=ir, kappa=max(0.55, K - 0.02))
        return p_diff(outer, inner)

    # o — pure squircle lowercase module
    o_path = squircle_ring(0, -OS, LW, XHT + OS, sw, sh, r_tl=rx, kappa=K)
    glyphs["o"] = center_in_cell(o_path)

    # a — architectural 2-story squircle monospace 'a' with clean arched top lip
    a_mid = 278.0
    a_crown = p_diff(
        squircle_ring(16, a_mid - 20, LW, XHT + OS, sw, sh, r_tl=108, r_tr=112, r_br=0, r_bl=0, kappa=K),
        rect(-5, a_mid - 25, LW - sw - 2, XHT - 148)
    )
    a_bowl = squircle_ring(0, -OS, LW, a_mid + sh * 0.5, sw, sh, r_tl=102, r_tr=0, r_br=0, r_bl=104, kappa=K)
    a_stem = rect(LW - sw, 0, LW, XHT - 108)
    glyphs["a"] = center_in_cell(p_union([a_crown, a_bowl, a_stem]))

    # b, d, p, q — seamless squircle bowls + ascender/descender stems
    glyphs["b"] = center_in_cell(sq_bowl_stem(LW, rect(0, 0, sw, ASC)))
    glyphs["d"] = center_in_cell(sq_bowl_stem(LW, rect(LW - sw, 0, LW, ASC)))
    glyphs["p"] = center_in_cell(sq_bowl_stem(LW, rect(0, DESC, sw, XHT)))
    glyphs["q"] = center_in_cell(sq_bowl_stem(LW, rect(LW - sw, DESC, LW, XHT)))

    # c — squircle with crisp horizontal-cut open right aperture
    c_path = p_diff(o_path, rect(LW - sw - 24, 145, LW + 20, XHT - 145))
    glyphs["c"] = center_in_cell(c_path)

    # e — squircle with crisp CAD horizontal crossbar
    e_bar_y = 264.0
    e_open = p_diff(o_path, rect(LW - sw - 24, 138, LW + 20, e_bar_y))
    e_bar = rect(sw * 0.5, e_bar_y - sh * 0.5, LW - sw * 0.2, e_bar_y + sh * 0.5)
    glyphs["e"] = center_in_cell(p_union([e_open, e_bar]))

    # g — squircle upper bowl + squircle descender hook + balanced CG mortise ear!
    g_upper = sq_bowl_stem(LW, rect(LW - sw, 0, LW, XHT))
    g_hook = p_diff(
        squircle_ring(12, DESC, LW, 90, sw, sh, r_tl=0, r_tr=0, r_br=118, r_bl=118, kappa=K),
        rect(-5, -72, LW - sw - 2, 100)
    )
    g_ear = rect(LW - sw, XHT - sh, LW + 42, XHT)
    glyphs["g"] = center_in_cell(p_union([g_upper, g_hook, g_ear]), bias_x=-10)

    # f — architectural squircle hook + balanced monospace crossbar
    f_w = 340.0
    f_sx = 92.0
    f_hook = p_diff(
        squircle_ring(f_sx, ASC - 220, f_w, ASC + OS, sw, sh, r_tl=105, r_tr=0, r_br=0, r_bl=0, kappa=K),
        rect(f_sx + sw + 2, ASC - 230, f_w + 20, ASC + OS - sh - 2)
    )
    f_stem = rect(f_sx, 0, f_sx + sw, ASC - 110)
    f_bar = rect(0, XHT - sh, f_w - 14, XHT)
    glyphs["f"] = center_in_cell(p_union([f_hook, f_stem, f_bar]))

    # h, n, m, u — modular squircle arches
    def sq_arch(w_tot: float, sw_a: float, sh_a: float, r: float) -> pathops.Path:
        top = p_intersect(
            squircle_ring(0, 0, w_tot, XHT + OS, sw_a, sh_a, r_tl=r, r_tr=r, r_br=0, r_bl=0, kappa=K),
            rect(-5, XHT - r - 20, w_tot + 5, XHT + OS + 5)
        )
        return p_union([top, rect(w_tot - sw_a, 0, w_tot, XHT - r)])

    n_arch = sq_arch(LW - 8, sw, sh, rx)
    glyphs["n"] = center_in_cell(p_union([rect(0, 0, sw, XHT), n_arch]))
    glyphs["h"] = center_in_cell(p_union([rect(0, 0, sw, ASC), n_arch]))

    # m — crisp double squircle arch inside 500-unit wide mono module
    m_aw = (WW + sw_m) * 0.5
    m_r = 88.0
    m_a1 = sq_arch(m_aw, sw_m, sh_m, m_r)
    m_a2 = p_translate(sq_arch(m_aw, sw_m, sh_m, m_r), m_aw - sw_m, 0)
    glyphs["m"] = center_in_cell(p_union([rect(0, 0, sw_m, XHT), m_a1, m_a2]))

    # u — inverted squircle arch + clean right stem
    u_bot = p_intersect(
        squircle_ring(0, -OS, LW - 8, XHT, sw, sh, r_tl=0, r_tr=0, r_br=rx, r_bl=rx, kappa=K),
        rect(-5, -OS - 5, LW + 5, rx + 20)
    )
    glyphs["u"] = center_in_cell(p_union([rect(0, rx, sw, XHT), rect(LW - 8 - sw, 0, LW - 8, XHT), u_bot]))

    # i & l — unambiguous architectural monospace flags & feet + rounded-square dot!
    dot_sz = sw * 1.18 + 10.0
    dot_cy = 638 + sw * 0.10
    i_w = 300.0
    i_sx = i_w * 0.5 - sw * 0.5
    i_base = p_union([
        rect(i_sx, 0, i_sx + sw, XHT),
        rect(28, XHT - sh, i_sx + sw, XHT),
        rect(0, 0, i_w, sh),
    ])
    glyphs["dotlessi"] = center_in_cell(i_base)
    glyphs["i"] = center_in_cell(p_union([i_base, dot_box(i_sx + sw * 0.5, dot_cy, dot_sz)]))

    l_w = 300.0
    l_sx = l_w * 0.5 - sw * 0.5
    glyphs["l"] = center_in_cell(p_union([
        rect(l_sx, 0, l_sx + sw, ASC),
        rect(28, ASC - sh, l_sx + sw, ASC),
        rect(0, 0, l_w, sh),
    ]))

    # j — top-left flag + squircle bottom hook + rounded-square dot
    j_w = 290.0
    j_sx = j_w - sw
    j_hook = p_diff(
        squircle_ring(0, DESC, j_w, 80, sw, sh, r_tl=0, r_tr=0, r_br=105, r_bl=0, kappa=K),
        rect(-5, DESC + sh + 2, j_sx - 2, 90)
    )
    glyphs["j"] = center_in_cell(p_union([
        rect(j_sx, DESC + 100, j_w, XHT),
        rect(j_sx - 120, XHT - sh, j_w, XHT),
        j_hook,
        dot_box(j_sx + sw * 0.5, dot_cy, dot_sz),
    ]))

    # k
    k_w = LW - 14
    k_stem = rect(0, 0, sw, ASC)
    k_up = diag_bar(sw * 0.65, 175, k_w - sw * 0.42, XHT, sw * 1.00, mode="horiz", clip_y0=145, clip_y1=XHT, clip_x0=0)
    klt = (290.0 - 175.0) / (XHT - 175.0)
    kljx = sw * 0.65 + (k_w - sw * 0.42 - sw * 0.65) * klt
    k_lo = diag_bar(kljx, 290, k_w, 0, sw * 1.03, mode="horiz", clip_y0=0, clip_y1=300)
    glyphs["k"] = center_in_cell(p_union([k_stem, k_up, k_lo]))

    # r — clean architectural squircle top shoulder + crisp flat cut
    r_w = 345.0
    r_top = p_diff(
        squircle_ring(0, XHT - 220, r_w, XHT + OS, sw, sh, r_tl=110, r_tr=0, r_br=0, r_bl=0, kappa=K),
        rect(sw + 2, XHT - 230, r_w + 20, XHT + OS - sh - 2)
    )
    glyphs["r"] = center_in_cell(p_union([rect(0, 0, sw, XHT), r_top]), bias_x=18)

    # s — crisp architectural squircle lowercase 's' with balanced terminal lips
    s_w = LW - 16
    s_mid = XHT * 0.525
    s_top_r = squircle_ring(6, s_mid - sh * 0.5, s_w - 6, XHT + OS, sw, sh, r_tl=98, r_tr=98, r_br=0, r_bl=92, kappa=K)
    s_top_o = p_diff(s_top_r, rect(s_w * 0.5, s_mid - sh * 0.5 - 5, s_w + 10, XHT - 126))
    s_bot_r = squircle_ring(0, -OS, s_w, s_mid + sh * 0.5, sw, sh, r_tl=0, r_tr=96, r_br=100, r_bl=100, kappa=K)
    s_bot_o = p_diff(s_bot_r, rect(-10, 128, s_w * 0.5, s_mid + sh * 0.5 + 5))
    s_bar = rect(90, s_mid - sh * 0.5, s_w - 90, s_mid + sh * 0.5)
    glyphs["s"] = center_in_cell(p_union([s_top_o, s_bot_o, s_bar]))

    # t — clean architectural top stem + squircle bottom bend + crossbar
    t_w = 345.0
    t_sx = 94.0
    t_foot = p_diff(
        squircle_ring(t_sx, -OS, t_w, 210, sw, sh, r_tl=0, r_tr=0, r_br=0, r_bl=105, kappa=K),
        rect(t_sx + sw + 2, -OS + sh + 2, t_w + 20, 220)
    )
    glyphs["t"] = center_in_cell(p_union([
        rect(t_sx, 100, t_sx + sw, 636),
        t_foot,
        rect(0, XHT - sh, t_w - 16, XHT),
    ]))

    # v, w, x, y, z
    v_w = LW + 6
    glyphs["v"] = center_in_cell(p_union([
        diag_bar(0, XHT, v_w * 0.5 - sw * 0.03, 0, sw * 1.01, mode="horiz", clip_y0=0, clip_y1=XHT),
        diag_bar(v_w, XHT, v_w * 0.5 + sw * 0.03, 0, sw * 1.01, mode="horiz", clip_y0=0, clip_y1=XHT),
    ]))

    w_q = WW * 0.25
    w_my = XHT - 56
    glyphs["w"] = center_in_cell(p_union([
        diag_bar(0, XHT, w_q, 0, sw_m * 0.99, mode="horiz", clip_y0=0, clip_y1=XHT),
        diag_bar(w_q, 0, WW * 0.5, w_my, sw_m * 0.95, mode="horiz", clip_y0=0, clip_y1=w_my),
        diag_bar(WW * 0.5, w_my, WW - w_q, 0, sw_m * 0.95, mode="horiz", clip_y0=0, clip_y1=w_my),
        diag_bar(WW - w_q, 0, WW, XHT, sw_m * 0.99, mode="horiz", clip_y0=0, clip_y1=XHT),
    ]))

    glyphs["x"] = center_in_cell(p_union([
        diag_bar(sw * 0.5, XHT, LW - sw * 0.5, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=XHT),
        diag_bar(LW - sw * 0.5, XHT, sw * 0.5, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=XHT),
    ]))

    glyphs["y"] = center_in_cell(p_union([
        diag_bar(0, XHT, LW * 0.495, 0, sw * 1.01, mode="horiz", clip_y0=0, clip_y1=XHT),
        diag_bar(LW, XHT, LW * 0.495 - 94, DESC, sw * 1.01, mode="horiz", clip_y0=DESC, clip_y1=XHT),
    ]))

    z_w = LW - 14
    glyphs["z"] = center_in_cell(p_union([
        rect(0, XHT - sh, z_w, XHT),
        rect(0, 0, z_w, sh),
        diag_bar(z_w - sw * 0.52, XHT - sh * 0.45, sw * 0.52, sh * 0.45, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=XHT),
    ]))

    # ------------------------------------------------------------------
    # CAD MONOSPACE NUMERALS 0 - 9 (Slashed Squircle Zero + Technical Clarity!)
    # ------------------------------------------------------------------
    NW = 436.0

    # 0 — iconic Casegoods squircle zero with crisp internal 45° CAD diagonal slash!
    n0_ring = squircle_ring(0, -OS, NW, CAP + OS, sw, sh, r_tl=138, kappa=K)
    n0_slash = p_intersect(
        diag_bar(sw * 0.4, 82, NW - sw * 0.4, CAP - 82, sw * 0.72, mode="perp"),
        round_rect(sw * 0.5, sh * 0.5, NW - sw * 0.5, CAP - sh * 0.5, r_tl=110, kappa=K)
    )
    glyphs["zero"] = center_in_cell(p_union([n0_ring, n0_slash]))

    # 1 — unambiguous engineering '1' (45° top flag + full flat baseline foot)
    n1_w = 340.0
    n1_sx = n1_w * 0.5 - sw * 0.5 + 14
    n1_flag = diag_bar(n1_sx + sw * 0.5, CAP - sh * 0.48, 22, CAP - 122, sh * 0.94, mode="perp", clip_y1=CAP, clip_x1=n1_sx + sw)
    glyphs["one"] = center_in_cell(p_union([rect(n1_sx, 0, n1_sx + sw, CAP), n1_flag, rect(0, 0, n1_w, sh)]))

    # 2 — seamless squircle top arch flowing cleanly into crisp CAD diagonal + flat foot
    n2_top = p_intersect(
        squircle_ring(0, 320, NW, CAP + OS, sw, sh, r_tl=132, r_tr=132, r_br=0, r_bl=0, kappa=K),
        rect(-5, 455, NW + 5, CAP + OS + 5)
    )
    n2_left_lip = rect(0, 488, sw, CAP - 125)
    n2_right_drop = rect(NW - sw, 425, NW, CAP - 125)
    n2_diag = diag_bar(NW - sw * 0.50, 430, sw * 0.50, sh * 0.50, sw * 1.00, mode="horiz", clip_y0=0, clip_y1=435)
    glyphs["two"] = center_in_cell(p_union([n2_top, n2_left_lip, n2_right_drop, n2_diag, rect(0, 0, NW, sh)]))

    # 3 — squircle double bowls + crisp mid mortise bar
    n3_mid = 365.0
    n3_top = p_diff(
        squircle_ring(12, n3_mid - sh * 0.5, NW - 8, CAP + OS, sw, sh, r_tl=126, r_tr=126, r_br=112, r_bl=0, kappa=K),
        rect(-5, n3_mid - sh * 0.5 - 5, NW * 0.44, CAP - 145)
    )
    n3_bot = p_diff(
        squircle_ring(0, -OS, NW, n3_mid + sh * 0.5, sw, sh, r_tl=0, r_tr=122, r_br=132, r_bl=132, kappa=K),
        rect(-5, 150, NW * 0.44, n3_mid + sh * 0.5 + 5)
    )
    glyphs["three"] = center_in_cell(p_union([n3_top, n3_bot, rect(NW * 0.36, n3_mid - sh * 0.5, NW - 110, n3_mid + sh * 0.5)]))

    # 4 — architectural closed-miter CAD '4'
    n4_w = NW + 16
    n4_sx = n4_w - 110 - sw * 0.35
    n4_by = 205
    glyphs["four"] = center_in_cell(p_union([
        rect(n4_sx, 0, n4_sx + sw, CAP),
        rect(0, n4_by, n4_w, n4_by + sh),
        diag_bar(n4_sx + sw * 0.45, CAP, sw * 0.45, n4_by + sh * 0.45, sw * 1.03, mode="horiz", clip_y0=n4_by, clip_y1=CAP),
    ]))

    # 5 — crisp flat top + vertical neck + open squircle lower bowl
    n5_nx = 12.0
    n5_by = 415.0
    n5_bowl = p_diff(
        squircle_ring(0, -OS, NW, n5_by, sw, sh, r_tl=0, r_tr=130, r_br=134, r_bl=130, kappa=K),
        rect(-5, 128, NW * 0.46, n5_by - sh - 2)
    )
    glyphs["five"] = center_in_cell(p_union([
        rect(n5_nx, CAP - sh, NW - 16, CAP),
        rect(n5_nx, n5_by - sh, n5_nx + sw, CAP),
        rect(n5_nx, n5_by - sh, NW * 0.5, n5_by),
        n5_bowl,
    ]))

    # 6 — squircle lower bowl + architectural squircle upper arch
    n6_bot = squircle_ring(0, -OS, NW, 410, sw, sh, r_tl=118, r_tr=126, r_br=132, r_bl=132, kappa=K)
    n6_top = p_diff(
        squircle_ring(0, 260, NW - 14, CAP + OS, sw, sh, r_tl=138, r_tr=128, r_br=0, r_bl=0, kappa=K),
        rect(sw + 2, 250, NW + 10, CAP - 145)
    )
    n6_path = p_union([n6_bot, n6_top])
    glyphs["six"] = center_in_cell(n6_path)

    # 9 — exact 180° architectural rotation of 6
    bx0, _, bx1, _ = p_bounds(n6_path)
    glyphs["nine"] = center_in_cell(p_rotate(n6_path, 180.0, (bx0 + bx1) * 0.5, CAP * 0.5))

    # 7 — flat CAD top bar + straight diagonal
    glyphs["seven"] = center_in_cell(p_union([
        rect(0, CAP - sh, NW, CAP),
        diag_bar(NW - sw * 0.52, CAP - sh * 0.35, 108, 0, sw * 1.05, mode="horiz", clip_y0=0, clip_y1=CAP),
    ]))

    # 8 — stacked architectural squircle bowls
    n8_mid = 368.0
    n8_top = squircle_ring(14, n8_mid - sh * 0.5, NW - 14, CAP + OS, sw, sh, r_tl=126, r_tr=126, r_br=112, r_bl=112, kappa=K)
    n8_bot = squircle_ring(0, -OS, NW, n8_mid + sh * 0.5, sw, sh, r_tl=116, r_tr=116, r_br=132, r_bl=132, kappa=K)
    glyphs["eight"] = center_in_cell(p_union([n8_top, n8_bot]))

    # ------------------------------------------------------------------
    # PUNCTUATION, TYPOGRAPHY & CAD TECHNICAL SYMBOLS
    # ------------------------------------------------------------------
    pdot = sw * 1.24 + 12.0
    pdot_cy = pdot * 0.5

    glyphs["period"] = center_in_cell(dot_box(0, pdot_cy, pdot))

    c_dot = dot_box(0, pdot_cy, pdot)
    c_tail = diag_bar(pdot * 0.25, pdot_cy, -pdot * 0.32, -108, sw * 0.80, mode="horiz", clip_y0=-108, clip_y1=pdot_cy)
    glyphs["comma"] = center_in_cell(p_union([c_dot, c_tail]))
    glyphs["colon"] = center_in_cell(p_union([c_dot, dot_box(0, 425, pdot)]))
    glyphs["semicolon"] = center_in_cell(p_union([c_dot, c_tail, dot_box(0, 425, pdot)]))
    glyphs["exclam"] = center_in_cell(p_union([rect(-sw * 0.5, pdot + 82, sw * 0.5, CAP), c_dot]))

    # question ? — clean squircle hook turning smoothly into centered vertical stem (zero T-stub!)
    q_w = 376.0
    q_cx = q_w * 0.5
    q_top = p_diff(
        squircle_ring(0, 345, q_w, CAP + OS, sw, sh, r_tl=126, r_tr=126, r_br=106, r_bl=0, kappa=K),
        rect(-5, 335, q_cx - sw * 0.5, CAP - 155)
    )
    q_elbow = p_diff(
        squircle_ring(q_cx - sw * 0.5, 220, q_w, 345 + sh, sw, sh, r_tl=70, r_tr=0, r_br=0, r_bl=0, kappa=K),
        rect(q_cx + sw * 0.5, 210, q_w + 10, 345 - 2)
    )
    q_neck = rect(q_cx - sw * 0.5, pdot + 82, q_cx + sw * 0.5, 285)
    glyphs["question"] = center_in_cell(p_union([q_top, q_elbow, q_neck, dot_box(q_cx, pdot_cy, pdot)]))

    dash_y = 295.0
    glyphs["hyphen"] = center_in_cell(rect(0, dash_y - sh * 0.5, 290, dash_y + sh * 0.5))
    glyphs["endash"] = center_in_cell(rect(0, dash_y - sh * 0.5, 420, dash_y + sh * 0.5))
    glyphs["emdash"] = center_in_cell(rect(0, dash_y - sh * 0.5, 540, dash_y + sh * 0.5))
    glyphs["underscore"] = center_in_cell(rect(0, -135, 520, -135 + sh))
    glyphs["bullet"] = center_in_cell(dot_box(0, 350, 154 + sw * 0.35))

    glyphs["slash"] = center_in_cell(diag_bar(0, -90, 340, CAP + 45, sw * 0.94, mode="horiz", clip_y0=-90, clip_y1=CAP + 45))
    glyphs["backslash"] = center_in_cell(diag_bar(340, -90, 0, CAP + 45, sw * 0.94, mode="horiz", clip_y0=-90, clip_y1=CAP + 45))
    glyphs["bar"] = center_in_cell(rect(0, -145, sw, CAP + 85))

    qt = rect(0, CAP - 185, sw * 0.90, CAP)
    glyphs["quotesingle"] = center_in_cell(qt)
    glyphs["quotedbl"] = center_in_cell(p_union([qt, p_translate(qt, sw * 0.90 + 78, 0)]))
    glyphs["grave"] = center_in_cell(diag_bar(0, CAP, 105, CAP - 115, sw * 0.88, mode="perp"))

    rq = p_union([dot_box(0, CAP - pdot * 0.45, pdot * 0.90), diag_bar(pdot * 0.22, CAP - pdot * 0.5, -pdot * 0.28, CAP - 165, sw * 0.78, mode="horiz", clip_y0=CAP - 165, clip_y1=CAP - pdot * 0.4)])
    lq = p_rotate(rq, 180.0, 0, CAP - 82)
    glyphs["quoteright"] = center_in_cell(rq)
    glyphs["quoteleft"] = center_in_cell(lq)
    qgap = pdot + 56
    glyphs["quotedblright"] = center_in_cell(p_union([rq, p_translate(rq, qgap, 0)]))
    glyphs["quotedblleft"] = center_in_cell(p_union([lq, p_translate(lq, qgap, 0)]))

    prime = diag_bar(72, CAP + 10, 0, CAP - 185, sw * 0.86, mode="horiz", clip_y0=CAP - 185, clip_y1=CAP + 10)
    glyphs["minute"] = center_in_cell(prime)
    glyphs["second"] = center_in_cell(p_union([prime, p_translate(prime, sw * 0.86 + 68, 0)]))

    el_dot = dot_box(0, pdot_cy, pdot * 0.86)
    el_gap = pdot * 0.86 + 74
    glyphs["ellipsis"] = center_in_cell(p_union([el_dot, p_translate(el_dot, el_gap, 0), p_translate(el_dot, el_gap * 2, 0)]))

    # Parentheses (squircle architectural curve), Brackets, Braces
    par_l = p_diff(
        squircle_ring(0, -145, 360, CAP + 55, sw * 0.94, sh * 0.94, r_tl=185, r_tr=0, r_br=0, r_bl=185, kappa=K),
        rect(200, -160, 380, CAP + 70)
    )
    glyphs["parenleft"] = center_in_cell(par_l)
    glyphs["parenright"] = center_in_cell(p_scale(par_l, -1.0, 1.0, 100, 0))

    br_l = p_union([rect(0, -145, sw, CAP + 55), rect(0, CAP + 55 - sh, 200, CAP + 55), rect(0, -145, 200, -145 + sh)])
    glyphs["bracketleft"] = center_in_cell(br_l)
    glyphs["bracketright"] = center_in_cell(p_scale(br_l, -1.0, 1.0, 100, 0))

    brc_segs = [
        cubic_from_pts_tans((225, CAP + 50), (-1.0, 0.0), (120, CAP - 45), (0.0, -1.0), 65, 65),
        cubic_from_pts_tans((120, CAP - 45), (0.0, -1.0), (120, 395), (0.0, -1.0), 80, 80),
        cubic_from_pts_tans((120, 395), (0.0, -1.0), (20, 300), (-1.0, 0.0), 60, 58),
        cubic_from_pts_tans((20, 300), (1.0, 0.0), (120, 205), (0.0, -1.0), 58, 60),
        cubic_from_pts_tans((120, 205), (0.0, -1.0), (120, -50), (0.0, -1.0), 80, 80),
        cubic_from_pts_tans((120, -50), (0.0, -1.0), (225, -145), (1.0, 0.0), 65, 65),
    ]
    brc_l = stroke_cubic_chain(brc_segs, sw * 0.92, sh * 0.92, subdivs=6)
    glyphs["braceleft"] = center_in_cell(brc_l)
    glyphs["braceright"] = center_in_cell(p_scale(brc_l, -1.0, 1.0, 120, 0))

    # Math & CAD Operators
    op_cy, op_w = 325.0, 410.0
    plus_h = rect(0, op_cy - sh * 0.5, op_w, op_cy + sh * 0.5)
    plus_v = rect(op_w * 0.5 - sw * 0.5, op_cy - op_w * 0.5, op_w * 0.5 + sw * 0.5, op_cy + op_w * 0.5)
    glyphs["plus"] = center_in_cell(p_union([plus_h, plus_v]))

    eq_gap = 94 + sh * 0.35
    glyphs["equal"] = center_in_cell(p_union([
        rect(0, op_cy + eq_gap - sh * 0.5, op_w, op_cy + eq_gap + sh * 0.5),
        rect(0, op_cy - eq_gap - sh * 0.5, op_w, op_cy - eq_gap + sh * 0.5),
    ]))

    lt_p = p_intersect(p_union([
        diag_bar(op_w, op_cy + 165, 0, op_cy, sh * 0.94, mode="perp"),
        diag_bar(0, op_cy, op_w, op_cy - 165, sh * 0.94, mode="perp"),
    ]), rect(-10, op_cy - 200, op_w + 10, op_cy + 200))
    glyphs["less"] = center_in_cell(lt_p)
    glyphs["greater"] = center_in_cell(p_scale(lt_p, -1.0, 1.0, op_w * 0.5, op_cy))

    ast_r, ast_hw = 152.0, min(sw * 0.36, 28.0)
    glyphs["asterisk"] = center_in_cell(p_translate(p_union([
        rect(-ast_hw, -ast_r, ast_hw, ast_r),
        p_rotate(rect(-ast_hw, -ast_r, ast_hw, ast_r), 60.0),
        p_rotate(rect(-ast_hw, -ast_r, ast_hw, ast_r), 120.0),
    ]), 0, 550))

    mul_r = 160.0
    glyphs["multiply"] = center_in_cell(p_union([
        diag_bar(0, op_cy - mul_r, mul_r * 2, op_cy + mul_r, sw * 0.90, mode="perp"),
        diag_bar(0, op_cy + mul_r, mul_r * 2, op_cy - mul_r, sw * 0.90, mode="perp"),
    ]))

    glyphs["divide"] = center_in_cell(p_union([plus_h, dot_box(op_w * 0.5, op_cy + 152, pdot * 0.94), dot_box(op_w * 0.5, op_cy - 152, pdot * 0.94)]))

    glyphs["plusminus"] = center_in_cell(p_union([
        rect(0, op_cy + 58 - sh * 0.5, op_w, op_cy + 58 + sh * 0.5),
        rect(op_w * 0.5 - sw * 0.5, op_cy + 58 - 168, op_w * 0.5 + sw * 0.5, op_cy + 58 + 168),
        rect(0, op_cy - 178 - sh * 0.5, op_w, op_cy - 178 + sh * 0.5),
    ]))

    deg_s = 228 + sw * 0.22
    glyphs["degree"] = center_in_cell(squircle_ring(0, CAP - deg_s, deg_s, CAP, sw * 0.82, sh * 0.82, r_tl=deg_s * 0.40, kappa=K))

    glyphs["asciicircum"] = center_in_cell(p_union([
        diag_bar(0, 445, 180, CAP, sw * 0.92, mode="horiz", clip_y0=445, clip_y1=CAP),
        diag_bar(360, 445, 180, CAP, sw * 0.92, mode="horiz", clip_y0=445, clip_y1=CAP),
    ]))

    tilde_segs = [
        cubic_from_pts_tans((0, 300), unit(0.65, 0.76), (115, 368), (1.0, 0.0), 42, 48),
        cubic_from_pts_tans((115, 368), (1.0, 0.0), (315, 290), (1.0, 0.0), 75, 75),
        cubic_from_pts_tans((315, 290), (1.0, 0.0), (430, 358), unit(0.65, 0.76), 48, 42),
    ]
    glyphs["asciitilde"] = center_in_cell(stroke_cubic_chain(tilde_segs, sw * 0.9, sh * 0.9, subdivs=8))

    glyphs["numbersign"] = center_in_cell(p_union([
        diag_bar(105, 0, 185, CAP, sw * 0.88, mode="horiz", clip_y0=0, clip_y1=CAP),
        diag_bar(305, 0, 385, CAP, sw * 0.88, mode="horiz", clip_y0=0, clip_y1=CAP),
        rect(18, 445, 480, 445 + sh * 0.90),
        rect(0, 205, 462, 205 + sh * 0.90),
    ]))

    glyphs["dollar"] = center_in_cell(p_union([S_path, rect(BW * 0.5 - sw * 0.42, -92, BW * 0.5 + sw * 0.42, CAP + 92)]))

    pct_s = 212 + sw * 0.16
    glyphs["percent"] = center_in_cell(p_union([
        squircle_ring(0, CAP - pct_s, pct_s, CAP, sw * 0.78, sh * 0.78, r_tl=pct_s * 0.38, kappa=K),
        squircle_ring(486 - pct_s, 0, 486, pct_s, sw * 0.78, sh * 0.78, r_tl=pct_s * 0.38, kappa=K),
        diag_bar(92, 0, 394, CAP, sw * 0.86, mode="horiz", clip_y0=0, clip_y1=CAP),
    ]))

    amp_segs = [
        cubic_from_pts_tans((458, 290), unit(-0.35, -0.94), (205, -OS + sh * 0.5), (-1.0, 0.0), 162, 148),
        cubic_from_pts_tans((205, -OS + sh * 0.5), (-1.0, 0.0), (sw * 0.5, 192), (0.0, 1.0), 132, 118),
        cubic_from_pts_tans((sw * 0.5, 192), (0.0, 1.0), (218, 418), unit(0.84, 0.54), 118, 108),
        cubic_from_pts_tans((218, 418), unit(0.84, 0.54), (355, 560), (0.0, 1.0), 92, 76),
        cubic_from_pts_tans((355, 560), (0.0, 1.0), (222, CAP + OS - sh * 0.5), (-1.0, 0.0), 80, 86),
        cubic_from_pts_tans((222, CAP + OS - sh * 0.5), (-1.0, 0.0), (88, 558), (0.0, -1.0), 86, 80),
        cubic_from_pts_tans((88, 558), (0.0, -1.0), (478, -18), unit(0.76, -0.65), 140, 206),
    ]
    glyphs["ampersand"] = center_in_cell(p_intersect(stroke_cubic_chain(amp_segs, sw * 0.90, sh * 0.90, subdivs=10), rect(-30, 0, 520, CAP + OS + 5)))

    # at @ — squircle architectural @ fitting cleanly in 600 cell
    at_w, at_h = 492.0, 680.0
    at_outer = p_diff(
        squircle_ring(0, 10, at_w, at_h, sw * 0.78, sh * 0.78, r_tl=155, kappa=K),
        rect(at_w * 0.56, 0, at_w + 10, 175)
    )
    at_in_w = 198.0
    at_in_x0 = 136.0
    at_in_y0 = 192.0
    at_in_y1 = 492.0
    at_in = squircle_ring(at_in_x0, at_in_y0, at_in_x0 + at_in_w, at_in_y1, sw * 0.76, sh * 0.76, r_tl=76, kappa=K)
    at_bridge = p_union([
        rect(at_in_x0 + at_in_w - sw * 0.76, at_in_y0, at_in_x0 + at_in_w, at_in_y1),
        rect(at_in_x0 + at_in_w - sw * 0.76, at_in_y0, at_w, at_in_y0 + sh * 0.76),
    ])
    glyphs["at"] = center_in_cell(p_union([at_outer, at_in, at_bridge]))

    # Arrows: → ← ↑ ↓
    arr_cy, arr_len, arr_head = 340.0, 470.0, 155.0
    arr_r = p_intersect(p_union([
        rect(0, arr_cy - sh * 0.5, arr_len - sw * 0.3, arr_cy + sh * 0.5),
        diag_bar(arr_len - arr_head, arr_cy + arr_head, arr_len, arr_cy, sh * 0.92, mode="perp"),
        diag_bar(arr_len - arr_head, arr_cy - arr_head, arr_len, arr_cy, sh * 0.92, mode="perp"),
    ]), rect(0, arr_cy - arr_head - 20, arr_len + sw * 0.5, arr_cy + arr_head + 20))
    glyphs["arrowright"] = center_in_cell(arr_r)
    glyphs["arrowleft"] = center_in_cell(p_scale(arr_r, -1.0, 1.0, arr_len * 0.5, arr_cy))
    glyphs["arrowup"] = center_in_cell(p_rotate(arr_r, 90.0, arr_len * 0.5, arr_cy))
    glyphs["arrowdown"] = center_in_cell(p_rotate(arr_r, -90.0, arr_len * 0.5, arr_cy))

    # Optically compensated miniature source for fractions & trademark in Regular
    mini_src = glyphs
    if w.weight_class <= 400:
        heavier = MonoWeightSpec("Tmp", "Tmp", 550, sw=84.0, sh=78.0, r_cap=w.r_cap, r_xht=w.r_xht, kappa=w.kappa)
        mini_src = build_mono_glyphs(heavier)

    # Copyright ©, Registered ®, Trademark ™
    cr_w = 488.0
    cr_ring = squircle_ring(0, 106, cr_w, 594, sw * 0.72, sh * 0.72, r_tl=155, kappa=K)
    cr_c = p_translate(p_scale(C_open, 0.44, 0.44, BW * 0.5, CAP * 0.5), cr_w * 0.5 - BW * 0.5 + 10, 0)
    glyphs["copyright"] = center_in_cell(p_union([cr_ring, cr_c]))
    cr_r_g = p_translate(p_scale(glyphs["R"], 0.42, 0.42, 300, CAP * 0.5), cr_w * 0.5 - 294, 0)
    glyphs["registered"] = center_in_cell(p_union([cr_ring, cr_r_g]))

    tm_t = p_scale(mini_src["T"], 0.46, 0.46, 0, CAP)
    tm_m = p_translate(p_scale(mini_src["M"], 0.46, 0.46, 0, CAP), 228, 0)
    glyphs["trademark"] = center_in_cell(p_union([tm_t, tm_m]))

    # Architectural Diameter Ø / ø
    ob0, _, ob1, _ = p_bounds(O_path)
    glyphs["Oslash"] = center_in_cell(p_union([O_path, diag_bar(ob0 - 16, -40, ob1 + 16, CAP + 40, sw * 0.76, mode="perp")]))
    ob0, _, ob1, _ = p_bounds(o_path)
    glyphs["oslash"] = center_in_cell(p_union([o_path, diag_bar(ob0 - 14, -36, ob1 + 14, XHT + 36, sw * 0.74, mode="perp")]))

    # ------------------------------------------------------------------
    # ARCHITECTURAL CAD FRACTIONS (¼ ½ ¾ ⅛ ⅜ ⅝ ⅞ — fits cleanly inside 600 cell!)
    # ------------------------------------------------------------------
    frac_map = [
        ("onequarter",    "one",   "four"),
        ("onehalf",       "one",   "two"),
        ("threequarters", "three", "four"),
        ("oneeighth",     "one",   "eight"),
        ("threeeighths",  "three", "eight"),
        ("fiveeighths",   "five",  "eight"),
        ("seveneighths",  "seven", "eight"),
    ]
    for gname, num_name, den_name in frac_map:
        np = mini_src[num_name]
        dp = mini_src[den_name]
        nx0, ny0, nx1, ny1 = p_bounds(np)
        dx0, dy0, dx1, dy1 = p_bounds(dp)
        sc = 0.46
        n_sc = p_translate(p_scale(np, sc, sc, nx0, ny0), 0, CAP - CAP * sc)
        _, _, n_right, _ = p_bounds(n_sc)
        slash_top_x = n_right + 168 + sw * 0.25
        slash_bot_x = slash_top_x - 245
        f_slash = diag_bar(slash_bot_x, -10, slash_top_x, CAP + 10, sw * 0.74, mode="horiz", clip_y0=-10, clip_y1=CAP + 10)
        d_x = slash_bot_x + 150 + sw * 0.22
        d_sc = p_translate(p_scale(dp, sc, sc, dx0, dy0), d_x, 0)
        glyphs[gname] = center_in_cell(p_union([n_sc, f_slash, d_sc]))

    # ------------------------------------------------------------------
    # EXTENDED LATIN DIACRITICS (À - ÿ)
    # ------------------------------------------------------------------
    def make_accent(kind: str) -> pathops.Path:
        if kind == "acute":
            return diag_bar(0, 0, 92, 114, sw * 0.86, mode="horiz", clip_y0=0, clip_y1=114)
        if kind == "grave":
            return diag_bar(92, 0, 0, 114, sw * 0.86, mode="horiz", clip_y0=0, clip_y1=114)
        if kind == "circumflex":
            return p_union([
                diag_bar(0, 0, 102, 108, sw * 0.84, mode="horiz", clip_y0=0, clip_y1=108),
                diag_bar(204, 0, 102, 108, sw * 0.84, mode="horiz", clip_y0=0, clip_y1=108),
            ])
        if kind == "dieresis":
            ds = sw * 1.12 + 8.0
            return p_union([dot_box(0, ds * 0.5, ds), dot_box(164 + sw * 0.2, ds * 0.5, ds)])
        if kind == "tilde":
            ts = [
                cubic_from_pts_tans((0, 18), unit(0.65, 0.76), (72, 62), (1.0, 0.0), 28, 30),
                cubic_from_pts_tans((72, 62), (1.0, 0.0), (192, 14), (1.0, 0.0), 45, 45),
                cubic_from_pts_tans((192, 14), (1.0, 0.0), (264, 58), unit(0.65, 0.76), 30, 28),
            ]
            return stroke_cubic_chain(ts, sw * 0.80, sh * 0.80, subdivs=6)
        if kind == "ring":
            rs = 142 + sw * 0.16
            return squircle_ring(0, 0, rs, rs, sw * 0.70, sh * 0.70, r_tl=rs * 0.42, kappa=K)
        if kind == "cedilla":
            cs = [
                cubic_from_pts_tans((52, 8), (0.0, -1.0), (52, -48), (1.0, 0.0), 24, 18),
                cubic_from_pts_tans((52, -48), (1.0, 0.0), (96, -108), (0.0, -1.0), 32, 32),
                cubic_from_pts_tans((96, -108), (0.0, -1.0), (16, -155), (-1.0, 0.0), 32, 42),
            ]
            return stroke_cubic_chain(cs, sw * 0.76, sh * 0.76, subdivs=6)
        raise ValueError(kind)

    accents_spec = [
        ("Agrave", "A", "grave", True), ("Aacute", "A", "acute", True), ("Acircumflex", "A", "circumflex", True),
        ("Atilde", "A", "tilde", True), ("Adieresis", "A", "dieresis", True), ("Aring", "A", "ring", True),
        ("Ccedilla", "C", "cedilla", True),
        ("Egrave", "E", "grave", True), ("Eacute", "E", "acute", True), ("Ecircumflex", "E", "circumflex", True),
        ("Edieresis", "E", "dieresis", True),
        ("Igrave", "I", "grave", True), ("Iacute", "I", "acute", True), ("Icircumflex", "I", "circumflex", True),
        ("Idieresis", "I", "dieresis", True),
        ("Ntilde", "N", "tilde", True),
        ("Ograve", "O", "grave", True), ("Oacute", "O", "acute", True), ("Ocircumflex", "O", "circumflex", True),
        ("Otilde", "O", "tilde", True), ("Odieresis", "O", "dieresis", True),
        ("Ugrave", "U", "grave", True), ("Uacute", "U", "acute", True), ("Ucircumflex", "U", "circumflex", True),
        ("Udieresis", "U", "dieresis", True), ("Yacute", "Y", "acute", True),
        ("agrave", "a", "grave", False), ("aacute", "a", "acute", False), ("acircumflex", "a", "circumflex", False),
        ("atilde", "a", "tilde", False), ("adieresis", "a", "dieresis", False), ("aring", "a", "ring", False),
        ("ccedilla", "c", "cedilla", False),
        ("egrave", "e", "grave", False), ("eacute", "e", "acute", False), ("ecircumflex", "e", "circumflex", False),
        ("edieresis", "e", "dieresis", False),
        ("igrave", "dotlessi", "grave", False), ("iacute", "dotlessi", "acute", False),
        ("icircumflex", "dotlessi", "circumflex", False), ("idieresis", "dotlessi", "dieresis", False),
        ("ntilde", "n", "tilde", False),
        ("ograve", "o", "grave", False), ("oacute", "o", "acute", False), ("ocircumflex", "o", "circumflex", False),
        ("otilde", "o", "tilde", False), ("odieresis", "o", "dieresis", False),
        ("ugrave", "u", "grave", False), ("uacute", "u", "acute", False), ("ucircumflex", "u", "circumflex", False),
        ("udieresis", "u", "dieresis", False), ("yacute", "y", "acute", False), ("ydieresis", "y", "dieresis", False),
    ]
    for gname, base_name, acc_kind, is_cap in accents_spec:
        bp = glyphs[base_name]
        bx0, _, bx1, _ = p_bounds(bp)
        bcx = (bx0 + bx1) * 0.5
        acc = make_accent(acc_kind)
        ax0, ay0, ax1, _ = p_bounds(acc)
        acx = (ax0 + ax1) * 0.5
        if acc_kind == "cedilla":
            placed = p_translate(acc, bcx - acx, 0)
        else:
            gap = 52 if acc_kind == "ring" else 74
            y_base = (CAP + gap) if is_cap else (XHT + gap)
            placed = p_translate(acc, bcx - acx, y_base - ay0)
        glyphs[gname] = p_union([bp, placed])

    # ------------------------------------------------------------------
    # SIGNATURE CASEGOODS CG MONOGRAM GLYPH (Private Use U+E000)
    # ------------------------------------------------------------------
    cg_s = 500.0
    cg_y0 = (CAP - cg_s) * 0.5
    cg_outer = round_rect(0, cg_y0, cg_s, cg_y0 + cg_s, r_tl=140, kappa=0.60)
    cg_hole = round_rect(58, cg_y0 + 58, cg_s - 58, cg_y0 + cg_s - 58, r_tl=92, kappa=0.60)
    cg_ring = p_diff(cg_outer, cg_hole)
    cg_core = round_rect(116, cg_y0 + 116, cg_s - 116, cg_y0 + cg_s - 116, r_tl=38, kappa=0.60)
    cg_notch = rect(cg_s * 0.5, cg_y0 + cg_s * 0.5 - 29, cg_s - 108, cg_y0 + cg_s * 0.5 + 29)
    glyphs["casegoodsmark"] = center_in_cell(p_union([cg_ring, p_diff(cg_core, cg_notch)]))

    return glyphs


# ==============================================================================
# 4. UNICODE MAP & MONOSPACE COMPILER (.OTF + .TTF + .WOFF2)
# ==============================================================================

UNICODE_MAP: Dict[int, str] = {
    0x0020: "space",
    0x0021: "exclam", 0x0022: "quotedbl", 0x0023: "numbersign", 0x0024: "dollar",
    0x0025: "percent", 0x0026: "ampersand", 0x0027: "quotesingle", 0x0028: "parenleft",
    0x0029: "parenright", 0x002A: "asterisk", 0x002B: "plus", 0x002C: "comma",
    0x002D: "hyphen", 0x002E: "period", 0x002F: "slash",
    0x0030: "zero", 0x0031: "one", 0x0032: "two", 0x0033: "three", 0x0034: "four",
    0x0035: "five", 0x0036: "six", 0x0037: "seven", 0x0038: "eight", 0x0039: "nine",
    0x003A: "colon", 0x003B: "semicolon", 0x003C: "less", 0x003D: "equal",
    0x003E: "greater", 0x003F: "question", 0x0040: "at",
    **{0x0041 + i: chr(65 + i) for i in range(26)},
    0x005B: "bracketleft", 0x005C: "backslash", 0x005D: "bracketright",
    0x005E: "asciicircum", 0x005F: "underscore", 0x0060: "grave",
    **{0x0061 + i: chr(97 + i) for i in range(26)},
    0x007B: "braceleft", 0x007C: "bar", 0x007D: "braceright", 0x007E: "asciitilde",
    0x00A9: "copyright", 0x00AE: "registered", 0x00B0: "degree", 0x00B1: "plusminus",
    0x00BC: "onequarter", 0x00BD: "onehalf", 0x00BE: "threequarters",
    0x00C0: "Agrave", 0x00C1: "Aacute", 0x00C2: "Acircumflex", 0x00C3: "Atilde",
    0x00C4: "Adieresis", 0x00C5: "Aring", 0x00C7: "Ccedilla",
    0x00C8: "Egrave", 0x00C9: "Eacute", 0x00CA: "Ecircumflex", 0x00CB: "Edieresis",
    0x00CC: "Igrave", 0x00CD: "Iacute", 0x00CE: "Icircumflex", 0x00CF: "Idieresis",
    0x00D1: "Ntilde", 0x00D2: "Ograve", 0x00D3: "Oacute", 0x00D4: "Ocircumflex",
    0x00D5: "Otilde", 0x00D6: "Odieresis", 0x00D7: "multiply", 0x00D8: "Oslash",
    0x00D9: "Ugrave", 0x00DA: "Uacute", 0x00DB: "Ucircumflex", 0x00DC: "Udieresis",
    0x00DD: "Yacute",
    0x00E0: "agrave", 0x00E1: "aacute", 0x00E2: "acircumflex", 0x00E3: "atilde",
    0x00E4: "adieresis", 0x00E5: "aring", 0x00E7: "ccedilla",
    0x00E8: "egrave", 0x00E9: "eacute", 0x00EA: "ecircumflex", 0x00EB: "edieresis",
    0x00EC: "igrave", 0x00ED: "iacute", 0x00EE: "icircumflex", 0x00EF: "idieresis",
    0x00F1: "ntilde", 0x00F2: "ograve", 0x00F3: "oacute", 0x00F4: "ocircumflex",
    0x00F5: "otilde", 0x00F6: "odieresis", 0x00F7: "divide", 0x00F8: "oslash",
    0x00F9: "ugrave", 0x00FA: "uacute", 0x00FB: "ucircumflex", 0x00FC: "udieresis",
    0x00FD: "yacute", 0x00FF: "ydieresis",
    0x0131: "dotlessi",
    0x2013: "endash", 0x2014: "emdash",
    0x2018: "quoteleft", 0x2019: "quoteright", 0x201C: "quotedblleft", 0x201D: "quotedblright",
    0x2022: "bullet", 0x2026: "ellipsis",
    0x2032: "minute", 0x2033: "second",
    0x2122: "trademark",
    0x215B: "oneeighth", 0x215C: "threeeighths", 0x215D: "fiveeighths", 0x215E: "seveneighths",
    0x2190: "arrowleft", 0x2191: "arrowup", 0x2192: "arrowright", 0x2193: "arrowdown",
    0xE000: "casegoodsmark",
}


def draw_pathops_to_pen(
    p: Optional[pathops.Path],
    pen,
    clockwise: bool = False,
    round_coords: bool = True,
):
    """Replay a pathops.Path into a fontTools pen under strict Non-Zero Winding Rule.

    - clockwise=False -> OpenType CFF (.otf): outer CCW (+), holes CW (-), islands CCW (+)
    - clockwise=True  -> TrueType (.ttf/.woff2): outer CW (-), holes CCW (+), islands CW (-)
    """
    if p is None:
        return
    from fontTools.pens.areaPen import AreaPen

    clean = _ensure_winding(p, clockwise=clockwise)

    def pt_out(pt: Tuple[float, float]) -> Tuple[float, float]:
        if round_coords:
            return (round(pt[0]), round(pt[1]))
        return (pt[0], pt[1])

    for contour in clean.contours:
        ap = AreaPen()
        contour.draw(ap)
        if abs(ap.value) < 2.0:
            continue
        for verb, pts in contour:
            if verb == pathops.PathVerb.MOVE:
                pen.moveTo(pt_out(pts[0]))
            elif verb == pathops.PathVerb.LINE:
                pen.lineTo(pt_out(pts[0]))
            elif verb == pathops.PathVerb.CUBIC:
                pen.curveTo(pt_out(pts[0]), pt_out(pts[1]), pt_out(pts[2]))
            elif verb == pathops.PathVerb.QUAD:
                pen.qCurveTo(*(pt_out(pt) for pt in pts))
            elif verb == pathops.PathVerb.CLOSE:
                pen.closePath()


def build_mono_font_files(w: MonoWeightSpec, out_dir: str):
    glyphs = build_mono_glyphs(w)
    glyph_order = [".notdef"] + [g for g in glyphs.keys() if g != ".notdef"]
    cmap = {cp: gname for cp, gname in UNICODE_MAP.items() if gname in glyphs}

    metrics = {}
    for gname in glyph_order:
        p = glyphs[gname]
        lsb = 0 if p is None else int(round(p_bounds(p)[0]))
        metrics[gname] = (ADV, lsb)

    family_name = "Casegoods CAD Mono"
    style_name = w.name
    ps_name = f"CasegoodsCADMono-{w.ps_suffix}"
    full_name = f"{family_name} {style_name}"

    name_strings = {
        "familyName": family_name if style_name in ("Regular", "Bold") else f"{family_name} {style_name}",
        "styleName": style_name if style_name in ("Regular", "Bold") else "Regular",
        "uniqueFontIdentifier": f"1.000;CGOM;{ps_name}",
        "fullName": full_name,
        "version": "Version 1.000",
        "psName": ps_name,
        "typographicFamily": family_name,
        "typographicSubfamily": style_name,
        "manufacturer": "Casegoods Omaha — Makers of Things",
        "designer": "Casegoods Studio (Omaha, NE)",
        "description": "Proprietary squircle-architectural monospace typeface designed for Casegoods Omaha CAD drawings & Mortise Wall UI.",
        "vendorURL": "https://casegoodsomaha.com",
        "copyright": "Copyright (c) 2026 Casegoods Omaha. All rights reserved.",
    }

    fs_selection = 0x0080 | (0x0020 if w.weight_class >= 700 else 0x0040)

    def apply_tables(fb: FontBuilder):
        fb.setupHorizontalMetrics(metrics)
        fb.setupHorizontalHeader(ascent=HHEA_ASC, descent=HHEA_DESC, lineGap=HHEA_LINEGAP)
        fb.setupNameTable(name_strings)
        fb.setupOS2(
            version=4,
            sTypoAscender=HHEA_ASC,
            sTypoDescender=HHEA_DESC,
            sTypoLineGap=HHEA_LINEGAP,
            usWinAscent=HHEA_ASC + 80,
            usWinDescent=abs(HHEA_DESC) + 40,
            sxHeight=XHT,
            sCapHeight=CAP,
            usWeightClass=w.weight_class,
            fsSelection=fs_selection,
            achVendID="CGOM",
        )
        fb.font["OS/2"].panose.bProportion = 9  # Monospaced
        if w.weight_class >= 700:
            fb.font["head"].macStyle |= 0x0001
        fb.setupPost(isFixedPitch=1)

    # A. OTF (Native Cubic CFF — Non-Zero Winding, Outer CCW)
    fb_otf = FontBuilder(UPM, isTTF=False)
    fb_otf.setupGlyphOrder(glyph_order)
    fb_otf.setupCharacterMap(cmap)
    charstrings = {}
    for gname in glyph_order:
        pen = T2CharStringPen(ADV, None)
        draw_pathops_to_pen(glyphs[gname], pen, clockwise=False, round_coords=True)
        charstrings[gname] = pen.getCharString()
    fb_otf.setupCFF(
        psName=ps_name,
        fontInfo={"FullName": full_name, "FamilyName": family_name, "Weight": style_name, "isFixedPitch": True},
        charStringsDict=charstrings,
        privateDict={"defaultWidthX": ADV, "nominalWidthX": 0},
    )
    apply_tables(fb_otf)
    otf_path = os.path.join(out_dir, f"{ps_name}.otf")
    fb_otf.save(otf_path)

    # B. TTF (TrueType Quadratic via Cu2Qu — Non-Zero Winding, Outer CW)
    fb_ttf = FontBuilder(UPM, isTTF=True)
    fb_ttf.setupGlyphOrder(glyph_order)
    fb_ttf.setupCharacterMap(cmap)
    tt_glyphs = {}
    for gname in glyph_order:
        tt_pen = TTGlyphPen(None)
        if glyphs[gname] is not None:
            cu2qu = Cu2QuPen(tt_pen, max_err=0.8, reverse_direction=False)
            draw_pathops_to_pen(glyphs[gname], cu2qu, clockwise=True, round_coords=False)
        tt_glyphs[gname] = tt_pen.glyph()
    fb_ttf.setupGlyf(tt_glyphs)
    apply_tables(fb_ttf)
    fb_ttf.setupMaxp()
    ttf_path = os.path.join(out_dir, f"{ps_name}.ttf")
    fb_ttf.save(ttf_path)

    # C. WOFF2
    woff2_path = os.path.join(out_dir, f"{ps_name}.woff2")
    tt_font = TTFont(ttf_path)
    tt_font.flavor = "woff2"
    tt_font.save(woff2_path)

    print(
        f"Built {ps_name:24s} | glyphs={len(glyph_order):3d} | fixed={ADV} | "
        f"otf={os.path.getsize(otf_path)//1024:2d}KB | "
        f"ttf={os.path.getsize(ttf_path)//1024:2d}KB | "
        f"woff2={os.path.getsize(woff2_path)//1024:2d}KB"
    )


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "public", "fonts")
    os.makedirs(out_dir, exist_ok=True)
    for w in WEIGHTS:
        build_mono_font_files(w, out_dir)
    print(f"\nAll Casegoods CAD Mono font files written to: {out_dir}")


if __name__ == "__main__":
    main()
