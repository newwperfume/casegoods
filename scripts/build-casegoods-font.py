#!/usr/bin/env python3
"""
Casegoods Sans — Bespoke Parametric Typeface Generator
Designed exclusively for Casegoods Omaha (casegoodsomaha.com)

Aesthetic DNA:
  - Airy, circular geometric sans-serif (Nexa-inspired proportion & lightness)
  - Subtle superellipse curve tension (kappa = 0.576) echoing the CG monogram & 9px CAD radius
  - Architectural mortise crossbar on uppercase 'G', clean 45° ear on lowercase 'g'
  - Crisp flat-mitered architectural apexes on A, M, N, V, W
  - Tabular lining numerals (0-9) + precomposed CAD fractions (1/4, 1/2, 3/4, 1/8...)
  - Custom Casegoods CG Monogram vector glyph at U+E000

Outputs 4 harmonized weights (Light 300, Regular 400, Medium 500, Bold 700)
in .otf (CFF cubic), .ttf (TrueType quadratic), and .woff2 (Brotli webfont).
"""

import math
import os
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import pathops
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

# ==============================================================================
# 1. GLOBAL METRICS & WEIGHT CONFIGURATION
# ==============================================================================

UPM = 1000
CAP = 700
XHT = 500
ASC = 750
DESC = -220
OS = 12  # Optical overshoot for curved tops/bottoms

HHEA_ASC = 820
HHEA_DESC = -250
HHEA_LINEGAP = 0


@dataclass(frozen=True)
class WeightSpec:
    name: str          # e.g. "Light"
    ps_suffix: str     # e.g. "Light"
    weight_class: int  # OS/2 usWeightClass (300, 400, 500, 700)
    sw: float          # Vertical stem width
    sh: float          # Horizontal stroke thickness (slight optical thinning)
    kappa: float       # Superellipse Bezier handle ratio (0.5523=circle, ~0.576=subtle squircle)
    sb_straight: float # Default straight-stem sidebearing
    sb_round: float    # Default round-bowl sidebearing
    num_advance: float # Tabular advance width for digits 0-9


WEIGHTS: List[WeightSpec] = [
    WeightSpec("Light",   "Light",   300, sw=40.0,  sh=37.5,  kappa=0.574, sb_straight=74, sb_round=44, num_advance=590),
    WeightSpec("Regular", "Regular", 400, sw=60.0,  sh=55.5,  kappa=0.576, sb_straight=72, sb_round=42, num_advance=602),
    WeightSpec("Medium",  "Medium",  500, sw=82.0,  sh=75.0,  kappa=0.578, sb_straight=70, sb_round=40, num_advance=618),
    WeightSpec("Bold",    "Bold",    700, sw=112.0, sh=102.0, kappa=0.582, sb_straight=66, sb_round=36, num_advance=642),
]


# ==============================================================================
# 2. GEOMETRY & SMOOTH CUBIC BEZIER PATH ENGINE (powered by skia-pathops)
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
    """Robust boolean union under Non-Zero Winding Rule with zero XOR cutout artifacts."""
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
    """Boolean difference (base - cut) under Non-Zero Winding Rule."""
    result = pathops.op(_ensure_winding(base), _ensure_winding(cut), pathops.PathOp.DIFFERENCE, fix_winding=True)
    return _ensure_winding(result)


def p_intersect(a: pathops.Path, b: pathops.Path) -> pathops.Path:
    """Boolean intersection (a & b) under Non-Zero Winding Rule."""
    result = pathops.op(_ensure_winding(a), _ensure_winding(b), pathops.PathOp.INTERSECTION, fix_winding=True)
    return _ensure_winding(result)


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
    if b is None:
        return (0.0, 0.0, 0.0, 0.0)
    return b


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


def ellipse(cx: float, cy: float, rx: float, ry: float, kappa: float = 0.576) -> pathops.Path:
    """Superellipse / geometric oval normalized under Non-Zero Winding Rule."""
    kx = rx * kappa
    ky = ry * kappa
    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo((cx, cy + ry))
    pen.curveTo((cx + kx, cy + ry), (cx + rx, cy + ky), (cx + rx, cy))
    pen.curveTo((cx + rx, cy - ky), (cx + kx, cy - ry), (cx, cy - ry))
    pen.curveTo((cx - kx, cy - ry), (cx - rx, cy - ky), (cx - rx, cy))
    pen.curveTo((cx - rx, cy + ky), (cx - kx, cy + ry), (cx, cy + ry))
    pen.closePath()
    return _ensure_winding(p)


def round_rect(x0: float, y0: float, x1: float, y1: float, r: float, kappa: float = 0.58) -> pathops.Path:
    """Architectural rounded rectangle (matching Casegoods squircle DNA) under Non-Zero Winding Rule."""
    r = min(r, (x1 - x0) * 0.5, (y1 - y0) * 0.5)
    k = r * (1.0 - kappa)
    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo((x0 + r, y1))
    pen.lineTo((x1 - r, y1))
    pen.curveTo((x1 - k, y1), (x1, y1 - k), (x1, y1 - r))
    pen.lineTo((x1, y0 + r))
    pen.curveTo((x1, y0 + k), (x1 - k, y0), (x1 - r, y0))
    pen.lineTo((x0 + r, y0))
    pen.curveTo((x0 + k, y0), (x0, y0 + k), (x0, y0 + r))
    pen.lineTo((x0, y1 - r))
    pen.curveTo((x0, y1 - k), (x0 + k, y1), (x0 + r, y1))
    pen.closePath()
    return _ensure_winding(p)


def ellipse_ring(
    cx: float, cy: float, rx: float, ry: float,
    sw_x: float, sw_y: float, kappa: float = 0.576
) -> pathops.Path:
    """Exact hollow superellipse ring with optical inner kappa compensation."""
    outer = ellipse(cx, cy, rx, ry, kappa=kappa)
    irx = max(2.0, rx - sw_x)
    iry = max(2.0, ry - sw_y)
    # Slightly reduce inner kappa proportional to stroke ratio so diagonal shoulders keep even thickness
    ratio = min(sw_x / max(rx, 1.0), sw_y / max(ry, 1.0))
    inner_kappa = max(0.545, kappa - ratio * 0.045)
    inner = ellipse(cx, cy, irx, iry, kappa=inner_kappa)
    return p_diff(outer, inner)


def wedge_cut(cx: float, cy: float, a0_deg: float, a1_deg: float, radius: float = 1200.0) -> pathops.Path:
    """Angular wedge polygon from a0_deg to a1_deg (CCW standard math angles) for crisp radial cuts."""
    # Sample wedge perimeter with enough segments so angular sweep > 180 deg stays convexly accurate
    sweep = a1_deg - a0_deg
    steps = max(4, int(abs(sweep) / 25.0) + 1)
    pts = [(cx, cy)]
    for i in range(steps + 1):
        a = math.radians(a0_deg + sweep * (i / steps))
        pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
    return poly(pts)


def arc_ring(
    cx: float, cy: float, rx: float, ry: float,
    sw_x: float, sw_y: float, kappa: float,
    cut_a0: float, cut_a1: float
) -> pathops.Path:
    """Ellipse ring with an angular wedge [cut_a0, cut_a1] (degrees, CCW from +X) cleanly removed."""
    ring = ellipse_ring(cx, cy, rx, ry, sw_x, sw_y, kappa=kappa)
    return p_diff(ring, wedge_cut(cx, cy, cut_a0, cut_a1))


def diag_bar(
    x0: float, y0: float, x1: float, y1: float,
    width: float,
    mode: str = "horiz",
    clip_y0: Optional[float] = None,
    clip_y1: Optional[float] = None,
    clip_x0: Optional[float] = None,
    clip_x1: Optional[float] = None,
) -> pathops.Path:
    """
    Precision diagonal bar from (x0, y0) to (x1, y1).
    mode='horiz': width is measured horizontally (clean flat horizontal caps).
    mode='perp':  width is measured perpendicular to the stroke, extended slightly and clipped.
    """
    dx = x1 - x0
    dy = y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return rect(x0, y0, x0 + width, y0 + width)

    if mode == "horiz":
        hw = width * 0.5
        # Extend slightly beyond y-clips if clipping requested
        bar = poly([
            (x0 - hw, y0),
            (x0 + hw, y0),
            (x1 + hw, y1),
            (x1 - hw, y1),
        ])
    else:
        nx = -dy / length
        ny = dx / length
        ux = dx / length
        uy = dy / length
        hw = width * 0.5
        ext = width * 1.5 if (clip_y0 is not None or clip_y1 is not None or clip_x0 is not None or clip_x1 is not None) else 0.0
        ax0, ay0 = x0 - ux * ext, y0 - uy * ext
        ax1, ay1 = x1 + ux * ext, y1 + uy * ext
        bar = poly([
            (ax0 + nx * hw, ay0 + ny * hw),
            (ax0 - nx * hw, ay0 - ny * hw),
            (ax1 - nx * hw, ay1 - ny * hw),
            (ax1 + nx * hw, ay1 + ny * hw),
        ])

    if clip_y0 is not None or clip_y1 is not None or clip_x0 is not None or clip_x1 is not None:
        cx0 = -2000.0 if clip_x0 is None else clip_x0
        cx1 = 3000.0 if clip_x1 is None else clip_x1
        cy0 = -2000.0 if clip_y0 is None else clip_y0
        cy1 = 3000.0 if clip_y1 is None else clip_y1
        bar = p_intersect(bar, rect(cx0, cy0, cx1, cy1))
    return bar


# --- Smooth Analytical Stroke-to-Cubic Expander for Organic Curves (S, s, 2, 3, 5, 6, 8, 9, &, ?, $, @) ---

def eval_cubic(p0, p1, p2, p3, t: float) -> Tuple[float, float]:
    mt = 1.0 - t
    mt2 = mt * mt
    t2 = t * t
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
    """Exact elliptical-nib Minkowski offset for normal (nx, ny) -> guarantees exact hx on verticals & hy on horizontals."""
    denom = math.hypot(hx * nx, hy * ny)
    if denom < 1e-9:
        return (0.0, 0.0)
    return ((hx * hx * nx) / denom, (hy * hy * ny) / denom)


