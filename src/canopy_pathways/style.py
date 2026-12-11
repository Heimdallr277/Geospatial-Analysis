"""One visual system for every figure: palette, typography and map furniture.
"""
from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap
from matplotlib.patches import Patch

# ------------------------------------------------------------------ palette
INK = "#13262b"
INK2 = "#48595d"
MUTED = "#84918f"
GRID = "#e4e9e6"
AXIS = "#c2cbc8"
SURFACE = "#ffffff"
PANEL = "#f3f6f3"
CONTEXT = "#eef1ed"
CONTEXT_EDGE = "#dfe5e1"
NONRES = "#d9dedb"

SEQ = ["#f6f3e6", "#e2ecca", "#bfdcab", "#8fca98", "#58b28b", "#2c9485", "#1c7480", "#185574", "#143a5e"]
CLASS4 = ["#efe8cc", "#a9d3a0", "#3fa48a", "#17506f"]            # <10, 10-20, 20-30, >=30
CLASS_LABELS = ["Below 10%", "10 to 20%", "20 to 30%", "30% or more"]
GOLD = ["#7a5208", "#b07a12", "#d9a53a", "#ecd08f"]               # dark -> light
BLUE = ["#a8cfe0", "#5b9fc2", "#2b74a0", "#16507a"]               # light -> dark
MID = "#eef0ec"
CAT = {"teal": "#0a8f88", "gold": "#c98a06", "blue": "#2866b8", "terracotta": "#c9523a"}
CAT_ORDER = [CAT["teal"], CAT["gold"], CAT["blue"], CAT["terracotta"]]
PRIMARY = "#17506f"
ACCENT = "#c98a06"
DEEMPH = "#b9c4c3"

CMAP_SEQ = LinearSegmentedColormap.from_list("canopy", SEQ)
CMAP_DIV = LinearSegmentedColormap.from_list("gold_blue", GOLD + [MID] + BLUE)
CMAP_GOLD = LinearSegmentedColormap.from_list("gold", [MID] + GOLD[::-1])
CMAP_BLUE = LinearSegmentedColormap.from_list("blue", [MID] + BLUE)

LISA_COLORS = {"High-High": BLUE[3], "Low-Low": GOLD[1], "Low-High": GOLD[3], "High-Low": BLUE[0],
               "Not significant": "#ffffff"}
HOT_COLORS = {"High-cover cluster": BLUE[2], "Low-cover cluster": GOLD[1], "Not significant": "#ffffff"}

# 3 x 3 bivariate scheme: rows = cover tercile (low -> high), columns = density tercile (low -> high).
# Low cover + high density (the pressing combination) takes the darkest gold.
BIVAR = [["#e9d9a6", "#d9a53a", "#96650d"],
         ["#e8ebe4", "#b9c7b4", "#6f8a6c"],
         ["#b7d5e3", "#5b9fc2", "#1f5e86"]]


def setup() -> None:
    """Register Inter when present and apply the shared rcParams."""
    names = {f.name for f in font_manager.fontManager.ttflist}
    family = "Inter" if "Inter" in names else "DejaVu Sans"
    mpl.rcParams.update({
        "font.family": family, "font.size": 8.5, "text.color": INK, "axes.labelcolor": INK2,
        "axes.edgecolor": AXIS, "axes.linewidth": 0.6, "axes.titlesize": 10, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.titlepad": 8, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.6,
        "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelcolor": INK2, "ytick.labelcolor": INK2,
        "xtick.labelsize": 8, "ytick.labelsize": 8, "xtick.major.size": 0, "ytick.major.size": 0,
        "legend.frameon": False, "legend.fontsize": 8, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE, "axes.unicode_minus": False, "savefig.dpi": 300, "figure.dpi": 110, "lines.linewidth": 1.8,
        "lines.solid_capstyle": "round", "patch.linewidth": 0, "svg.fonttype": "none",
        "mathtext.fontset": "custom", "mathtext.rm": family, "mathtext.it": f"{family}:italic",
    })


def title(fig, text: str, sub: str | None = None) -> None:
    """Figure title and subtitle. Placed above the content when the figure is saved."""
    fig._cp_title = (text, sub)


def source(fig, text: str) -> None:
    """Source note. Placed below the content when the figure is saved."""
    fig._cp_source = text


