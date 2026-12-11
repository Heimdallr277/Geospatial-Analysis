"""Cell-center zonal counts on the RIVM 10 m tree-cover grid.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.windows import Window
from shapely import STRtree, box

from .config import NODATA


def zonal_counts(raster_path, geometries: Sequence, strip_rows: int = 1024,
                 all_touched: bool = False, progress: bool = False) -> dict[str, np.ndarray]:
    """Return N, V, S per geometry plus value diagnostics for the whole raster.
    """
    geoms = list(geometries)
    n = len(geoms)
    if n >= 2**31 - 1:
        raise ValueError("Too many zones")
    tree = STRtree(geoms)
    N = np.zeros(n + 1, dtype=np.int64)
    V = np.zeros(n + 1, dtype=np.int64)
    S = np.zeros(n + 1, dtype=np.int64)
    hist_all = np.zeros(102, dtype=np.int64)   # stored values 0..100 anywhere; slot 101 = out of range
    hist_in = np.zeros(102, dtype=np.int64)    # stored values inside any polygon
    with rasterio.open(raster_path) as ds:
        if ds.count != 1 or ds.transform.b != 0 or ds.transform.d != 0:
            raise ValueError("Expected a single-band north-up raster")
        nodata = ds.nodata if ds.nodata is not None else NODATA
        for row0 in range(0, ds.height, strip_rows):
            rows = min(strip_rows, ds.height - row0)
            win = Window(0, row0, ds.width, rows)
            tr = ds.window_transform(win)
            x0, y1 = tr.c, tr.f
            x1, y0 = x0 + ds.width * tr.a, y1 + rows * tr.e
            idx = tree.query(box(x0, y0, x1, y1))
            a = ds.read(1, window=win)
            valued = a != nodata
            vals = a[valued].astype(np.int64)
            bad = (vals < 0) | (vals > 100)
            hist_all[:101] += np.bincount(vals[~bad], minlength=101)
            hist_all[101] += int(bad.sum())
            if len(idx):
                idx = np.sort(idx)
                labels = rasterize(((geoms[i], int(i) + 1) for i in idx), out_shape=(rows, ds.width),
                                   transform=tr, fill=0, dtype="int32", all_touched=all_touched)
                N += np.bincount(labels.ravel(), minlength=n + 1)
                lab_v = labels[valued]
                V += np.bincount(lab_v, minlength=n + 1)
                S += np.bincount(lab_v, weights=vals, minlength=n + 1).astype(np.int64)
                inside = lab_v > 0
                vi = vals[inside]
                bi = bad[inside]
                hist_in[:101] += np.bincount(vi[~bi], minlength=101)
                hist_in[101] += int(bi.sum())
            if progress:
                print(f"  rows {row0:>6}-{row0 + rows:>6} of {ds.height}", flush=True)
    return {"N": N[1:], "V": V[1:], "S": S[1:], "hist_all": hist_all, "hist_in": hist_in}


def cover_pct(N, S):
    """Mapped cover in percent: S/N with blanks read as 0% tree cover."""
    N = np.asarray(N, dtype=float)
    return np.divide(np.asarray(S, dtype=float), N, out=np.full(N.shape, np.nan), where=N > 0)


def cover_bounds(N, V, S):
    """Arithmetic bounds: every blank cell at 0% (lower) or at 100% (upper)."""
    N = np.asarray(N, dtype=float)
    lower = cover_pct(N, S)
    upper = np.divide(np.asarray(S, float) + 100.0 * (N - np.asarray(V, float)), N,
                      out=np.full(N.shape, np.nan), where=N > 0)
    return lower, upper