def stroke_cubic_chain(
    segments: Sequence[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]],
    sw_x: float,
    sw_y: float,
    subdivs: int = 8,
    closed: bool = False,
    cap_start_angle: Optional[float] = None,
    cap_end_angle: Optional[float] = None,
) -> pathops.Path:
    """
    Expands a smooth chain of cubic Bezier centerline segments into a C1-smooth
    cubic Bezier outline using exact elliptical-nib offsets and Hermite-to-cubic fitting.
    """
    hx = sw_x * 0.5
    hy = sw_y * 0.5

    left_pts: List[Tuple[float, float]] = []
    left_tans: List[Tuple[float, float]] = []
    right_pts: List[Tuple[float, float]] = []
    right_tans: List[Tuple[float, float]] = []

    def sample_point(seg, t):
        p0, p1, p2, p3 = seg
        pt = eval_cubic(p0, p1, p2, p3, t)
        d = eval_cubic_deriv(p0, p1, p2, p3, t)
        dl = math.hypot(d[0], d[1])
        if dl < 1e-6:
            # Tiny nudge for degenerate endpoint derivative
            t2 = min(1.0, t + 1e-4) if t < 0.5 else max(0.0, t - 1e-4)
            d = eval_cubic_deriv(p0, p1, p2, p3, t2)
            dl = max(1e-6, math.hypot(d[0], d[1]))
        tx, ty = d[0] / dl, d[1] / dl
        nx, ny = -ty, tx
        ox, oy = elliptical_offset(nx, ny, hx, hy)
        return (pt[0] + ox, pt[1] + oy), (pt[0] - ox, pt[1] - oy), (tx, ty)

    for s_idx, seg in enumerate(segments):
        start_i = 0 if s_idx == 0 else 1
        for i in range(start_i, subdivs + 1):
            t = i / subdivs
            lp, rp, tan = sample_point(seg, t)
            left_pts.append(lp)
            left_tans.append(tan)
            right_pts.append(rp)
            right_tans.append(tan)

    def refine_tangents(pts, base_tans):
        # Use chord-aligned finite differences blended with centerline tangent to accurately track offset curvature
        n = len(pts)
        out = []
        for i in range(n):
            if i == 0:
                if closed:
                    dx = pts[1][0] - pts[-2][0]
                    dy = pts[1][1] - pts[-2][1]
                else:
                    dx, dy = base_tans[0]
            elif i == n - 1:
                if closed:
                    dx = pts[1][0] - pts[-2][0]
                    dy = pts[1][1] - pts[-2][1]
                else:
                    dx, dy = base_tans[-1]
            else:
                dx = pts[i + 1][0] - pts[i - 1][0]
                dy = pts[i + 1][1] - pts[i - 1][1]
            l = math.hypot(dx, dy)
            if l < 1e-6:
                out.append(base_tans[i])
            else:
                out.append((dx / l, dy / l))
        return out

    l_tans = refine_tangents(left_pts, left_tans)
    r_tans = refine_tangents(right_pts, right_tans)

    def emit_hermite_chain(pen, pts, tans, reverse=False):
        idxs = list(range(len(pts)))
        if reverse:
            idxs.reverse()
        for k in range(len(idxs) - 1):
            i0, i1 = idxs[k], idxs[k + 1]
            p0, p1 = pts[i0], pts[i1]
            t0 = (-tans[i0][0], -tans[i0][1]) if reverse else tans[i0]
            t1 = (-tans[i1][0], -tans[i1][1]) if reverse else tans[i1]
            chord = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            handle = chord / 3.0
            c1 = (p0[0] + t0[0] * handle, p0[1] + t0[1] * handle)
            c2 = (p1[0] - t1[0] * handle, p1[1] - t1[1] * handle)
            pen.curveTo(c1, c2, p1)

    if closed:
        p_out = pathops.Path()
        p_out.fillType = pathops.FillType.WINDING
        pen = p_out.getPen()
        pen.moveTo(left_pts[0])
        emit_hermite_chain(pen, left_pts, l_tans, reverse=False)
        pen.closePath()
        p_in = pathops.Path()
        p_in.fillType = pathops.FillType.WINDING
        pen2 = p_in.getPen()
        pen2.moveTo(right_pts[0])
        emit_hermite_chain(pen2, right_pts, r_tans, reverse=False)
        pen2.closePath()
        return p_diff(_ensure_winding(p_out), _ensure_winding(p_in))

    p = pathops.Path()
    p.fillType = pathops.FillType.WINDING
    pen = p.getPen()
    pen.moveTo(left_pts[0])
    emit_hermite_chain(pen, left_pts, l_tans, reverse=False)
    pen.lineTo(right_pts[-1])
    emit_hermite_chain(pen, right_pts, r_tans, reverse=True)
    pen.closePath()
    res = _ensure_winding(p)

    # Optional crisp angled terminal trim
    if cap_start_angle is not None:
        p0 = eval_cubic(*segments[0], 0.0)
        rad = math.radians(cap_start_angle)
        # Keep side in direction of tangent
        d0 = eval_cubic_deriv(*segments[0], 0.0)
        nx, ny = -math.sin(rad), math.cos(rad)
        if nx * d0[0] + ny * d0[1] < 0:
            nx, ny = -nx, -ny
        tx, ty = math.cos(rad), math.sin(rad)
        L = 2000.0
        halfplane = poly([
            (p0[0] - tx * L, p0[1] - ty * L),
            (p0[0] + tx * L, p0[1] + ty * L),
            (p0[0] + tx * L + nx * L, p0[1] + ty * L + ny * L),
            (p0[0] - tx * L + nx * L, p0[1] - ty * L + ny * L),
        ])
        res = p_intersect(res, halfplane)

    if cap_end_angle is not None:
        pe = eval_cubic(*segments[-1], 1.0)
        rad = math.radians(cap_end_angle)
        de = eval_cubic_deriv(*segments[-1], 1.0)
        nx, ny = -math.sin(rad), math.cos(rad)
        if nx * de[0] + ny * de[1] > 0:
            nx, ny = -nx, -ny
        tx, ty = math.cos(rad), math.sin(rad)
        L = 2000.0
        halfplane = poly([
            (pe[0] - tx * L, pe[1] - ty * L),
            (pe[0] + tx * L, pe[1] + ty * L),
            (pe[0] + tx * L + nx * L, pe[1] + ty * L + ny * L),
            (pe[0] - tx * L + nx * L, pe[1] - ty * L + ny * L),
        ])
        res = p_intersect(res, halfplane)

    return res


def cubic_from_pts_tans(p0, t0, p1, t1, s0: float, s1: float):
    """Build a single cubic Bezier from endpoints, unit tangents, and handle lengths."""
    return (
        p0,
        (p0[0] + t0[0] * s0, p0[1] + t0[1] * s0),
        (p1[0] - t1[0] * s1, p1[1] - t1[1] * s1),
        p1,
    )


def unit(dx: float, dy: float) -> Tuple[float, float]:
    l = math.hypot(dx, dy)
    return (dx / l, dy / l) if l > 1e-9 else (1.0, 0.0)


# ==============================================================================
# 3. GLYPH LIBRARY — COMPLETE CASEGOODS SANS DESIGN
# ==============================================================================

@dataclass
class GlyphDef:
    path: Optional[pathops.Path]
    advance: float
    lsb_override: Optional[float] = None  # If None, auto-place using lsb


def fit_glyph(p: Optional[pathops.Path], lsb: float, rsb: float) -> GlyphDef:
    """Shift path so minX == lsb, compute advance = width + lsb + rsb."""
    if p is None:
        return GlyphDef(None, round(lsb + rsb))
    x0, y0, x1, y1 = p_bounds(p)
    shifted = p_translate(p, lsb - x0, 0.0)
    adv = round((x1 - x0) + lsb + rsb)
    return GlyphDef(shifted, adv)


def fit_tabular(p: pathops.Path, advance: float) -> GlyphDef:
    """Center glyph horizontally inside a fixed tabular advance width."""
    x0, y0, x1, y1 = p_bounds(p)
    w = x1 - x0
    dx = (advance - w) * 0.5 - x0
    return GlyphDef(p_translate(p, dx, 0.0), round(advance))