def _place_notes(fig) -> None:
    """Put title, subtitle and source just outside the drawn content, so they never collide with it."""
    fig.canvas.draw()
    bb = fig.get_tightbbox(fig.canvas.get_renderer())
    w, h = fig.get_size_inches()
    x0, y0, y1 = bb.x0 / w, bb.y0 / h, bb.y1 / h
    text, sub = getattr(fig, "_cp_title", (None, None))
    y = y1 + 0.10 / h
    if sub:
        fig.text(x0, y, sub, fontsize=9, color=INK2, ha="left", va="bottom")
        y += 0.19 / h
    if text:
        fig.text(x0, y, text, fontsize=12.5, fontweight="bold", color=INK, ha="left", va="bottom")
    note = getattr(fig, "_cp_source", None)
    if note:
        fig.text(x0, y0 - 0.09 / h, note, fontsize=6.8, color=MUTED, ha="left", va="top")


def panel_label(ax, text: str, sub: str | None = None) -> None:
    ax.set_title(text, fontsize=9.5, fontweight="bold", color=INK, loc="left", pad=14 if sub else 6)
    if sub:
        ax.text(0, 1.012, sub, transform=ax.transAxes, fontsize=7.8, color=INK2, ha="left", va="bottom")


# ------------------------------------------------------------------ map furniture
def frame(ax, city, context=None, pad: float = 450, outline: bool = True) -> None:
    """Context land, municipal outline, equal aspect, no axes."""
    xmin, ymin, xmax, ymax = city.total_bounds
    if context is not None:
        context.plot(ax=ax, color=CONTEXT, edgecolor=CONTEXT_EDGE, linewidth=0.5, zorder=0)
    ax.set_xlim(xmin - pad, xmax + pad)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
    if outline:
        city.dissolve().boundary.plot(ax=ax, color=INK, linewidth=0.9, zorder=6)


def scalebar(ax, length_m: float = 2000, x: float = 0.035, y: float = 0.05, label: str | None = None) -> None:
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    sx, sy = x0 + x * (x1 - x0), y0 + y * (y1 - y0)
    ax.plot([sx, sx + length_m], [sy, sy], color=INK, linewidth=1.6, solid_capstyle="butt", zorder=9)
    ax.text(sx + length_m / 2, sy + 0.018 * (y1 - y0), label or f"{length_m / 1000:g} km", ha="center", va="bottom",
            fontsize=7, color=INK2, zorder=9)


def north(ax, x: float = 0.955, y: float = 0.93) -> None:
    ax.annotate("N", xy=(x, y), xytext=(x, y - 0.075), xycoords="axes fraction", ha="center", va="center",
                fontsize=7.5, color=INK2, arrowprops={"arrowstyle": "-|>", "color": INK2, "lw": 0.9}, zorder=9)


def class_patches(labels=None, colors=None, counts=None):
    labels = labels or CLASS_LABELS
    colors = colors or CLASS4
    if counts is not None:
        labels = [f"{lab}  ({n})" for lab, n in zip(labels, counts, strict=True)]
    return [Patch(facecolor=c, edgecolor=AXIS, linewidth=0.4, label=lab) for lab, c in zip(labels, colors, strict=True)]


def class_norm():
    return ListedColormap(CLASS4), BoundaryNorm([-1e9, 10, 20, 30, 1e9], 4)


def colorbar(fig, ax, mappable, label: str, width: float = 0.46, ticks=None, fmt: str | None = None,
             x: float = 0.0, y: float = -0.085):
    """Slim horizontal colorbar in the legend strip below a map."""
    cax = ax.inset_axes([x, y, width, 0.024])
    cb = fig.colorbar(mappable, cax=cax, orientation="horizontal", ticks=ticks, format=fmt)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=7, length=0, pad=2, colors=INK2)
    cax.text(0, 1.5, label, transform=cax.transAxes, fontsize=7.5, color=INK, ha="left", va="bottom")
    return cb


def raster_extent(transform, shape):
    h, w = shape
    return (transform.c, transform.c + w * transform.a, transform.f + h * transform.e, transform.f)


def fmt_int(v) -> str:
    return f"{v:,.0f}"


def save(fig, path, dpi: int = 300) -> None:
    _place_notes(fig)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


def lighten(hex_color: str, amount: float = 0.5) -> str:
    c = np.array(mpl.colors.to_rgb(hex_color))
    return mpl.colors.to_hex(c + (1 - c) * amount)