def build_all_glyphs(w: WeightSpec) -> Dict[str, GlyphDef]:
    sw = w.sw
    sh = w.sh
    K = w.kappa
    sbS = w.sb_straight
    sbR = w.sb_round
    sbO = sbR * 0.92   # Open side (e.g. right of C, E, F, c, r)
    sbD = sbR * 0.58   # Diagonal corner side (A, V, W, Y, v, w, y)

    # Diagonal stroke perpendicular thickness (slightly lighter so diagonals match vertical visual weight)
    sd = sw * 0.96
    sd_steep = sw * 0.92

    glyphs: Dict[str, GlyphDef] = {}

    # ------------------------------------------------------------------
    # .notdef & space
    # ------------------------------------------------------------------
    notdef_outer = rect(60, 0, 540, CAP)
    notdef_inner = rect(60 + sw, sh, 540 - sw, CAP - sh)
    glyphs[".notdef"] = GlyphDef(p_diff(notdef_outer, notdef_inner), 600)
    glyphs["space"] = GlyphDef(None, round(275 + sw * 0.35))

    # ------------------------------------------------------------------
    # UPPERCASE A - Z
    # ------------------------------------------------------------------

    # A — crisp architectural flat-mitered apex, optically poised crossbar
    A_w = 640 + sw * 0.45
    A_apex_w = sw * 1.02
    A_left = diag_bar(0, 0, A_w * 0.5 - A_apex_w * 0.03, CAP, sw * 1.03, mode="horiz", clip_y0=0, clip_y1=CAP)
    A_right = diag_bar(A_w, 0, A_w * 0.5 + A_apex_w * 0.03, CAP, sw * 1.03, mode="horiz", clip_y0=0, clip_y1=CAP)
    bar_y = 228
    bar_t = bar_y / CAP
    bx0 = (A_w * 0.5) * bar_t
    bx1 = A_w - bx0
    A_bar = rect(bx0, bar_y, bx1, bar_y + sh)
    glyphs["A"] = fit_glyph(p_union([A_left, A_right, A_bar]), sbD, sbD)

    def d_bowl(y0: float, y1: float, w_tot: float, rx_ratio: float = 1.05) -> pathops.Path:
        """100% seamless architectural D-bowl from x=0 to x=w_tot, y=y0..y1 (outer UNION minus inner)."""
        ry = (y1 - y0) * 0.5
        cy = (y0 + y1) * 0.5
        rx = min(ry * rx_ratio, w_tot - sw * 0.8)
        cx = w_tot - rx
        outer = p_union([
            rect(0, y0, cx + 1, y1),
            p_intersect(ellipse(cx, cy, rx, ry, kappa=K), rect(cx - 1, y0 - 2, w_tot + 5, y1 + 2)),
        ])
        iry = max(4.0, ry - sh)
        irx = max(4.0, rx - sw)
        ratio = min(sw / max(rx, 1.0), sh / max(ry, 1.0))
        ik = max(0.545, K - ratio * 0.045)
        inner_x1 = cx
        inner = p_union([
            rect(sw, y0 + sh, max(sw + 1, inner_x1 + 1), y1 - sh),
            p_intersect(ellipse(cx, cy, irx, iry, kappa=ik), rect(cx - 1, y0 + sh - 2, w_tot, y1 - sh + 2)),
        ])
        return p_diff(outer, inner)

    # B — geometric stacked D-bowls (refined upper/lower poise)
    B_mid = 368
    B_w_top = 468 + sw * 0.46
    B_w_bot = 502 + sw * 0.50
    b_top = d_bowl(B_mid - sh * 0.5, CAP, B_w_top, rx_ratio=1.06)
    b_bot = d_bowl(0, B_mid + sh * 0.5, B_w_bot, rx_ratio=1.06)
    glyphs["B"] = fit_glyph(p_union([b_top, b_bot]), sbS, sbR)

    # C — airy near-circular superellipse with generous open architectural aperture
    C_rx = 345 + sw * 0.12
    C_ry = CAP * 0.5 + OS
    C_path = arc_ring(C_rx, CAP * 0.5, C_rx, C_ry, sw, sh, kappa=K, cut_a0=-38, cut_a1=38)
    glyphs["C"] = fit_glyph(C_path, sbR, sbO * 0.85)

    # D — crisp stem + seamless superellipse D-bowl
    D_w = 575 + sw * 0.36
    glyphs["D"] = fit_glyph(d_bowl(0, CAP, D_w, rx_ratio=1.04), sbS, sbR)

    # E — architectural Bauhaus proportions (optical midline at 364)
    E_w = 455 + sw * 0.32
    E_path = p_union([
        rect(0, 0, sw, CAP),
        rect(0, CAP - sh, E_w, CAP),
        rect(0, 364 - sh * 0.5, E_w * 0.88, 364 + sh * 0.5),
        rect(0, 0, E_w, sh),
    ])
    glyphs["E"] = fit_glyph(E_path, sbS, sbO)

    # F — optical midline at 364
    F_w = 440 + sw * 0.30
    F_path = p_union([
        rect(0, 0, sw, CAP),
        rect(0, CAP - sh, F_w, CAP),
        rect(0, 364 - sh * 0.5, F_w * 0.86, 364 + sh * 0.5),
    ])
    glyphs["F"] = fit_glyph(F_path, sbS, sbO * 0.8)

    # G — SIGNATURE CASEGOODS GLYPH: circular superellipse + crisp CG mortise crossbar at exact midline!
    G_rx = 350 + sw * 0.12
    G_ry = CAP * 0.5 + OS
    G_cx = G_rx
    G_cy = CAP * 0.5
    G_ring = arc_ring(G_cx, G_cy, G_rx, G_ry, sw, sh, kappa=K, cut_a0=-14, cut_a1=38)
    G_bar_y = 350
    G_right_x = G_cx + G_rx
    G_hbar = rect(G_cx + 6, G_bar_y - sh * 0.5, G_right_x, G_bar_y + sh * 0.5)
    G_vdrop = p_intersect(
        rect(G_right_x - sw, G_cy - G_ry * 0.65, G_right_x, G_bar_y + sh * 0.5),
        ellipse(G_cx, G_cy, G_rx, G_ry, kappa=K)
    )
    G_path = p_union([G_ring, G_hbar, G_vdrop])
    glyphs["G"] = fit_glyph(G_path, sbR, sbR * 0.95)

    # H — optical midline at 364
    H_w = 535 + sw * 0.45
    H_path = p_union([
        rect(0, 0, sw, CAP),
        rect(H_w - sw, 0, H_w, CAP),
        rect(0, 364 - sh * 0.5, H_w, 364 + sh * 0.5),
    ])
    glyphs["H"] = fit_glyph(H_path, sbS, sbS)

    # I
    glyphs["I"] = fit_glyph(rect(0, 0, sw, CAP), sbS * 1.05, sbS * 1.05)

    # J — sweeping circular lower hook (matching "Josh Heinke" business card elegance!)
    J_rx = 195 + sw * 0.25
    J_ry = 208 + OS
    J_cx = J_rx
    J_cy = J_ry - OS
    J_stem = rect(J_cx + J_rx - sw, J_cy, J_cx + J_rx, CAP)
    J_hook = p_intersect(
        ellipse_ring(J_cx, J_cy, J_rx, J_ry, sw, sh, kappa=K),
        rect(-50, -30, J_cx + J_rx + 5, J_cy + 1)
    )
    J_hook = p_diff(J_hook, wedge_cut(J_cx, J_cy, 175, 205))
    glyphs["J"] = fit_glyph(p_union([J_stem, J_hook]), sbR * 0.85, sbS)

    # K — precision architectural diagonal joinery (zero overhang at stem/leg junction)
    K_w = 520 + sw * 0.45
    K_stem = rect(0, 0, sw, CAP)
    K_up = diag_bar(sw * 0.65, 258, K_w - sw * 0.45, CAP, sw * 1.03, mode="horiz", clip_y0=225, clip_y1=CAP, clip_x0=0)
    # Compute exact point on K_up centerline at y=385 so K_lo springs cleanly with zero stub
    k_t = (385.0 - 258.0) / (CAP - 258.0)
    k_jx = sw * 0.65 + (K_w - sw * 0.45 - sw * 0.65) * k_t
    K_lo = diag_bar(k_jx, 385, K_w, 0, sw * 1.06, mode="horiz", clip_y0=0, clip_y1=395)
    glyphs["K"] = fit_glyph(p_union([K_stem, K_up, K_lo]), sbS, sbD * 1.1)

    # L
    L_w = 435 + sw * 0.30
    glyphs["L"] = fit_glyph(p_union([rect(0, 0, sw, CAP), rect(0, 0, L_w, sh)]), sbS, sbO * 0.65)

    # M — vertical architectural outer legs + crisp mitered central V
    M_w = 670 + sw * 0.75
    M_mid = M_w * 0.5
    M_vbot = 22 + sw * 0.22
    M_left = rect(0, 0, sw, CAP)
    M_right = rect(M_w - sw, 0, M_w, CAP)
    M_d1 = diag_bar(sw * 0.46, CAP, M_mid, M_vbot, sw * 1.00, mode="horiz", clip_y0=M_vbot, clip_y1=CAP)
    M_d2 = diag_bar(M_w - sw * 0.46, CAP, M_mid, M_vbot, sw * 1.00, mode="horiz", clip_y0=M_vbot, clip_y1=CAP)
    M_diags = p_intersect(p_union([M_d1, M_d2]), rect(0, M_vbot, M_w, CAP))
    glyphs["M"] = fit_glyph(p_union([M_left, M_right, M_diags]), sbS, sbS)

    # N — vertical architectural stems + clean diagonal with generous inner counters
    N_w = 560 + sw * 0.55
    N_left = rect(0, 0, sw, CAP)
    N_right = rect(N_w - sw, 0, N_w, CAP)
    N_diag = diag_bar(sw * 0.50, CAP, N_w - sw * 0.50, 0, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=CAP)
    N_diag = p_intersect(N_diag, rect(0, 0, N_w, CAP))
    glyphs["N"] = fit_glyph(p_union([N_left, N_right, N_diag]), sbS, sbS)

    # O — signature airy superellipse
    O_rx = 350 + sw * 0.14
    O_ry = CAP * 0.5 + OS
    glyphs["O"] = fit_glyph(ellipse_ring(O_rx, CAP * 0.5, O_rx, O_ry, sw, sh, kappa=K), sbR, sbR)

    # P — seamless geometric top bowl
    P_mid = 300
    P_w = 482 + sw * 0.44
    P_bowl = d_bowl(P_mid, CAP, P_w, rx_ratio=1.06)
    P_path = p_union([rect(0, 0, sw, CAP), P_bowl])
    glyphs["P"] = fit_glyph(P_path, sbS, sbR * 0.9)

    # Q — O + crisp 45° architectural CAD section-cut tail (zero XOR overlap!)
    Q_ring = ellipse_ring(O_rx, CAP * 0.5, O_rx, O_ry, sw, sh, kappa=K)
    Q_tail = diag_bar(O_rx + 125, 198, O_rx + 324, -18, sw * 0.86, mode="perp")
    glyphs["Q"] = fit_glyph(p_union([Q_ring, Q_tail]), sbR, sbR * 0.85)

    # R — P bowl + crisp straight architectural leg (flush underside spring point)
    R_leg = diag_bar(P_w * 0.62, P_mid + sh * 0.48, P_w + 18, 0, sw * 1.05, mode="horiz", clip_y0=0, clip_y1=P_mid + sh * 0.65)
    glyphs["R"] = fit_glyph(p_union([P_path, R_leg]), sbS, sbD * 1.15)

    # S — smooth elliptical-nib geometric S with rounder bowls & airy open terminals
    S_w = 458 + sw * 0.58
    S_cx = S_w * 0.5
    S_top = CAP + OS - sh * 0.5
    S_bot = -OS + sh * 0.5
    S_mid = CAP * 0.525
    S_lx_top = sw * 0.5 + 20
    S_rx_top = S_w - sw * 0.5 - 12
    S_lx_bot = sw * 0.5
    S_rx_bot = S_w - sw * 0.5
    S_segs = [
        cubic_from_pts_tans(
            (S_rx_top - 10, CAP - 88), unit(-0.76, 0.65),
            (S_cx + 6, S_top), (-1.0, 0.0),
            66, 98
        ),
        cubic_from_pts_tans(
            (S_cx + 6, S_top), (-1.0, 0.0),
            (S_lx_top, S_mid + (S_top - S_mid) * 0.49), (0.0, -1.0),
            116, 86
        ),
        cubic_from_pts_tans(
            (S_lx_top, S_mid + (S_top - S_mid) * 0.49), (0.0, -1.0),
            (S_cx, S_mid), unit(0.93, -0.37),
            92, 92
        ),
        cubic_from_pts_tans(
            (S_cx, S_mid), unit(0.93, -0.37),
            (S_rx_bot, S_bot + (S_mid - S_bot) * 0.47), (0.0, -1.0),
            98, 98
        ),
        cubic_from_pts_tans(
            (S_rx_bot, S_bot + (S_mid - S_bot) * 0.47), (0.0, -1.0),
            (S_cx - 6, S_bot), (-1.0, 0.0),
            102, 122
        ),
        cubic_from_pts_tans(
            (S_cx - 6, S_bot), (-1.0, 0.0),
            (S_lx_bot + 8, 94), unit(-0.74, 0.67),
            108, 70
        ),
    ]
    S_path = stroke_cubic_chain(S_segs, sw, sh, subdivs=10)
    glyphs["S"] = fit_glyph(S_path, sbR * 0.95, sbR * 0.95)

    # T
    T_w = 520 + sw * 0.35
    T_path = p_union([
        rect(0, CAP - sh, T_w, CAP),
        rect(T_w * 0.5 - sw * 0.5, 0, T_w * 0.5 + sw * 0.5, CAP),
    ])
    glyphs["T"] = fit_glyph(T_path, sbD * 0.9, sbD * 0.9)

    # U — vertical stems into superellipse bottom arch
    U_w = 530 + sw * 0.45
    U_rx = U_w * 0.5
    U_ry = 265 + OS
    U_cy = U_ry - OS
    U_arc = p_intersect(
        ellipse_ring(U_rx, U_cy, U_rx, U_ry, sw, sh, kappa=K),
        rect(-10, -30, U_w + 10, U_cy + 1)
    )
    U_path = p_union([
        rect(0, U_cy, sw, CAP),
        rect(U_w - sw, U_cy, U_w, CAP),
        U_arc,
    ])
    glyphs["U"] = fit_glyph(U_path, sbS, sbS)

    # V — crisp mitered architectural V
    V_w = 625 + sw * 0.45
    V_apex_w = sw * 1.02
    V_l = diag_bar(0, CAP, V_w * 0.5 - V_apex_w * 0.03, 0, sw * 1.03, mode="horiz", clip_y0=0, clip_y1=CAP)
    V_r = diag_bar(V_w, CAP, V_w * 0.5 + V_apex_w * 0.03, 0, sw * 1.03, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["V"] = fit_glyph(p_union([V_l, V_r]), sbD, sbD)

    # W — full cap-height center peak geometric W
    W_w = 885 + sw * 0.72
    W_q = W_w * 0.25
    W_mid_y = CAP if sw < 85 else CAP - 12
    W_s1 = diag_bar(0, CAP, W_q, 0, sw * 0.99, mode="horiz", clip_y0=0, clip_y1=CAP)
    W_s2 = diag_bar(W_q, 0, W_w * 0.5, W_mid_y, sw * 0.96, mode="horiz", clip_y0=0, clip_y1=W_mid_y)
    W_s3 = diag_bar(W_w * 0.5, W_mid_y, W_w - W_q, 0, sw * 0.96, mode="horiz", clip_y0=0, clip_y1=W_mid_y)
    W_s4 = diag_bar(W_w - W_q, 0, W_w, CAP, sw * 0.99, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["W"] = fit_glyph(p_union([W_s1, W_s2, W_s3, W_s4]), sbD, sbD)

    # X
    X_w = 550 + sw * 0.48
    X_1 = diag_bar(sw * 0.5, CAP, X_w - sw * 0.5, 0, sw * 1.06, mode="horiz", clip_y0=0, clip_y1=CAP)
    X_2 = diag_bar(X_w - sw * 0.5, CAP, sw * 0.5, 0, sw * 1.06, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["X"] = fit_glyph(p_union([X_1, X_2]), sbD, sbD)

    # Y — crisp narrow-crotch architectural Y
    Y_w = 570 + sw * 0.45
    Y_mid = 330
    Y_cx = Y_w * 0.5
    Y_stem = rect(Y_cx - sw * 0.5, 0, Y_cx + sw * 0.5, Y_mid + sh * 0.15)
    Y_l = diag_bar(sw * 0.46, CAP, Y_cx - sw * 0.02, Y_mid - sw * 0.05, sw * 1.02, mode="horiz", clip_y0=Y_mid - sw * 0.10, clip_y1=CAP)
    Y_r = diag_bar(Y_w - sw * 0.46, CAP, Y_cx + sw * 0.02, Y_mid - sw * 0.05, sw * 1.02, mode="horiz", clip_y0=Y_mid - sw * 0.10, clip_y1=CAP)
    glyphs["Y"] = fit_glyph(p_union([Y_stem, Y_l, Y_r]), sbD * 0.9, sbD * 0.9)

    # Z
    Z_w = 500 + sw * 0.35
    Z_top = rect(0, CAP - sh, Z_w, CAP)
    Z_bot = rect(0, 0, Z_w, sh)
    Z_diag = diag_bar(Z_w - sw * 0.56, CAP - sh * 0.45, sw * 0.56, sh * 0.45, sw * 1.08, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["Z"] = fit_glyph(p_union([Z_top, Z_bot, Z_diag]), sbO * 0.9, sbO * 0.9)

    # ------------------------------------------------------------------
    # LOWERCASE a - z  (THE CORE OF "casegoods — handcrafted in omaha")
    # ------------------------------------------------------------------
    bowl_rx = 250 + sw * 0.12
    bowl_ry = XHT * 0.5 + OS
    bowl_cy = XHT * 0.5

    # o — pure airy architectural superellipse
    o_path = ellipse_ring(bowl_rx, bowl_cy, bowl_rx, bowl_ry, sw, sh, kappa=K)
    glyphs["o"] = fit_glyph(o_path, sbR, sbR)

    # Helper: clean circular bowl joined seamlessly with a straight stem (ZERO coincident-edge winding artifacts!)
    def bowl_stem(rx: float, stem_rect: pathops.Path) -> pathops.Path:
        outer = p_union([ellipse(rx, bowl_cy, rx, bowl_ry, kappa=K), stem_rect])
        irx = max(4.0, rx - sw)
        iry = max(4.0, bowl_ry - sh)
        ratio = min(sw / max(rx, 1.0), sh / max(bowl_ry, 1.0))
        ik = max(0.545, K - ratio * 0.045)
        inner = ellipse(rx, bowl_cy, irx, iry, kappa=ik)
        return p_diff(outer, inner)

    # a — 1-story geometric circle + straight right stem (iconic wordmark 'a')
    a_rx = 244 + sw * 0.12
    a_stem = rect(a_rx * 2 - sw, 0, a_rx * 2, XHT)
    glyphs["a"] = fit_glyph(bowl_stem(a_rx, a_stem), sbR, sbS * 0.90)

    # b — ascender stem + circular bowl
    b_stem = rect(0, 0, sw, ASC)
    glyphs["b"] = fit_glyph(bowl_stem(a_rx, b_stem), sbS * 0.94, sbR)

    # d — circular bowl + ascender stem
    d_stem = rect(a_rx * 2 - sw, 0, a_rx * 2, ASC)
    glyphs["d"] = fit_glyph(bowl_stem(a_rx, d_stem), sbR, sbS * 0.94)

    # p — descender stem + circular bowl
    p_stem = rect(0, DESC, sw, XHT)
    glyphs["p"] = fit_glyph(bowl_stem(a_rx, p_stem), sbS * 0.94, sbR)

    # q — circular bowl + descender stem
    q_stem = rect(a_rx * 2 - sw, DESC, a_rx * 2, XHT)
    glyphs["q"] = fit_glyph(bowl_stem(a_rx, q_stem), sbR, sbS * 0.94)

    # c — airy open circular superellipse
    c_rx = 246 + sw * 0.12
    c_path = arc_ring(c_rx, bowl_cy, c_rx, bowl_ry, sw, sh, kappa=K, cut_a0=-38, cut_a1=38)
    glyphs["c"] = fit_glyph(c_path, sbR, sbO * 0.85)

    # e — airy circular superellipse with architectural horizontal crossbar (optical midline 264)
    e_rx = 248 + sw * 0.12
    e_bar_y = 264
    e_ring = arc_ring(e_rx, bowl_cy, e_rx, bowl_ry, sw, sh, kappa=K, cut_a0=-36, cut_a1=0)
    e_bar = p_intersect(
        rect(0, e_bar_y - sh * 0.5, e_rx * 2, e_bar_y + sh * 0.5),
        ellipse(e_rx, bowl_cy, e_rx, bowl_ry, kappa=K)
    )
    glyphs["e"] = fit_glyph(p_union([e_ring, e_bar]), sbR, sbR * 0.92)

    # g — SIGNATURE CASEGOODS WORDMARK 'g':
    #     seamless bowl+stem + sweeping circular descender loop + razor-clean 45° architectural ear!
    g_rx = 244 + sw * 0.12
    g_loop_ry = 195 + OS * 0.5
    g_loop_rx = g_rx * 0.94
    g_loop_cx = g_rx * 2 - g_loop_rx
    g_loop_cy = DESC + g_loop_ry - OS * 0.5
    g_stem = rect(g_rx * 2 - sw, g_loop_cy, g_rx * 2, XHT)
    g_upper = bowl_stem(g_rx, g_stem)
    g_loop = p_intersect(
        ellipse_ring(g_loop_cx, g_loop_cy, g_loop_rx, g_loop_ry, sw, sh, kappa=K),
        rect(-50, DESC - 30, g_rx * 2 + 5, g_loop_cy + 1)
    )
    g_loop = p_diff(g_loop, wedge_cut(g_loop_cx, g_loop_cy, 175, 214))
    # Crisp 45° Casegoods architectural ear projecting cleanly outward only (zero inner-counter intrusion!)
    ear_x0 = g_rx * 2 - sw * 0.50
    ear_y0 = XHT - sh * 0.50
    ear_len = 46 + sw * 0.14
    g_ear_raw = diag_bar(
        ear_x0 - 8, ear_y0 - 8,
        ear_x0 + ear_len * 0.707, ear_y0 + ear_len * 0.707,
        sw * 0.84, mode="perp"
    )
    # Clip inner bowl cavity back out so the ear never peeks into the upper counter
    g_irx = max(4.0, g_rx - sw)
    g_iry = max(4.0, bowl_ry - sh)
    g_ik = max(0.545, K - min(sw / g_rx, sh / bowl_ry) * 0.045)
    g_ear = p_diff(g_ear_raw, ellipse(g_rx, bowl_cy, g_irx, g_iry, kappa=g_ik))
    glyphs["g"] = fit_glyph(p_union([g_upper, g_loop, g_ear]), sbR, sbS * 0.64)

    # f — graceful open circular hook + clean crossbar
    f_hook_rx = 128 + sw * 0.35
    f_hook_ry = 135 + OS * 0.5
    f_cx = f_hook_rx
    f_cy = ASC - f_hook_ry + OS * 0.5
    f_stem = rect(0, 0, sw, f_cy)
    f_hook = p_intersect(
        ellipse_ring(f_cx, f_cy, f_hook_rx, f_hook_ry, sw, sh, kappa=K),
        rect(-10, f_cy - 1, f_cx + f_hook_rx + 10, ASC + 30)
    )
    f_hook = p_diff(f_hook, wedge_cut(f_cx, f_cy, -10, 38))
    f_bar = rect(-52 - sw * 0.15, XHT - sh, f_cx + f_hook_rx * 0.80, XHT)
    glyphs["f"] = fit_glyph(p_union([f_stem, f_hook, f_bar]), sbO * 0.45, sbO * 0.55)

    # h, n, m, u — shared precision arch geometry!
    arch_w = 430 + sw * 0.45
    arch_rx = arch_w * 0.5
    arch_ry = 212 + OS
    arch_cy = XHT + OS - arch_ry

    def make_arch(w_tot: float, r_y: float) -> pathops.Path:
        rx = w_tot * 0.5
        cy = XHT + OS - r_y
        top = p_intersect(
            ellipse_ring(rx, cy, rx, r_y, sw, sh, kappa=K),
            rect(-5, cy - 1, w_tot + 5, XHT + OS + 10)
        )
        return p_union([
            top,
            rect(w_tot - sw, 0, w_tot, cy + 1),
        ])

    # n
    n_arch = make_arch(arch_w, arch_ry)
    n_stem = rect(0, 0, sw, XHT)
    glyphs["n"] = fit_glyph(p_union([n_stem, n_arch]), sbS, sbS * 0.96)

    # h
    h_stem = rect(0, 0, sw, ASC)
    glyphs["h"] = fit_glyph(p_union([h_stem, n_arch]), sbS, sbS * 0.96)

    # m — double harmonized architectural arches with generous counters
    m_aw = 394 + sw * 0.46
    m_ry = 204 + OS
    m_arch1 = make_arch(m_aw, m_ry)
    m_arch2 = p_translate(make_arch(m_aw, m_ry), m_aw - sw, 0)
    m_stem = rect(0, 0, sw, XHT)
    glyphs["m"] = fit_glyph(p_union([m_stem, m_arch1, m_arch2]), sbS, sbS * 0.96)

    # u — clean architectural U arch
    u_cy = arch_ry - OS
    u_arc = p_intersect(
        ellipse_ring(arch_rx, u_cy, arch_rx, arch_ry, sw, sh, kappa=K),
        rect(-5, -OS - 10, arch_w + 5, u_cy + 1)
    )
    u_path = p_union([
        rect(0, u_cy - 1, sw, XHT),
        rect(arch_w - sw, 0, arch_w, XHT),
        u_arc,
    ])
    glyphs["u"] = fit_glyph(u_path, sbS * 0.96, sbS)

    # i & l — optically proportioned architectural circular dot (~1.25x stem)
    dot_r = sw * 0.56 + 4.5
    dot_cy = 626 + sw * 0.14
    i_stem = rect(0, 0, sw, XHT)
    i_dot = ellipse(sw * 0.5, dot_cy, dot_r, dot_r, kappa=0.56)
    glyphs["i"] = fit_glyph(p_union([i_stem, i_dot]), sbS * 0.98, sbS * 0.98)

    glyphs["l"] = fit_glyph(rect(0, 0, sw, ASC), sbS * 0.98, sbS * 0.98)

    # j — descender circular hook + optically proportioned dot
    j_rx = 115 + sw * 0.35
    j_ry = 128 + OS * 0.5
    j_cx = j_rx
    j_cy = DESC + j_ry - OS * 0.5
    j_stem_x = j_cx + j_rx - sw
    j_stem = rect(j_stem_x, j_cy, j_stem_x + sw, XHT)
    j_hook = p_intersect(
        ellipse_ring(j_cx, j_cy, j_rx, j_ry, sw, sh, kappa=K),
        rect(-10, DESC - 20, j_stem_x + sw + 5, j_cy + 1)
    )
    j_hook = p_diff(j_hook, wedge_cut(j_cx, j_cy, 175, 216))
    j_dot = ellipse(j_stem_x + sw * 0.5, dot_cy, dot_r, dot_r, kappa=0.56)
    glyphs["j"] = fit_glyph(p_union([j_stem, j_hook, j_dot]), sbO * 0.35, sbS * 0.96)

    # k — full ascender stem + clean crisp diagonals (exact tangent spring point, zero stub)
    k_w = 400 + sw * 0.48
    k_stem = rect(0, 0, sw, ASC)
    k_up = diag_bar(sw * 0.65, 168, k_w - sw * 0.42, XHT, sw * 1.01, mode="horiz", clip_y0=140, clip_y1=XHT, clip_x0=0)
    kl_t = (282.0 - 168.0) / (XHT - 168.0)
    kl_jx = sw * 0.65 + (k_w - sw * 0.42 - sw * 0.65) * kl_t
    k_lo = diag_bar(kl_jx, 282, k_w, 0, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=292)
    glyphs["k"] = fit_glyph(p_union([k_stem, k_up, k_lo]), sbS, sbD * 1.05)

    # r — clean architectural stem + crisp open top shoulder arc
    r_rx = 165 + sw * 0.30
    r_ry = 185 + OS
    r_cy = XHT + OS - r_ry
    r_stem = rect(0, 0, sw, XHT)
    r_arc = p_intersect(
        ellipse_ring(r_rx, r_cy, r_rx, r_ry, sw, sh, kappa=K),
        rect(0, r_cy, r_rx + r_rx * 0.68, XHT + OS + 10)
    )
    r_arc = p_diff(r_arc, wedge_cut(r_rx, r_cy, -10, 56))
    glyphs["r"] = fit_glyph(p_union([r_stem, r_arc]), sbS, sbO * 0.52)

    # s — harmonious airy geometric lowercase 's' with rounder bowls & open architectural terminals
    s_w = 366 + sw * 0.54
    s_cx = s_w * 0.5
    s_top = XHT + OS - sh * 0.5
    s_bot = -OS + sh * 0.5
    s_mid = XHT * 0.52
    s_lx_top = sw * 0.5 + 15
    s_rx_top = s_w - sw * 0.5 - 9
    s_lx_bot = sw * 0.5
    s_rx_bot = s_w - sw * 0.5
    s_segs = [
        cubic_from_pts_tans(
            (s_rx_top - 8, XHT - 64), unit(-0.76, 0.65),
            (s_cx + 5, s_top), (-1.0, 0.0),
            50, 76
        ),
        cubic_from_pts_tans(
            (s_cx + 5, s_top), (-1.0, 0.0),
            (s_lx_top, s_mid + (s_top - s_mid) * 0.49), (0.0, -1.0),
            92, 62
        ),
        cubic_from_pts_tans(
            (s_lx_top, s_mid + (s_top - s_mid) * 0.49), (0.0, -1.0),
            (s_cx, s_mid), unit(0.92, -0.39),
            66, 70
        ),
        cubic_from_pts_tans(
            (s_cx, s_mid), unit(0.92, -0.39),
            (s_rx_bot, s_bot + (s_mid - s_bot) * 0.47), (0.0, -1.0),
            74, 74
        ),
        cubic_from_pts_tans(
            (s_rx_bot, s_bot + (s_mid - s_bot) * 0.47), (0.0, -1.0),
            (s_cx - 5, s_bot), (-1.0, 0.0),
            74, 96
        ),
        cubic_from_pts_tans(
            (s_cx - 5, s_bot), (-1.0, 0.0),
            (s_lx_bot + 6, 68), unit(-0.74, 0.67),
            82, 50
        ),
    ]
    s_path = stroke_cubic_chain(s_segs, sw, sh, subdivs=10)
    glyphs["s"] = fit_glyph(s_path, sbR * 0.90, sbR * 0.90)

    # t — clean architectural top stem + open circular foot + crossbar at XHT
    t_top = 628
    t_rx = 122 + sw * 0.34
    t_ry = 126 + OS * 0.5
    t_cx = t_rx
    t_cy = t_ry - OS * 0.5
    t_stem = rect(0, t_cy, sw, t_top)
    t_foot = p_intersect(
        ellipse_ring(t_cx, t_cy, t_rx, t_ry, sw, sh, kappa=K),
        rect(-5, -30, t_cx + t_rx + 5, t_cy + 1)
    )
    t_foot = p_diff(t_foot, wedge_cut(t_cx, t_cy, -36, 15))
    t_bar = rect(-62 - sw * 0.16, XHT - sh, t_cx + t_rx * 0.76, XHT)
    glyphs["t"] = fit_glyph(p_union([t_stem, t_foot, t_bar]), sbO * 0.55, sbO * 0.65)

    # v
    v_w = 450 + sw * 0.45
    v_l = diag_bar(0, XHT, v_w * 0.5 - sw * 0.03, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=XHT)
    v_r = diag_bar(v_w, XHT, v_w * 0.5 + sw * 0.03, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=XHT)
    glyphs["v"] = fit_glyph(p_union([v_l, v_r]), sbD, sbD)

    # w — full x-height center peak geometric w
    w_w = 665 + sw * 0.72
    w_q = w_w * 0.25
    w_mid_y = XHT if sw < 85 else XHT - 8
    w_1 = diag_bar(0, XHT, w_q, 0, sw * 0.99, mode="horiz", clip_y0=0, clip_y1=XHT)
    w_2 = diag_bar(w_q, 0, w_w * 0.5, w_mid_y, sw * 0.95, mode="horiz", clip_y0=0, clip_y1=w_mid_y)
    w_3 = diag_bar(w_w * 0.5, w_mid_y, w_w - w_q, 0, sw * 0.95, mode="horiz", clip_y0=0, clip_y1=w_mid_y)
    w_4 = diag_bar(w_w - w_q, 0, w_w, XHT, sw * 0.99, mode="horiz", clip_y0=0, clip_y1=XHT)
    glyphs["w"] = fit_glyph(p_union([w_1, w_2, w_3, w_4]), sbD, sbD)

    # x
    x_w = 415 + sw * 0.48
    x_1 = diag_bar(sw * 0.5, XHT, x_w - sw * 0.5, 0, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=XHT)
    x_2 = diag_bar(x_w - sw * 0.5, XHT, sw * 0.5, 0, sw * 1.04, mode="horiz", clip_y0=0, clip_y1=XHT)
    glyphs["x"] = fit_glyph(p_union([x_1, x_2]), sbD, sbD)

    # y — clean geometric diagonal 'y' meeting flush at baseline
    y_w = 448 + sw * 0.45
    y_l = diag_bar(0, XHT, y_w * 0.495, 0, sw * 1.02, mode="horiz", clip_y0=0, clip_y1=XHT)
    y_r = diag_bar(y_w, XHT, y_w * 0.495 - 98, DESC, sw * 1.02, mode="horiz", clip_y0=DESC, clip_y1=XHT)
    glyphs["y"] = fit_glyph(p_union([y_l, y_r]), sbD, sbD)

    # z
    z_w = 385 + sw * 0.35
    z_top = rect(0, XHT - sh, z_w, XHT)
    z_bot = rect(0, 0, z_w, sh)
    z_diag = diag_bar(z_w - sw * 0.55, XHT - sh * 0.45, sw * 0.55, sh * 0.45, sw * 1.08, mode="horiz", clip_y0=0, clip_y1=XHT)
    glyphs["z"] = fit_glyph(p_union([z_top, z_bot, z_diag]), sbO * 0.85, sbO * 0.85)

    # ------------------------------------------------------------------
    # TABULAR LINING NUMERALS 0 - 9 (Engineered for Rhino CAD Shop Drawings!)
    # ------------------------------------------------------------------
    NADV = w.num_advance

    # 0 — refined architectural oval (distinct from circular 'O')
    n0_rx = 232 + sw * 0.14
    n0_ry = CAP * 0.5 + OS
    glyphs["zero"] = fit_tabular(ellipse_ring(n0_rx, CAP * 0.5, n0_rx, n0_ry, sw, sh, kappa=K), NADV)

    # 1 — clean architectural stem + crisp 45° top flag
    n1_stem = rect(165, 0, 165 + sw, CAP)
    n1_flag = diag_bar(165 + sw * 0.5, CAP - sh * 0.48, 38, CAP - 122, sh * 0.94, mode="perp", clip_y1=CAP, clip_x1=165 + sw)
    glyphs["one"] = fit_tabular(p_union([n1_stem, n1_flag]), NADV)

    # 2 — circular top arch flowing into crisp straight CAD diagonal + flat foot
    n2_w = 435 + sw * 0.42
    n2_cx = n2_w * 0.48
    n2_top = CAP + OS - sh * 0.5
    n2_arch_cy = CAP - 188
    n2_segs = [
        cubic_from_pts_tans(
            (sw * 0.5 + 12, n2_arch_cy + 15), unit(0.08, 0.996),
            (n2_cx, n2_top), (1.0, 0.0),
            115, 115
        ),
        cubic_from_pts_tans(
            (n2_cx, n2_top), (1.0, 0.0),
            (n2_w - sw * 0.5, n2_arch_cy + 5), (0.0, -1.0),
            122, 108
        ),
        cubic_from_pts_tans(
            (n2_w - sw * 0.5, n2_arch_cy + 5), (0.0, -1.0),
            (sw * 0.52, sh * 0.52), unit(-0.75, -0.66),
            152, 172
        ),
    ]
    n2_curve = p_intersect(stroke_cubic_chain(n2_segs, sw, sh, subdivs=10), rect(0, 0, n2_w + 50, CAP + 50))
    n2_foot = rect(0, 0, n2_w, sh)
    glyphs["two"] = fit_tabular(p_union([n2_curve, n2_foot]), NADV)

    # 3 — crisp double geometric arcs with clean mid-waist
    n3_w = 435 + sw * 0.45
    n3_cx = n3_w * 0.47
    n3_top = CAP + OS - sh * 0.5
    n3_bot = -OS + sh * 0.5
    n3_mid = CAP * 0.525
    n3_segs_top = [
        cubic_from_pts_tans(
            (sw * 0.5 + 24, CAP - 120), unit(0.54, 0.84),
            (n3_cx, n3_top), (1.0, 0.0),
            70, 102
        ),
        cubic_from_pts_tans(
            (n3_cx, n3_top), (1.0, 0.0),
            (n3_w - sw * 0.5 - 14, n3_mid + (n3_top - n3_mid) * 0.5), (0.0, -1.0),
            115, 92
        ),
        cubic_from_pts_tans(
            (n3_w - sw * 0.5 - 14, n3_mid + (n3_top - n3_mid) * 0.5), (0.0, -1.0),
            (n3_cx - 16, n3_mid), (-1.0, 0.0),
            92, 110
        ),
    ]
    n3_segs_bot = [
        cubic_from_pts_tans(
            (n3_cx - 16, n3_mid), (1.0, 0.0),
            (n3_w - sw * 0.5, n3_bot + (n3_mid - n3_bot) * 0.5), (0.0, -1.0),
            120, 106
        ),
        cubic_from_pts_tans(
            (n3_w - sw * 0.5, n3_bot + (n3_mid - n3_bot) * 0.5), (0.0, -1.0),
            (n3_cx - 4, n3_bot), (-1.0, 0.0),
            106, 126
        ),
        cubic_from_pts_tans(
            (n3_cx - 4, n3_bot), (-1.0, 0.0),
            (sw * 0.5, 124), unit(-0.54, 0.84),
            114, 74
        ),
    ]
    n3_p = p_union([
        stroke_cubic_chain(n3_segs_top, sw, sh, subdivs=10),
        stroke_cubic_chain(n3_segs_bot, sw, sh, subdivs=10),
    ])
    glyphs["three"] = fit_tabular(n3_p, NADV)

    # 4 — architectural closed-miter CAD '4'
    n4_w = 465 + sw * 0.42
    n4_sx = n4_w - 115 - sw * 0.35
    n4_bar_y = 205
    n4_stem = rect(n4_sx, 0, n4_sx + sw, CAP)
    n4_bar = rect(0, n4_bar_y, n4_w, n4_bar_y + sh)
    n4_diag = diag_bar(n4_sx + sw * 0.45, CAP, sw * 0.45, n4_bar_y + sh * 0.45, sw * 1.04, mode="horiz", clip_y0=n4_bar_y, clip_y1=CAP)
    glyphs["four"] = fit_tabular(p_union([n4_stem, n4_bar, n4_diag]), NADV)

    # 5 — crisp flat top + vertical neck + seamless circular lower bowl (zero neck-shoulder step!)
    n5_w = 435 + sw * 0.45
    n5_nx = 36.0
    n5_top = rect(n5_nx, CAP - sh, n5_w - 28, CAP)
    n5_neck = rect(n5_nx, 386, n5_nx + sw, CAP)
    n5_cx = n5_w - (228 + sw * 0.12)
    n5_segs = [
        cubic_from_pts_tans(
            (n5_nx + sw * 0.5, 386), unit(0.55, 0.835),
            (n5_cx - 4, 434 - sh * 0.5), (1.0, 0.0),
            72, 92
        ),
        cubic_from_pts_tans(
            (n5_cx - 4, 434 - sh * 0.5), (1.0, 0.0),
            (n5_w - sw * 0.5, 212), (0.0, -1.0),
            134, 132
        ),
        cubic_from_pts_tans(
            (n5_w - sw * 0.5, 212), (0.0, -1.0),
            (n5_cx - 12, -OS + sh * 0.5), (-1.0, 0.0),
            132, 132
        ),
        cubic_from_pts_tans(
            (n5_cx - 12, -OS + sh * 0.5), (-1.0, 0.0),
            (sw * 0.5, 118), unit(-0.54, 0.84),
            120, 74
        ),
    ]
    n5_bowl = p_intersect(stroke_cubic_chain(n5_segs, sw, sh, subdivs=10), rect(0, -OS - 5, n5_w + 5, 460))
    glyphs["five"] = fit_tabular(p_union([n5_top, n5_neck, n5_bowl]), NADV)

    # 6 — circular lower bowl + tight smooth tangent geometric spine from bowl left equator to CAP
    n6_rx = 224 + sw * 0.14
    n6_ry = 218 + OS
    n6_cx = n6_rx
    n6_cy = n6_ry - OS
    n6_bowl = ellipse_ring(n6_cx, n6_cy, n6_rx, n6_ry, sw, sh, kappa=K)
    n6_spine_segs = [
        cubic_from_pts_tans(
            (sw * 0.5, n6_cy), (0.0, 1.0),
            (n6_cx + 64, CAP), unit(0.52, 0.854),
            215, 140
        ),
    ]
    n6_spine = p_intersect(stroke_cubic_chain(n6_spine_segs, sw, sh, subdivs=10), rect(-20, n6_cy - 5, n6_rx * 2 + 100, CAP))
    n6_path = p_union([n6_bowl, n6_spine])
    glyphs["six"] = fit_tabular(n6_path, NADV)

    # 9 — optical 180° rotation of 6
    bx0, by0, bx1, by1 = p_bounds(n6_path)
    n9_path = p_rotate(n6_path, 180.0, (bx0 + bx1) * 0.5, CAP * 0.5)
    glyphs["nine"] = fit_tabular(n9_path, NADV)

    # 7 — clean architectural bar + straight diagonal
    n7_w = 435 + sw * 0.35
    n7_top = rect(0, CAP - sh, n7_w, CAP)
    n7_diag = diag_bar(n7_w - sw * 0.52, CAP - sh * 0.35, 118, 0, sw * 1.06, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["seven"] = fit_tabular(p_union([n7_top, n7_diag]), NADV)

    # 8 — stacked balanced circular superellipses (upper 90% width of lower)
    n8_mid = 374
    n8_top_ry = (CAP + OS - n8_mid + sh * 0.5) * 0.5
    n8_top_rx = 204 + sw * 0.14
    n8_bot_ry = (n8_mid + sh * 0.5 + OS) * 0.5
    n8_bot_rx = 226 + sw * 0.14
    n8_cx = n8_bot_rx
    n8_top = ellipse_ring(n8_cx, n8_mid - sh * 0.5 + n8_top_ry, n8_top_rx, n8_top_ry, sw, sh, kappa=K)
    n8_bot = ellipse_ring(n8_cx, -OS + n8_bot_ry, n8_bot_rx, n8_bot_ry, sw, sh, kappa=K)
    glyphs["eight"] = fit_tabular(p_union([n8_top, n8_bot]), NADV)

    # ------------------------------------------------------------------
    # PUNCTUATION, TYPOGRAPHIC & ARCHITECTURAL CAD SYMBOLS
    # ------------------------------------------------------------------
    pdot_r = sw * 0.58 + 6.0

    # period .
    glyphs["period"] = fit_glyph(ellipse(pdot_r, pdot_r, pdot_r, pdot_r, kappa=0.56), sbS * 0.85, sbS * 0.85)

    # comma ,
    comma_dot = ellipse(pdot_r, pdot_r, pdot_r, pdot_r, kappa=0.56)
    comma_tail = diag_bar(pdot_r * 1.32, pdot_r * 0.72, pdot_r * 0.42, -108, sw * 0.82, mode="horiz", clip_y0=-108, clip_y1=pdot_r)
    glyphs["comma"] = fit_glyph(p_union([comma_dot, comma_tail]), sbS * 0.85, sbS * 0.85)

    # colon :
    col_top = ellipse(pdot_r, 415, pdot_r, pdot_r, kappa=0.56)
    glyphs["colon"] = fit_glyph(p_union([comma_dot, col_top]), sbS * 0.9, sbS * 0.9)

    # semicolon ;
    glyphs["semicolon"] = fit_glyph(p_union([comma_dot, comma_tail, col_top]), sbS * 0.9, sbS * 0.9)

    # exclam !
    ex_stem = rect(pdot_r - sw * 0.5, pdot_r * 2 + 84, pdot_r + sw * 0.5, CAP)
    glyphs["exclam"] = fit_glyph(p_union([ex_stem, comma_dot]), sbS * 0.95, sbS * 0.95)

    # question ? (buttery smooth transition into vertical stem)
    q_rx = 166 + sw * 0.18
    q_cx = q_rx
    q_top = CAP + OS - sh * 0.5
    q_segs = [
        cubic_from_pts_tans(
            (sw * 0.5, CAP - 144), unit(0.05, 0.999),
            (q_cx, q_top), (1.0, 0.0),
            95, 95
        ),
        cubic_from_pts_tans(
            (q_cx, q_top), (1.0, 0.0),
            (q_rx * 2 - sw * 0.5, CAP - 155), (0.0, -1.0),
            98, 92
        ),
        cubic_from_pts_tans(
            (q_rx * 2 - sw * 0.5, CAP - 155), (0.0, -1.0),
            (q_cx, 290), (0.0, -1.0),
            118, 128
        ),
    ]
    q_curve = stroke_cubic_chain(q_segs, sw, sh, subdivs=10)
    q_neck = rect(q_cx - sw * 0.5, pdot_r * 2 + 84, q_cx + sw * 0.5, 295)
    q_dot = ellipse(q_cx, pdot_r, pdot_r, pdot_r, kappa=0.56)
    glyphs["question"] = fit_glyph(p_union([q_curve, q_neck, q_dot]), sbR, sbR)

    # hyphen, endash, emdash, underscore
    dash_y = 280
    glyphs["hyphen"] = fit_glyph(rect(0, dash_y - sh * 0.5, 245, dash_y + sh * 0.5), sbS * 0.72, sbS * 0.72)
    glyphs["endash"] = fit_glyph(rect(0, dash_y - sh * 0.5, 440, dash_y + sh * 0.5), sbS * 0.75, sbS * 0.75)
    glyphs["emdash"] = fit_glyph(rect(0, dash_y - sh * 0.5, 760, dash_y + sh * 0.5), sbS * 0.75, sbS * 0.75)
    glyphs["underscore"] = fit_glyph(rect(0, -130, 500, -130 + sh), 20, 20)

    # bullet • (used heavily in Casegoods section header bars!)
    bul_r = 68 + sw * 0.25
    glyphs["bullet"] = fit_glyph(ellipse(bul_r, 345, bul_r, bul_r, kappa=0.56), sbS * 1.15, sbS * 1.15)

    # slash, backslash, bar
    glyphs["slash"] = fit_glyph(diag_bar(0, -90, 320, CAP + 40, sw * 0.96, mode="horiz", clip_y0=-90, clip_y1=CAP + 40), sbD * 0.85, sbD * 0.85)
    glyphs["backslash"] = fit_glyph(diag_bar(320, -90, 0, CAP + 40, sw * 0.96, mode="horiz", clip_y0=-90, clip_y1=CAP + 40), sbD * 0.85, sbD * 0.85)
    glyphs["bar"] = fit_glyph(rect(0, -140, sw, CAP + 80), sbS * 1.25, sbS * 1.25)

    # quotes & primes
    qt_bar = rect(0, CAP - 185, sw * 0.88, CAP)
    glyphs["quotesingle"] = fit_glyph(qt_bar, sbS * 0.8, sbS * 0.8)
    glyphs["quotedbl"] = fit_glyph(p_union([qt_bar, p_translate(qt_bar, sw * 0.88 + 65, 0)]), sbS * 0.8, sbS * 0.8)
    glyphs["grave"] = fit_glyph(diag_bar(0, CAP, 95, CAP - 110, sw * 0.88, mode="perp"), sbS, sbS)

    # Smart curly quotes
    rq_dot = ellipse(pdot_r * 0.9, CAP - pdot_r * 0.9, pdot_r * 0.9, pdot_r * 0.9, kappa=0.56)
    rq_tail = diag_bar(pdot_r * 1.25, CAP - pdot_r, pdot_r * 0.35, CAP - 165, sw * 0.80, mode="horiz", clip_y0=CAP - 165, clip_y1=CAP - pdot_r * 0.6)
    rq = p_union([rq_dot, rq_tail])
    lq = p_rotate(rq, 180.0, pdot_r * 0.9, CAP - 82)
    glyphs["quoteright"] = fit_glyph(rq, sbS * 0.65, sbS * 0.65)
    glyphs["quoteleft"] = fit_glyph(lq, sbS * 0.65, sbS * 0.65)
    qgap = pdot_r * 2.0 + 48
    glyphs["quotedblright"] = fit_glyph(p_union([rq, p_translate(rq, qgap, 0)]), sbS * 0.65, sbS * 0.65)
    glyphs["quotedblleft"] = fit_glyph(p_union([lq, p_translate(lq, qgap, 0)]), sbS * 0.65, sbS * 0.65)

    # Architectural Prime (feet ′) & Double Prime (inches ″)
    prime_bar = diag_bar(72, CAP + 10, 0, CAP - 185, sw * 0.85, mode="horiz", clip_y0=CAP - 185, clip_y1=CAP + 10)
    glyphs["minute"] = fit_glyph(prime_bar, sbS * 0.65, sbS * 0.65)
    glyphs["second"] = fit_glyph(p_union([prime_bar, p_translate(prime_bar, sw * 0.85 + 62, 0)]), sbS * 0.65, sbS * 0.65)

    # Ellipsis …
    el_gap = pdot_r * 2 + 78
    glyphs["ellipsis"] = fit_glyph(
        p_union([comma_dot, p_translate(comma_dot, el_gap, 0), p_translate(comma_dot, el_gap * 2, 0)]),
        sbS * 0.85, sbS * 0.85
    )

    # Parentheses, Brackets, Braces
    par_segs = [
        cubic_from_pts_tans((170, CAP + 55), unit(-0.78, -0.62), (sw * 0.5, 300), (0.0, -1.0), 175, 195),
        cubic_from_pts_tans((sw * 0.5, 300), (0.0, -1.0), (170, -155), unit(0.78, -0.62), 195, 175),
    ]
    par_l = stroke_cubic_chain(par_segs, sw * 0.94, sh * 0.94, subdivs=10)
    par_r = p_scale(par_l, -1.0, 1.0, 90, 0)
    glyphs["parenleft"] = fit_glyph(par_l, sbS * 0.85, sbO * 0.6)
    glyphs["parenright"] = fit_glyph(par_r, sbO * 0.6, sbS * 0.85)

    br_l = p_union([
        rect(0, -145, sw, CAP + 55),
        rect(0, CAP + 55 - sh, 175, CAP + 55),
        rect(0, -145, 175, -145 + sh),
    ])
    br_r = p_scale(br_l, -1.0, 1.0, 90, 0)
    glyphs["bracketleft"] = fit_glyph(br_l, sbS * 0.9, sbO * 0.65)
    glyphs["bracketright"] = fit_glyph(br_r, sbO * 0.65, sbS * 0.9)

    brc_segs = [
        cubic_from_pts_tans((200, CAP + 50), (-1.0, 0.0), (105, CAP - 45), (0.0, -1.0), 62, 62),
        cubic_from_pts_tans((105, CAP - 45), (0.0, -1.0), (105, 395), (0.0, -1.0), 80, 80),
        cubic_from_pts_tans((105, 395), (0.0, -1.0), (15, 300), (-1.0, 0.0), 60, 58),
        cubic_from_pts_tans((15, 300), (1.0, 0.0), (105, 205), (0.0, -1.0), 58, 60),
        cubic_from_pts_tans((105, 205), (0.0, -1.0), (105, -50), (0.0, -1.0), 80, 80),
        cubic_from_pts_tans((105, -50), (0.0, -1.0), (200, -145), (1.0, 0.0), 62, 62),
    ]
    brc_l = stroke_cubic_chain(brc_segs, sw * 0.92, sh * 0.92, subdivs=6)
    brc_r = p_scale(brc_l, -1.0, 1.0, 100, 0)
    glyphs["braceleft"] = fit_glyph(brc_l, sbS * 0.75, sbO * 0.65)
    glyphs["braceright"] = fit_glyph(brc_r, sbO * 0.65, sbS * 0.75)

    # Math & Technical Operators: + = < > * ± × ÷ °
    op_cy = 325
    op_w = 400
    plus_h = rect(0, op_cy - sh * 0.5, op_w, op_cy + sh * 0.5)
    plus_v = rect(op_w * 0.5 - sw * 0.5, op_cy - op_w * 0.5, op_w * 0.5 + sw * 0.5, op_cy + op_w * 0.5)
    glyphs["plus"] = fit_glyph(p_union([plus_h, plus_v]), sbS * 0.8, sbS * 0.8)

    eq_gap = 92 + sh * 0.4
    glyphs["equal"] = fit_glyph(
        p_union([
            rect(0, op_cy + eq_gap - sh * 0.5, op_w, op_cy + eq_gap + sh * 0.5),
            rect(0, op_cy - eq_gap - sh * 0.5, op_w, op_cy - eq_gap + sh * 0.5),
        ]),
        sbS * 0.8, sbS * 0.8
    )

    lt_p = p_union([
        diag_bar(op_w, op_cy + 165, 0, op_cy, sh * 0.96, mode="perp"),
        diag_bar(0, op_cy, op_w, op_cy - 165, sh * 0.96, mode="perp"),
    ])
    lt_p = p_intersect(lt_p, rect(-10, op_cy - 200, op_w + 10, op_cy + 200))
    glyphs["less"] = fit_glyph(lt_p, sbS * 0.8, sbS * 0.8)
    glyphs["greater"] = fit_glyph(p_scale(lt_p, -1.0, 1.0, op_w * 0.5, op_cy), sbS * 0.8, sbS * 0.8)

    # asterisk * (stays crisp & star-like even in Bold)
    ast_cy = 555
    ast_r = 148
    ast_hw = min(sw * 0.34, 28.0)
    ast_arms = [
        rect(-ast_hw, -ast_r, ast_hw, ast_r),
        p_rotate(rect(-ast_hw, -ast_r, ast_hw, ast_r), 60.0),
        p_rotate(rect(-ast_hw, -ast_r, ast_hw, ast_r), 120.0),
    ]
    glyphs["asterisk"] = fit_glyph(p_translate(p_union(ast_arms), ast_r, ast_cy), sbS * 0.7, sbS * 0.7)

    # multiply ×
    mul_r = 158
    mul_p = p_union([
        diag_bar(0, op_cy - mul_r, mul_r * 2, op_cy + mul_r, sw * 0.92, mode="perp"),
        diag_bar(0, op_cy + mul_r, mul_r * 2, op_cy - mul_r, sw * 0.92, mode="perp"),
    ])
    glyphs["multiply"] = fit_glyph(mul_p, sbS * 0.9, sbS * 0.9)

    # divide ÷
    div_dot = ellipse(op_w * 0.5, op_cy + 150, pdot_r * 0.95, pdot_r * 0.95, kappa=0.56)
    div_dot2 = ellipse(op_w * 0.5, op_cy - 150, pdot_r * 0.95, pdot_r * 0.95, kappa=0.56)
    glyphs["divide"] = fit_glyph(p_union([plus_h, div_dot, div_dot2]), sbS * 0.8, sbS * 0.8)

    # plusminus ±
    pm_h = rect(0, op_cy + 55 - sh * 0.5, op_w, op_cy + 55 + sh * 0.5)
    pm_v = rect(op_w * 0.5 - sw * 0.5, op_cy + 55 - 170, op_w * 0.5 + sw * 0.5, op_cy + 55 + 170)
    pm_b = rect(0, op_cy - 180 - sh * 0.5, op_w, op_cy - 180 + sh * 0.5)
    glyphs["plusminus"] = fit_glyph(p_union([pm_h, pm_v, pm_b]), sbS * 0.8, sbS * 0.8)

    # degree ° (used in "45° CAD section hatch"!)
    deg_r = 112 + sw * 0.16
    glyphs["degree"] = fit_glyph(ellipse_ring(deg_r, CAP - deg_r, deg_r, deg_r, sw * 0.84, sh * 0.84, kappa=K), sbR * 0.85, sbR * 0.85)

    # asciicircum ^ & asciitilde ~
    cir_p = p_union([
        diag_bar(0, 445, 165, CAP, sw * 0.92, mode="horiz", clip_y0=445, clip_y1=CAP),
        diag_bar(330, 445, 165, CAP, sw * 0.92, mode="horiz", clip_y0=445, clip_y1=CAP),
    ])
    glyphs["asciicircum"] = fit_glyph(cir_p, sbS * 0.75, sbS * 0.75)

    tilde_segs = [
        cubic_from_pts_tans((0, 300), unit(0.65, 0.76), (115, 368), (1.0, 0.0), 42, 48),
        cubic_from_pts_tans((115, 368), (1.0, 0.0), (315, 290), (1.0, 0.0), 75, 75),
        cubic_from_pts_tans((315, 290), (1.0, 0.0), (430, 358), unit(0.65, 0.76), 48, 42),
    ]
    glyphs["asciitilde"] = fit_glyph(stroke_cubic_chain(tilde_segs, sw * 0.9, sh * 0.9, subdivs=8), sbS * 0.8, sbS * 0.8)

    # numbersign #
    hash_d1 = diag_bar(120, 0, 210, CAP, sw * 0.90, mode="horiz", clip_y0=0, clip_y1=CAP)
    hash_d2 = diag_bar(340, 0, 430, CAP, sw * 0.90, mode="horiz", clip_y0=0, clip_y1=CAP)
    hash_h1 = rect(20, 445, 530, 445 + sh * 0.92)
    hash_h2 = rect(0, 205, 510, 205 + sh * 0.92)
    glyphs["numbersign"] = fit_glyph(p_union([hash_d1, hash_d2, hash_h1, hash_h2]), sbS * 0.7, sbS * 0.7)

    # dollar $
    dol_stem = rect(S_cx - sw * 0.42, -95, S_cx + sw * 0.42, CAP + 95)
    glyphs["dollar"] = fit_glyph(p_union([S_path, dol_stem]), sbR, sbR)

    # percent %
    pct_r = 128 + sw * 0.14
    pct_c1 = ellipse_ring(pct_r, CAP - pct_r, pct_r, pct_r, sw * 0.85, sh * 0.85, kappa=K)
    pct_c2 = ellipse_ring(600 - pct_r, pct_r, pct_r, pct_r, sw * 0.85, sh * 0.85, kappa=K)
    pct_sl = diag_bar(125, 0, 475, CAP, sw * 0.90, mode="horiz", clip_y0=0, clip_y1=CAP)
    glyphs["percent"] = fit_glyph(p_union([pct_c1, pct_c2, pct_sl]), sbR * 0.9, sbR * 0.9)

    # ampersand & — crisp Bauhaus geometric ampersand flush on baseline
    amp_segs = [
        cubic_from_pts_tans((515, 290), unit(-0.35, -0.94), (228, -OS + sh * 0.5), (-1.0, 0.0), 182, 166),
        cubic_from_pts_tans((228, -OS + sh * 0.5), (-1.0, 0.0), (sw * 0.5, 192), (0.0, 1.0), 146, 128),
        cubic_from_pts_tans((sw * 0.5, 192), (0.0, 1.0), (238, 418), unit(0.84, 0.54), 128, 118),
        cubic_from_pts_tans((238, 418), unit(0.84, 0.54), (392, 560), (0.0, 1.0), 102, 82),
        cubic_from_pts_tans((392, 560), (0.0, 1.0), (242, CAP + OS - sh * 0.5), (-1.0, 0.0), 86, 94),
        cubic_from_pts_tans((242, CAP + OS - sh * 0.5), (-1.0, 0.0), (92, 558), (0.0, -1.0), 94, 86),
        cubic_from_pts_tans((92, 558), (0.0, -1.0), (542, -18), unit(0.76, -0.65), 152, 224),
    ]
    amp_p = p_intersect(stroke_cubic_chain(amp_segs, sw * 0.94, sh * 0.94, subdivs=10), rect(-40, 0, 580, CAP + OS + 5))
    glyphs["ampersand"] = fit_glyph(amp_p, sbR, sbD)

    # at @ (important for "josh@casegoodsomaha.com" and business cards — seamless bridge tangency!)
    at_rx = 345 + sw * 0.14
    at_ry = 345 + OS
    at_cy = 340
    in_rx = 152
    in_ry = 165
    in_cx = at_rx - 10
    in_outer = p_union([ellipse(in_cx, at_cy, in_rx, in_ry, kappa=K), rect(in_cx + in_rx - sw * 0.85, at_cy - in_ry + 20, in_cx + in_rx, at_cy + in_ry)])
    in_inner = ellipse(in_cx, at_cy, max(4.0, in_rx - sw * 0.85), max(4.0, in_ry - sh * 0.85), kappa=max(0.545, K - 0.02))
    in_a = p_diff(in_outer, in_inner)
    at_outer = arc_ring(at_rx, at_cy, at_rx, at_ry, sw * 0.86, sh * 0.86, kappa=K, cut_a0=-68, cut_a1=2)
    at_bridge_segs = [
        cubic_from_pts_tans(
            (in_cx + in_rx - sw * 0.425, at_cy - in_ry + 36), (0.0, -1.0),
            (in_cx + in_rx + 84, at_cy - in_ry - 6), (1.0, 0.0),
            52, 56
        ),
        cubic_from_pts_tans(
            (in_cx + in_rx + 84, at_cy - in_ry - 6), (1.0, 0.0),
            (at_rx * 2 - sw * 0.43, at_cy + 12), (0.0, 1.0),
            76, 98
        ),
    ]
    at_bridge = stroke_cubic_chain(at_bridge_segs, sw * 0.86, sh * 0.86, subdivs=8)
    glyphs["at"] = fit_glyph(p_union([in_a, at_outer, at_bridge]), sbR, sbR)

    # Arrows: → ← ↑ ↓ (used directly on Casegoods website CTAs!)
    arr_cy = 335
    arr_len = 620
    arr_head = 175
    arr_shaft = rect(0, arr_cy - sh * 0.5, arr_len - sw * 0.3, arr_cy + sh * 0.5)
    arr_top = diag_bar(arr_len - arr_head, arr_cy + arr_head, arr_len, arr_cy, sh * 0.94, mode="perp")
    arr_bot = diag_bar(arr_len - arr_head, arr_cy - arr_head, arr_len, arr_cy, sh * 0.94, mode="perp")
    arr_r = p_intersect(p_union([arr_shaft, arr_top, arr_bot]), rect(0, arr_cy - arr_head - 20, arr_len + sw * 0.5, arr_cy + arr_head + 20))
    glyphs["arrowright"] = fit_glyph(arr_r, sbS * 0.85, sbS * 0.85)
    glyphs["arrowleft"] = fit_glyph(p_scale(arr_r, -1.0, 1.0, arr_len * 0.5, arr_cy), sbS * 0.85, sbS * 0.85)
    glyphs["arrowup"] = fit_glyph(p_rotate(arr_r, 90.0, arr_len * 0.5, arr_cy), sbS * 0.85, sbS * 0.85)
    glyphs["arrowdown"] = fit_glyph(p_rotate(arr_r, -90.0, arr_len * 0.5, arr_cy), sbS * 0.85, sbS * 0.85)

    # Build optically heavier source glyphs once for miniature glyphs (fractions, trademark) in Light/Regular
    frac_src = glyphs
    if w.weight_class <= 400:
        heavier = WeightSpec(
            w.name, w.ps_suffix, 550,
            sw=min(108.0, w.sw * 1.48), sh=min(98.0, w.sh * 1.48),
            kappa=w.kappa, sb_straight=w.sb_straight, sb_round=w.sb_round, num_advance=w.num_advance,
        )
        frac_src = build_all_glyphs(heavier)

    # Copyright ©, Registered ®, Trademark ™
    cr_r = 345
    cr_ring = ellipse_ring(cr_r, CAP * 0.5, cr_r, cr_r, sw * 0.78, sh * 0.78, kappa=K)
    cr_c = p_translate(p_scale(C_path, 0.54, 0.54, C_rx, CAP * 0.5), cr_r - C_rx + 14, 0)
    glyphs["copyright"] = fit_glyph(p_union([cr_ring, cr_c]), sbR, sbR)
    cr_r_glyph = p_translate(p_scale(glyphs["R"].path, 0.52, 0.52, 260, CAP * 0.5), cr_r - 245, 0)
    glyphs["registered"] = fit_glyph(p_union([cr_ring, cr_r_glyph]), sbR, sbR)

    tm_t = p_scale(frac_src["T"].path, 0.44, 0.44, 0, CAP)
    tm_m = p_translate(p_scale(frac_src["M"].path, 0.44, 0.44, 0, CAP), 248, 0)
    glyphs["trademark"] = fit_glyph(p_union([tm_t, tm_m]), sbS * 0.6, sbS * 0.6)

    # Architectural Diameter Ø / ø
    O_path_raw = glyphs["O"].path
    ob0, _, ob1, _ = p_bounds(O_path_raw)
    O_slash = diag_bar(ob0 - 18, -42, ob1 + 18, CAP + 42, sw * 0.76, mode="perp")
    glyphs["Oslash"] = fit_glyph(p_union([O_path_raw, O_slash]), sbR * 0.8, sbR * 0.8)

    o_path_raw = glyphs["o"].path
    ob0, _, ob1, _ = p_bounds(o_path_raw)
    o_slash = diag_bar(ob0 - 14, -36, ob1 + 14, XHT + 36, sw * 0.74, mode="perp")
    glyphs["oslash"] = fit_glyph(p_union([o_path_raw, o_slash]), sbR * 0.8, sbR * 0.8)

    # ------------------------------------------------------------------
    # PRECOMPOSED ARCHITECTURAL CAD FRACTIONS (¼ ½ ¾ ⅛ ⅜ ⅝ ⅞)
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
        np = frac_src[num_name].path
        dp = frac_src[den_name].path
        nx0, ny0, nx1, ny1 = p_bounds(np)
        dx0, dy0, dx1, dy1 = p_bounds(dp)
        sc = 0.52
        n_sc = p_translate(p_scale(np, sc, sc, nx0, ny0), 0, CAP - CAP * sc)
        _, _, n_right, _ = p_bounds(n_sc)
        # Position slash cleanly clear of the numerator's right edge at cap height
        slash_top_x = n_right + 195 + sw * 0.45
        slash_bot_x = slash_top_x - 285
        f_slash = diag_bar(slash_bot_x, -15, slash_top_x, CAP + 15, sw * 0.80, mode="horiz", clip_y0=-15, clip_y1=CAP + 15)
        d_x = slash_bot_x + 175 + sw * 0.35
        d_sc = p_translate(p_scale(dp, sc, sc, dx0, dy0), d_x, 0)
        glyphs[gname] = fit_glyph(p_union([n_sc, f_slash, d_sc]), sbR * 0.72, sbR * 0.72)

    # ------------------------------------------------------------------
    # EXTENDED LATIN DIACRITICS (À-ÿ)
    # ------------------------------------------------------------------
    def make_accent(kind: str) -> pathops.Path:
        if kind == "acute":
            return diag_bar(0, 0, 92, 118, sw * 0.88, mode="horiz", clip_y0=0, clip_y1=118)
        if kind == "grave":
            return diag_bar(92, 0, 0, 118, sw * 0.88, mode="horiz", clip_y0=0, clip_y1=118)
        if kind == "circumflex":
            return p_union([
                diag_bar(0, 0, 105, 112, sw * 0.86, mode="horiz", clip_y0=0, clip_y1=112),
                diag_bar(210, 0, 105, 112, sw * 0.86, mode="horiz", clip_y0=0, clip_y1=112),
            ])
        if kind == "dieresis":
            dr = sw * 0.54 + 5.0
            return p_union([
                ellipse(dr, dr, dr, dr, kappa=0.56),
                ellipse(dr + 152 + sw * 0.2, dr, dr, dr, kappa=0.56),
            ])
        if kind == "tilde":
            ts = [
                cubic_from_pts_tans((0, 18), unit(0.65, 0.76), (72, 62), (1.0, 0.0), 28, 30),
                cubic_from_pts_tans((72, 62), (1.0, 0.0), (192, 14), (1.0, 0.0), 45, 45),
                cubic_from_pts_tans((192, 14), (1.0, 0.0), (264, 58), unit(0.65, 0.76), 30, 28),
            ]
            return stroke_cubic_chain(ts, sw * 0.82, sh * 0.82, subdivs=6)
        if kind == "ring":
            rr = 74 + sw * 0.14
            return ellipse_ring(rr, rr, rr, rr, sw * 0.72, sh * 0.72, kappa=K)
        if kind == "cedilla":
            cs = [
                cubic_from_pts_tans((52, 8), (0.0, -1.0), (52, -48), (1.0, 0.0), 24, 18),
                cubic_from_pts_tans((52, -48), (1.0, 0.0), (96, -108), (0.0, -1.0), 32, 32),
                cubic_from_pts_tans((96, -108), (0.0, -1.0), (16, -155), (-1.0, 0.0), 32, 42),
            ]
            return stroke_cubic_chain(cs, sw * 0.78, sh * 0.78, subdivs=6)
        raise ValueError(kind)

    dotlessi_path = rect(sbS * 0.98, 0, sbS * 0.98 + sw, XHT)
    glyphs["dotlessi"] = GlyphDef(dotlessi_path, glyphs["i"].advance)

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
        base_g = glyphs[base_name]
        bx0, by0, bx1, by1 = p_bounds(base_g.path)
        bcx = (bx0 + bx1) * 0.5
        acc = make_accent(acc_kind)
        ax0, ay0, ax1, ay1 = p_bounds(acc)
        acx = (ax0 + ax1) * 0.5
        if acc_kind == "cedilla":
            placed = p_translate(acc, bcx - acx, 0)
        else:
            gap = 52 if acc_kind == "ring" else 76
            y_base = (CAP + gap) if is_cap else (XHT + gap)
            placed = p_translate(acc, bcx - acx, y_base - ay0)
        glyphs[gname] = GlyphDef(p_union([base_g.path, placed]), base_g.advance)

    # ------------------------------------------------------------------
    # SIGNATURE CASEGOODS CG MONOGRAM GLYPH (Private Use U+E000)
    # ------------------------------------------------------------------
    # Faithfully captures the architectural concentric squircle + right mortise notch!
    cg_size = CAP
    cg_outer = round_rect(0, 0, cg_size, cg_size, r=196, kappa=0.60)
    cg_mid_hole = round_rect(82, 82, cg_size - 82, cg_size - 82, r=128, kappa=0.60)
    cg_outer_ring = p_diff(cg_outer, cg_mid_hole)
    cg_core = round_rect(162, 162, cg_size - 162, cg_size - 162, r=52, kappa=0.60)
    cg_notch = rect(cg_size * 0.5, cg_size * 0.5 - 40, cg_size - 150, cg_size * 0.5 + 40)
    cg_inner = p_diff(cg_core, cg_notch)
    glyphs["casegoodsmark"] = fit_glyph(p_union([cg_outer_ring, cg_inner]), sbR, sbR)

    return glyphs


# ==============================================================================
# 4. UNICODE MAP & OPENTYPE PAIR KERNING TABLE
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


def build_kerning_fea(w: WeightSpec) -> str:
    """
    Generate OpenType GPOS pair kerning feature string.
    Scaled subtly with weight so Light stays airy and Bold never collides.
    """
    sc = 1.0 - (w.sw - 38.0) / 360.0  # Light=1.0, Bold~0.79

    pairs: List[Tuple[str, str, int]] = [
        # Uppercase diagonal & overhang pairs
        ("A", "V", -72), ("A", "W", -58), ("A", "Y", -78), ("A", "T", -66),
        ("A", "O", -22), ("A", "C", -22), ("A", "G", -22), ("A", "Q", -22), ("A", "U", -16),
        ("V", "A", -72), ("W", "A", -58), ("Y", "A", -78), ("T", "A", -66),
        ("L", "T", -62), ("L", "V", -68), ("L", "W", -52), ("L", "Y", -74), ("L", "O", -22), ("L", "C", -20),
        ("F", "A", -58), ("P", "A", -56), ("K", "O", -24), ("K", "C", -22), ("K", "G", -22),
        ("T", "O", -22), ("T", "C", -20), ("T", "G", -20),
        ("V", "O", -22), ("W", "O", -18), ("Y", "O", -28),
        ("O", "A", -22), ("O", "V", -22), ("O", "W", -18), ("O", "Y", -26), ("O", "T", -20),
        ("D", "A", -22), ("D", "V", -22), ("D", "Y", -26),
        ("R", "V", -18), ("R", "Y", -22), ("R", "T", -16),

        # Uppercase-to-lowercase pairs (crucial for "Josh Heinke", "Maker of Things", "Omaha")
        ("T", "o", -64), ("T", "e", -64), ("T", "a", -60), ("T", "c", -62), ("T", "r", -52), ("T", "u", -48), ("T", "y", -45), ("T", "h", -10),
        ("V", "o", -56), ("V", "e", -56), ("V", "a", -56), ("V", "c", -54), ("V", "r", -44), ("V", "u", -38),
        ("W", "o", -46), ("W", "e", -46), ("W", "a", -46), ("W", "c", -44), ("W", "r", -36),
        ("Y", "o", -68), ("Y", "e", -68), ("Y", "a", -66), ("Y", "c", -66), ("Y", "u", -54),
        ("F", "o", -42), ("F", "e", -42), ("F", "a", -42), ("F", "r", -28),
        ("P", "o", -26), ("P", "e", -26), ("P", "a", -28),
        ("J", "o", -14), ("K", "e", -22), ("K", "o", -24), ("K", "a", -18),
        ("A", "v", -28), ("A", "w", -24), ("A", "y", -28), ("A", "t", -18),

        # Lowercase pairs (tuned carefully for "casegoods", "handcrafted in omaha", body copy!)
        ("c", "a", -12), ("c", "o", -10), ("c", "e", -10), ("c", "k", -10),
        ("a", "v", -22), ("a", "w", -18), ("a", "y", -22), ("a", "t", -12),
        ("e", "v", -20), ("e", "w", -16), ("e", "y", -20), ("e", "x", -16),
        ("o", "v", -22), ("o", "w", -18), ("o", "y", -22), ("o", "x", -18),
        ("r", "a", -26), ("r", "o", -20), ("r", "e", -20), ("r", "c", -22), ("r", "d", -18), ("r", "g", -18),
        ("f", "a", -24), ("f", "o", -18), ("f", "e", -18), ("f", "t", -14),
        ("t", "o", -12), ("t", "e", -12), ("t", "a", -12),
        ("v", "a", -28), ("v", "o", -22), ("v", "e", -22),
        ("w", "a", -22), ("w", "o", -18), ("w", "e", -18),
        ("y", "a", -26), ("y", "o", -20), ("y", "e", -20),
        ("k", "e", -22), ("k", "o", -22), ("k", "a", -16),
        ("g", "o", -8),  ("o", "o", -6),  ("o", "d", -6), ("d", "s", -6),

        # Punctuation kerning
        ("T", "period", -78), ("T", "comma", -78),
        ("V", "period", -76), ("V", "comma", -76),
        ("W", "period", -62), ("W", "comma", -62),
        ("Y", "period", -82), ("Y", "comma", -82),
        ("P", "period", -74), ("P", "comma", -74),
        ("F", "period", -72), ("F", "comma", -72),
        ("r", "period", -56), ("r", "comma", -56),
        ("v", "period", -48), ("v", "comma", -48),
        ("w", "period", -42), ("w", "comma", -42),
        ("y", "period", -48), ("y", "comma", -48),
        ("f", "period", -36), ("f", "comma", -36),
        ("L", "quoteright", -60), ("L", "quotedblright", -60),
    ]

    lines = ["feature kern {"]
    for a, b, val in pairs:
        v = int(round(val * sc))
        if v != 0:
            lines.append(f"    pos {a} {b} {v};")
    lines.append("} kern;")
    return "\n".join(lines)


# ==============================================================================
# 5. FONT COMPILER (.OTF + .TTF + .WOFF2)
# ==============================================================================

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


def build_font_files(w: WeightSpec, out_dir: str):
    glyphs = build_all_glyphs(w)
    glyph_order = [".notdef"] + [g for g in glyphs.keys() if g != ".notdef"]
    cmap = {cp: gname for cp, gname in UNICODE_MAP.items() if gname in glyphs}
    metrics = {}
    for gname in glyph_order:
        gd = glyphs[gname]
        if gd.path is None:
            lsb = 0
        else:
            x0, _, _, _ = p_bounds(gd.path)
            lsb = int(round(x0))
        metrics[gname] = (int(round(gd.advance)), lsb)

    family_name = "Casegoods Sans"
    style_name = w.name
    ps_name = f"CasegoodsSans-{w.ps_suffix}"
    full_name = f"{family_name} {style_name}"
    version_str = "Version 1.000"

    name_strings = {
        "familyName": family_name if style_name in ("Regular", "Bold") else f"{family_name} {style_name}",
        "styleName": style_name if style_name in ("Regular", "Bold") else "Regular",
        "uniqueFontIdentifier": f"1.000;CGOM;{ps_name}",
        "fullName": full_name,
        "version": version_str,
        "psName": ps_name,
        "typographicFamily": family_name,
        "typographicSubfamily": style_name,
        "manufacturer": "Casegoods Omaha — Makers of Things",
        "designer": "Casegoods Studio (Omaha, NE)",
        "description": "Proprietary geometric architectural sans-serif designed for Casegoods Omaha.",
        "vendorURL": "https://casegoodsomaha.com",
        "copyright": "Copyright (c) 2026 Casegoods Omaha. All rights reserved.",
    }

    fs_selection = 0x0080  # USE_TYPO_METRICS
    if w.weight_class >= 700:
        fs_selection |= 0x0020  # BOLD
    elif w.weight_class == 400:
        fs_selection |= 0x0040  # REGULAR
    else:
        fs_selection |= 0x0040

    fea_str = build_kerning_fea(w)

    # ---------------- A. BUILD .OTF (Native Cubic CFF — Non-Zero Winding, Outer CCW) ----------------
    fb_otf = FontBuilder(UPM, isTTF=False)
    fb_otf.setupGlyphOrder(glyph_order)
    fb_otf.setupCharacterMap(cmap)

    charstrings = {}
    for gname in glyph_order:
        gd = glyphs[gname]
        pen = T2CharStringPen(metrics[gname][0], None)
        draw_pathops_to_pen(gd.path, pen, clockwise=False, round_coords=True)
        charstrings[gname] = pen.getCharString()

    fb_otf.setupCFF(
        psName=ps_name,
        fontInfo={"FullName": full_name, "FamilyName": family_name, "Weight": style_name},
        charStringsDict=charstrings,
        privateDict={"defaultWidthX": 500, "nominalWidthX": 0},
    )
    fb_otf.setupHorizontalMetrics(metrics)
    fb_otf.setupHorizontalHeader(ascent=HHEA_ASC, descent=HHEA_DESC, lineGap=HHEA_LINEGAP)
    fb_otf.setupNameTable(name_strings)
    fb_otf.setupOS2(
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
    if w.weight_class >= 700:
        fb_otf.font["head"].macStyle |= 0x0001
    fb_otf.setupPost()
    addOpenTypeFeaturesFromString(fb_otf.font, fea_str)

    otf_path = os.path.join(out_dir, f"{ps_name}.otf")
    fb_otf.save(otf_path)

    # ---------------- B. BUILD .TTF (TrueType Quadratic via Cu2Qu — Non-Zero Winding, Outer CW) ----------------
    fb_ttf = FontBuilder(UPM, isTTF=True)
    fb_ttf.setupGlyphOrder(glyph_order)
    fb_ttf.setupCharacterMap(cmap)

    tt_glyphs = {}
    for gname in glyph_order:
        gd = glyphs[gname]
        tt_pen = TTGlyphPen(None)
        if gd.path is not None:
            cu2qu = Cu2QuPen(tt_pen, max_err=0.8, reverse_direction=False)
            draw_pathops_to_pen(gd.path, cu2qu, clockwise=True, round_coords=False)
        tt_glyphs[gname] = tt_pen.glyph()

    fb_ttf.setupGlyf(tt_glyphs)
    fb_ttf.setupHorizontalMetrics(metrics)
    fb_ttf.setupHorizontalHeader(ascent=HHEA_ASC, descent=HHEA_DESC, lineGap=HHEA_LINEGAP)
    fb_ttf.setupNameTable(name_strings)
    fb_ttf.setupOS2(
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
    if w.weight_class >= 700:
        fb_ttf.font["head"].macStyle |= 0x0001
    fb_ttf.setupPost()
    fb_ttf.setupMaxp()
    addOpenTypeFeaturesFromString(fb_ttf.font, fea_str)

    ttf_path = os.path.join(out_dir, f"{ps_name}.ttf")
    fb_ttf.save(ttf_path)

    # ---------------- C. BUILD .WOFF2 (Brotli Webfont from TTF) ----------------
    woff2_path = os.path.join(out_dir, f"{ps_name}.woff2")
    tt_font = TTFont(ttf_path)
    tt_font.flavor = "woff2"
    tt_font.save(woff2_path)

    print(
        f"Built {ps_name:22s} | glyphs={len(glyph_order):3d} | "
        f"otf={os.path.getsize(otf_path)//1024:2d}KB | "
        f"ttf={os.path.getsize(ttf_path)//1024:2d}KB | "
        f"woff2={os.path.getsize(woff2_path)//1024:2d}KB"
    )


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "public", "fonts")
    os.makedirs(out_dir, exist_ok=True)
    for w in WEIGHTS:
        build_font_files(w, out_dir)
    print(f"\nAll Casegoods Sans font files written to: {out_dir}")


if __name__ == "__main__":
    main()
