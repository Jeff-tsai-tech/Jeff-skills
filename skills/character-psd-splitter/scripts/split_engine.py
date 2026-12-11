"""
Single-pass commercial character layer extraction, sub-pixel alignment,
original-pixel cut + screened harmonic Poisson reconstruction,
Porter-Duff translucent/fringe solving, and pixel-leak QA engine.
"""

import os
import json
import math
import gc
import shutil
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, sparse
from scipy.sparse import linalg as spla
from skimage.color import rgb2lab, lab2rgb
from skimage.registration import phase_cross_correlation


def load_rgb(path):
    return np.array(Image.open(path).convert('RGB'), dtype=np.float32)


def load_native_original(orig_path, trim_border_px=6, strip_edge_specks=True):
    """
    Load the native original RGBA illustration without resizing or color drift.
    Detects and zeroes 1-2px opaque artifact strips touching the very outer canvas border
    and small detached border specks ONLY in `orig_alpha_clean` (original RGBA stays untouched).
    """
    im = Image.open(orig_path).convert('RGBA')
    w, h = im.size
    rgba = np.array(im, dtype=np.float32)
    rgb = rgba[..., :3]
    alpha = rgba[..., 3]
    alpha_clean = alpha.copy()
    if trim_border_px > 0 and h > trim_border_px * 4:
        # Check bottom strip for detached 1-2px matte artifacts
        gap_row = alpha[h - trim_border_px - 8 : h - trim_border_px, :]
        if gap_row.max() < 10.0 and alpha[h - trim_border_px :, :].max() > 10.0:
            alpha_clean[h - trim_border_px :, :] = 0.0
    if strip_edge_specks and w > 120 and h > 120:
        # Zero small disconnected matte specks touching the outer 40px frame
        fg = alpha_clean > 10.0
        lbl, n_cc = ndimage.label(fg)
        if n_cc > 1:
            sizes = ndimage.sum(fg, lbl, range(1, n_cc + 1))
            main_idx = int(np.argmax(sizes)) + 1
            for ci, sl in enumerate(ndimage.find_objects(lbl), 1):
                if sl is None or ci == main_idx:
                    continue
                if sizes[ci - 1] >= 1200:
                    continue
                ys_s, xs_s = sl
                if ys_s.start < 40 or ys_s.stop > h - 40 or xs_s.start < 40 or xs_s.stop > w - 40:
                    sub = (lbl[ys_s, xs_s] == ci)
                    alpha_clean[ys_s, xs_s][sub] = 0.0
    return w, h, rgba, rgb, alpha, alpha_clean


def inpaint_nearest_rgb(rgb_roi, mask_hole, mask_valid, feather_sigma=1.5):
    """Fill `mask_hole` RGB smoothly from nearest `mask_valid` pixels via Euclidean distance transform."""
    out = rgb_roi.copy()
    if not np.any(mask_hole) or not np.any(mask_valid):
        return out
    _, indices = ndimage.distance_transform_edt(~mask_valid, return_indices=True)
    filled = rgb_roi[indices[0], indices[1]]
    if feather_sigma > 0:
        for c in range(3):
            filled[..., c] = ndimage.gaussian_filter(filled[..., c], sigma=feather_sigma)
    out[mask_hole] = filled[mask_hole]
    return out


def split_anime_eye(crop_2k, eye_box_2k, side='R'):
    """
    Split a single eye ROI inside a 2K face closeup into 7 rig-ready eye layers:
      sclera, iris, highlight_sub, highlight_main, lashes_lower, lashes_upper, crease.
    Uses hue-accurate golden/iris vs coral/red eyeshadow vs white sclera separation.
    """
    x0, y0, x1, y1 = eye_box_2k
    roi = crop_2k[y0:y1, x0:x1].copy()
    rh, rw = roi.shape[:2]
    rgb = roi[..., :3]
    alpha = roi[..., 3]
    fg = alpha > 22.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = rgb.max(axis=-1) - rgb.min(axis=-1)

    # 1) Detached crease above upper lashes + vertical-ridge fallback when eyeshadow bridges them
    lbl, n_cc = ndimage.label(fg)
    crease_m = np.zeros((rh, rw), dtype=bool)
    if n_cc > 1:
        sizes = ndimage.sum(fg, lbl, range(1, n_cc + 1))
        main_idx = int(np.argmax(sizes)) + 1
        main_ys = np.where(lbl == main_idx)[0]
        main_top = int(np.percentile(main_ys, 15))
        for ci in range(1, n_cc + 1):
            if ci == main_idx:
                continue
            ys_c, xs_c = np.where(lbl == ci)
            if len(ys_c) >= 15 and ys_c.mean() < main_top + 18 and (xs_c.max() - xs_c.min()) > (ys_c.max() - ys_c.min()) * 1.4:
                crease_m |= (lbl == ci)
    if np.sum(crease_m) < 20:
        dark_lash_cc = (alpha > 80) & (lum < 70.0)
        for x_col in range(rw):
            ys_col = np.where(dark_lash_cc[:, x_col])[0]
            if len(ys_col):
                top_lash = int(ys_col.min())
                y_lo = max(0, top_lash - 38)
                y_hi = max(0, top_lash - 5)
                if y_hi > y_lo:
                    m_cr = (alpha[y_lo:y_hi, x_col] > 40) & (lum[y_lo:y_hi, x_col] < 155.0)
                    if np.any(m_cr):
                        cy = y_lo + int(np.where(m_cr)[0].mean())
                        if cy + 2 < top_lash and lum[cy + 2:top_lash, x_col].max() > lum[cy, x_col] + 12.0:
                            crease_m[y_lo:y_hi, x_col] = m_cr

    rem = fg & (~crease_m)
    yy, xx = np.ogrid[:rh, :rw]

    # 2) Hue-accurate classification (excludes violet upper-iris shadow from coral eyeshadow)
    rb_diff = np.maximum(r - b, 1.0)
    hue_ratio = (g - b) / rb_diff
    esh = rem & (r > 125.0) & ((r - g) > 30.0) & (g > b - 4.0) & (hue_ratio < 0.36)
    very_dark_lash = rem & (lum < 60.0)

    eb_raw = rem & (~esh) & (~very_dark_lash)
    lbl_eb, neb = ndimage.label(eb_raw)
    if neb > 0:
        sz_eb = ndimage.sum(eb_raw, lbl_eb, range(1, neb + 1))
        eb_main = (lbl_eb == (int(np.argmax(sz_eb)) + 1))
    else:
        eb_main = eb_raw

    gold_raw = eb_main & (r > 120.0) & (g > 80.0) & ((g - b) > 28.0) & ((r - b) > 50.0) & (hue_ratio > 0.36)
    lbl_g, ng = ndimage.label(gold_raw)
    if ng > 0:
        gsizes = ndimage.sum(gold_raw, lbl_g, range(1, ng + 1))
        gold = (lbl_g == (int(np.argmax(gsizes)) + 1))
    else:
        gold = gold_raw

    if np.sum(gold) > 30:
        ay, ax = np.where(gold)
        icx, icy = float(np.median(ax)), float(np.median(ay))
        rx_ir = max(24.0, float(np.percentile(np.abs(ax - icx), 95)) * 1.12)
        ry_ir = max(24.0, float(np.percentile(np.abs(ay - icy), 95)) * 1.25)
    else:
        icx, icy, rx_ir, ry_ir = rw * 0.5, rh * 0.55, rw * 0.22, rh * 0.22

    icy_full = icy - ry_ir * 0.22
    in_iris_ell = (((xx - icx) / max(rx_ir, 10.0)) ** 2 + ((yy - icy_full) / max(ry_ir * 1.18, 10.0)) ** 2) <= 1.0
    in_iris_inner = (((xx - icx) / max(rx_ir * 0.86, 8.0)) ** 2 + ((yy - icy_full) / max(ry_ir * 0.95, 8.0)) ** 2) <= 1.0

    scl_cand = eb_main & (~gold) & (~in_iris_inner) & (((sat < 44.0) & (lum > 175.0)) | ((~in_iris_ell) & (lum > 158.0)))
    lbl_sc, nsc = ndimage.label(scl_cand)
    sclera_core = np.zeros((rh, rw), dtype=bool)
    if nsc > 0:
        sc_sizes = ndimage.sum(scl_cand, lbl_sc, range(1, nsc + 1))
        for idx_s, sz_s in enumerate(sc_sizes, 1):
            if sz_s >= 45:
                sclera_core |= (lbl_sc == idx_s)

    # 3) Specular catchlights strictly inside iris ellipse
    iris_zone_er = ndimage.binary_erosion(in_iris_ell | ndimage.binary_closing(gold, iterations=4), iterations=2)
    hi_cand = rem & iris_zone_er & (lum > 202.0) & ((sat < 68.0) | (lum > 230.0)) & (~sclera_core)
    lbl_h, nh = ndimage.label(hi_cand)
    hl_main_m = np.zeros((rh, rw), dtype=bool)
    hl_sub_m = np.zeros((rh, rw), dtype=bool)
    if nh > 0:
        hsizes = [(int((lbl_h == i).sum()), i) for i in range(1, nh + 1)]
        hsizes.sort(reverse=True)
        hl_main_m = (lbl_h == hsizes[0][1])
        for sz, i in hsizes[1:]:
            if sz >= 12:
                hl_sub_m |= (lbl_h == i)

    # 4) Outer lash+eyeshadow arch & Iris mask
    lash_esh = very_dark_lash | esh
    lbl_dl, ndl = ndimage.label(lash_esh)
    outer_lash_arch = (lbl_dl == (int(np.argmax(ndimage.sum(lash_esh, lbl_dl, range(1, ndl + 1)))) + 1)) if ndl > 0 else lash_esh

    iris_seed = (rem & in_iris_ell & (~outer_lash_arch) & (~sclera_core)) | gold | hl_main_m | hl_sub_m
    iris_m = ndimage.binary_fill_holes(iris_seed) & in_iris_ell & (~sclera_core)
    iris_m &= ~(outer_lash_arch & (yy < icy_full - ry_ir * 0.45))

    iris_valid = iris_m & (~hl_main_m) & (~hl_sub_m) & (~very_dark_lash)
    if np.sum(iris_valid) < 20:
        iris_valid = iris_m & (~hl_main_m) & (~hl_sub_m)
    iris_rgb = inpaint_nearest_rgb(rgb, hl_main_m | hl_sub_m, iris_valid, feather_sigma=1.2)
    iris_alpha = ndimage.gaussian_filter(np.where(iris_m, np.maximum(alpha, 240.0), 0.0), sigma=0.5)
    iris_rgba = np.dstack([iris_rgb, iris_alpha])

    # 5) Eyeball interior & Sclera Stencil
    eyeball_interior = ndimage.binary_fill_holes(sclera_core | iris_m)
    sclera_m = (ndimage.binary_dilation(eyeball_interior, iterations=2) & (~esh) & (~very_dark_lash) & ndimage.binary_dilation(rem, iterations=2)) | eyeball_interior
    sclera_valid = sclera_core & (~iris_m) & (lum > 195.0) & (sat < 35.0)
    if np.sum(sclera_valid) < 20:
        sclera_valid = sclera_core & (~iris_m) & (lum > 180.0) & (sat < 42.0)
    if np.sum(sclera_valid) < 20:
        sclera_valid = sclera_core & (~iris_m)
    sclera_rgb = inpaint_nearest_rgb(rgb, sclera_m & (~sclera_valid), sclera_valid, feather_sigma=2.5)
    sclera_alpha = ndimage.gaussian_filter(np.where(sclera_m, 255.0, 0.0), sigma=0.6)
    sclera_rgba = np.dstack([sclera_rgb, sclera_alpha])

    # 6) Upper & Lower lashes
    ey_ys = np.where(eyeball_interior)[0]
    ey_mid_y = float(np.percentile(ey_ys, 65)) if len(ey_ys) > 20 else rh * 0.65
    outside_eyeball = rem & (~eyeball_interior)
    upper_dil = ndimage.binary_dilation(outside_eyeball & (yy < ey_mid_y), iterations=2)
    lash_lower_m = outside_eyeball & (yy >= ey_mid_y) & (~upper_dil)
    lash_lower_m &= (xx > rw * 0.18) if side == 'R' else (xx < rw * 0.82)
    lash_upper_m = (outside_eyeball & (~lash_lower_m)) & (~sclera_core)

    def pack(mask_bool, src_rgba=None):
        full = np.zeros_like(crop_2k)
        sub = np.zeros_like(roi)
        if src_rgba is not None:
            sub = src_rgba.copy()
            sub[..., 3] *= np.clip(ndimage.gaussian_filter(mask_bool.astype(np.float32), sigma=0.4) * 1.15, 0.0, 1.0)
        else:
            sub[mask_bool] = roi[mask_bool]
        full[y0:y1, x0:x1] = sub
        return full

    return {
        f'eye_{side}_sclera': pack(sclera_m, sclera_rgba),
        f'eye_{side}_iris': pack(iris_m, iris_rgba),
        f'eye_{side}_highlight_sub': pack(hl_sub_m),
        f'eye_{side}_highlight_main': pack(hl_main_m),
        f'eye_{side}_lashes_lower': pack(lash_lower_m),
        f'eye_{side}_lashes_upper': pack(lash_upper_m),
        f'eye_{side}_crease': pack(crease_m),
    }


def split_open_mouth(crop_happy_2k, mouth_box_2k):
    """Split open A-mouth ROI into 4 AIUEO layers: mouth_cavity, mouth_tongue, mouth_teeth, mouth_lip_open."""
    x0, y0, x1, y1 = mouth_box_2k
    roi = crop_happy_2k[y0:y1, x0:x1].copy()
    rh, rw = roi.shape[:2]
    rgb = roi[..., :3]
    alpha = roi[..., 3]
    fg = alpha > 20.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = rgb.max(axis=-1) - rgb.min(axis=-1)

    yy, _ = np.ogrid[:rh, :rw]
    fg_ys = np.where(fg)[0]
    y_mid = float(np.percentile(fg_ys, 45)) if len(fg_ys) else rh * 0.45

    teeth_m = fg & (yy < y_mid + 8) & (lum > 192.0) & (sat < 55.0)
    tongue_m = fg & (yy > y_mid - 10) & (r > 185.0) & (g > 110.0) & (g < 175.0) & (~teeth_m)
    fg_er = ndimage.binary_erosion(fg, iterations=4)
    lip_m = fg & (~fg_er) & (~teeth_m)
    cavity_m = fg_er | teeth_m | tongue_m
    cavity_valid = fg_er & (~teeth_m) & (~tongue_m)
    if np.sum(cavity_valid) < 15:
        cavity_valid = fg & (lum < 140.0)
    cavity_rgb = inpaint_nearest_rgb(rgb, cavity_m & (~cavity_valid), cavity_valid, feather_sigma=2.0)
    cavity_rgba = np.dstack([cavity_rgb, np.where(cavity_m, np.maximum(alpha, 240.0), 0.0)])

    def pack(mask_bool, src_rgba=None):
        full = np.zeros_like(crop_happy_2k)
        sub = np.zeros_like(roi)
        sub[mask_bool] = src_rgba[mask_bool] if src_rgba is not None else roi[mask_bool]
        full[y0:y1, x0:x1] = sub
        return full

    return {
        'mouth_cavity': pack(cavity_m, cavity_rgba),
        'mouth_tongue': pack(tongue_m),
        'mouth_teeth': pack(teeth_m),
        'mouth_lip_open': pack(lip_m),
    }


def resize_rgba(arr, target_w, target_h):
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if im.size != (target_w, target_h):
        im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
    return np.array(im, dtype=np.float32)


def poly_mask(h, w, pts, feather=0.0):
    """Fast feathered polygon mask (uses 1/4-scale Gaussian blur on high-res canvases)."""
    if h >= 2000 and feather >= 2.0:
        sh, sw = h // 4, w // 4
        im = Image.new('L', (sw, sh), 0)
        ImageDraw.Draw(im).polygon([(x / 4.0, y / 4.0) for x, y in pts], fill=255)
        m_s = ndimage.gaussian_filter(np.array(im, dtype=np.float32) / 255.0, sigma=feather / 4.0)
        m_full = Image.fromarray(m_s).resize((w, h), Image.Resampling.BILINEAR)
        return np.array(m_full, dtype=np.float32)
    im = Image.new('L', (w, h), 0)
    ImageDraw.Draw(im).polygon(pts, fill=255)
    m = np.array(im, dtype=np.float32) / 255.0
    if feather > 0:
        m = ndimage.gaussian_filter(m, sigma=feather)
    return m


def apply_mask(rgba, mask_f):
    out = rgba.copy()
    out[..., 3] *= np.clip(mask_f, 0.0, 1.0)
    out[out[..., 3] < 2.0] = 0.0
    return out


def remove_white_bg(rgb, tol=18.0, inner_holes=False, extra_seeds=None, web_box=None):
    """Remove pure white (#FFFFFF) matte with edge unpremultiplication."""
    h, w, _ = rgb.shape
    min_c = rgb.min(axis=-1)
    max_c = rgb.max(axis=-1)
    near_white = (min_c >= 255.0 - tol) & ((max_c - min_c) <= 18.0)

    seed = np.zeros((h, w), dtype=bool)
    seed[0, :] = near_white[0, :]
    seed[-1, :] = near_white[-1, :]
    seed[:, 0] = near_white[:, 0]
    seed[:, -1] = near_white[:, -1]

    if extra_seeds:
        for sx, sy in extra_seeds:
            if 0 <= sy < h and 0 <= sx < w and near_white[sy, sx]:
                seed[sy, sx] = True

    if web_box is not None:
        bx0, by0, bx1, by1 = web_box
        sub_nw = near_white[by0:by1, bx0:bx1]
        labeled, n = ndimage.label(sub_nw)
        if n > 0:
            sizes = ndimage.sum(sub_nw, labeled, range(1, n + 1))
            for idx_lbl, sz in enumerate(sizes, 1):
                if sz > 400:
                    seed[by0:by1, bx0:bx1] |= (labeled == idx_lbl)

    bg = ndimage.binary_propagation(seed, mask=near_white)
    if inner_holes:
        bg |= (min_c >= 244.0) & ((max_c - min_c) <= 12.0)

    alpha = np.where(bg, 0.0, 255.0)
    out_rgb = rgb.copy()

    cur_bg = bg
    for thresh in (170.0, 205.0):
        edge = ndimage.binary_dilation(cur_bg, iterations=1) & (~cur_bg)
        lum = 0.299 * out_rgb[..., 0] + 0.587 * out_rgb[..., 1] + 0.114 * out_rgb[..., 2]
        sat = out_rgb.max(axis=-1) - out_rgb.min(axis=-1)
        fringe = edge & (lum > thresh) & (sat < 38.0)
        if np.any(fringe):
            af = np.clip((250.0 - lum[fringe]) / (250.0 - thresh), 0.0, 1.0)
            new_a = alpha[fringe] * af
            keep = new_a >= 14.0
            f_idx = np.where(fringe)
            alpha[f_idx] = np.where(keep, new_a, 0.0)
            valid_af = np.maximum(af, 0.18)
            for c in range(3):
                ch = out_rgb[..., c][f_idx]
                unpre = (ch - 255.0 * (1.0 - af)) / valid_af
                out_rgb[..., c][f_idx] = np.where(keep, np.clip(unpre, 0.0, 255.0), 0.0)
            cur_bg = alpha < 14.0

    return np.dstack([out_rgb, alpha])


def remove_blue_bg(rgb, sheer=False, inner_holes=True, spill_strength=1.0):
    """Remove chroma-key blue (#0044FF) matte, preserving semi-transparent fabrics and neutral despill."""
    h, w, _ = rgb.shape
    corners = np.concatenate([
        rgb[:16, :16].reshape(-1, 3),
        rgb[:16, -16:].reshape(-1, 3),
        rgb[-16:, :16].reshape(-1, 3),
        rgb[-16:, -16:].reshape(-1, 3),
    ], axis=0)
    bg_vec = np.median(corners, axis=0).astype(np.float32)

    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dist = np.linalg.norm(rgb - bg_vec, axis=-1)
    rg_max = np.maximum(r, g)
    blue_excess = b - rg_max

    is_bg_cand = (dist < 48.0) | ((blue_excess > 115.0) & (r < 75.0) & (g < 125.0))
    if inner_holes:
        bg = is_bg_cand
    else:
        seed = np.zeros((h, w), dtype=bool)
        seed[0, :] = is_bg_cand[0, :]
        seed[-1, :] = is_bg_cand[-1, :]
        seed[:, 0] = is_bg_cand[:, 0]
        seed[:, -1] = is_bg_cand[:, -1]
        bg = ndimage.binary_propagation(seed, mask=is_bg_cand)

    if sheer:
        alpha_f = np.clip(1.0 - (blue_excess - 8.0) / 168.0, 0.0, 1.0)
        opaque_boost = np.clip((dist - 120.0) / 70.0, 0.0, 1.0)
        solid_mask = (blue_excess < 14.0) & (dist > 75.0)
        alpha_f = np.where(solid_mask, 1.0, np.maximum(alpha_f, opaque_boost * 0.82))
        alpha_f = np.where(bg, 0.0, alpha_f)
        alpha_f = np.where(alpha_f < 0.05, 0.0, alpha_f)
    else:
        a_dist = np.clip((dist - 36.0) / 74.0, 0.0, 1.0)
        a_bex = np.clip((138.0 - blue_excess) / 108.0, 0.0, 1.0)
        alpha_f = np.minimum(a_dist, a_bex)
        is_emerald = (g > 85.0) & (g > r + 15.0) & (b < g + 65.0) & (dist > 80.0)
        alpha_f = np.where(is_emerald, np.clip((dist - 40.0) / 40.0, 0.0, 1.0), alpha_f)
        alpha_f = np.where(bg, 0.0, alpha_f)
        alpha_f = np.where(alpha_f < 0.04, 0.0, alpha_f)

    safe_a = np.maximum(alpha_f, 0.14)[..., None]
    fg = (rgb - (1.0 - alpha_f[..., None]) * bg_vec[None, None, :]) / safe_a
    fg = np.clip(fg, 0.0, 255.0)

    if spill_strength > 0:
        fr, fg_c, fb = fg[..., 0], fg[..., 1], fg[..., 2]
        max_rg = np.maximum(fr, fg_c)
        target_b = np.minimum(fb, max_rg + 2.0)
        excess_spill = np.maximum(0.0, fb - target_b)
        fg[..., 2] = np.clip(fb - excess_spill * spill_strength, 0.0, 255.0)

    fg[alpha_f <= 0.001] = 0.0
    return np.dstack([fg, alpha_f * 255.0])


def remove_small_specks(rgba, min_area=20):
    mask = rgba[..., 3] > 18
    labeled, n = ndimage.label(mask)
    if n == 0:
        return rgba
    sizes = ndimage.sum(mask, labeled, range(1, n + 1))
    keep = np.zeros(n + 1, dtype=bool)
    for i, s in enumerate(sizes, 1):
        if s >= min_area:
            keep[i] = True
    out = rgba.copy()
    out[~keep[labeled]] = 0.0
    return out


def composite_over(dst, src, opacity=1.0):
    sa = (src[..., 3:4] / 255.0) * opacity
    da = dst[..., 3:4] / 255.0
    out_a = sa + da * (1.0 - sa)
    safe_a = np.maximum(out_a, 1e-5)
    out_rgb = (src[..., :3] * sa + dst[..., :3] * da * (1.0 - sa)) / safe_a
    dst[..., :3] = np.where(out_a > 1e-4, out_rgb, dst[..., :3])
    dst[..., 3:4] = out_a * 255.0
    return dst


def align_layer_to_orig_edges(rgba_hd, orig_rgb, orig_alpha_clean, name='', max_shift=10.0):
    """ROI-only sub-pixel edge alignment of an extracted 4K layer to the native original."""
    h, w = rgba_hd.shape[:2]
    fg = rgba_hd[..., 3] > 25.0
    if np.sum(fg) < 100:
        return rgba_hd
    ys, xs = np.where(fg)
    pad = int(math.ceil(max_shift)) + 32
    y0, y1 = max(0, int(ys.min()) - pad), min(h, int(ys.max()) + pad + 1)
    x0, x1 = max(0, int(xs.min()) - pad), min(w, int(xs.max()) + pad + 1)

    sub_p = rgba_hd[y0:y1, x0:x1]
    sub_o = orig_rgb[y0:y1, x0:x1]
    sub_oa = orig_alpha_clean[y0:y1, x0:x1]

    rh, rw = sub_p.shape[:2]
    ds = 2 if max(rh, rw) > 1800 else 1
    sub_p_s, sub_o_s, sub_oa_s = (sub_p[::2, ::2], sub_o[::2, ::2], sub_oa[::2, ::2]) if ds == 2 else (sub_p, sub_o, sub_oa)

    lum_p = 0.299 * sub_p_s[..., 0] + 0.587 * sub_p_s[..., 1] + 0.114 * sub_p_s[..., 2]
    lum_o = 0.299 * sub_o_s[..., 0] + 0.587 * sub_o_s[..., 1] + 0.114 * sub_o_s[..., 2]
    fg_er = ndimage.binary_erosion(sub_p_s[..., 3] > 30.0, iterations=1)
    edge_p = np.hypot(ndimage.sobel(lum_p, axis=0), ndimage.sobel(lum_p, axis=1)) * fg_er.astype(np.float32)
    edge_o = np.hypot(ndimage.sobel(lum_o, axis=0), ndimage.sobel(lum_o, axis=1)) * (sub_oa_s > 20.0).astype(np.float32)
    if np.sum(edge_p > 15.0) < 40:
        return rgba_hd

    shift, _, _ = phase_cross_correlation(edge_o, edge_p, upsample_factor=10)
    dy, dx = float(shift[0]) * ds, float(shift[1]) * ds
    dist = math.hypot(dy, dx)
    if 0.25 < dist <= max_shift:
        print(f'  [ALIGN-EDGE] {name}: dy={dy:+.2f}, dx={dx:+.2f}', flush=True)
        out = rgba_hd.copy()
        shifted_sub = np.empty_like(sub_p)
        for c in range(4):
            shifted_sub[..., c] = ndimage.shift(sub_p[..., c], shift=(dy, dx), order=1, mode='nearest')
        out[y0:y1, x0:x1] = np.clip(shifted_sub, 0.0, 255.0)
        return out
    return rgba_hd


def measure_crop_roi_edge_shift(crop_rgba, dst_box, roi_box, orig_rgb, max_shift=12.0):
    """Measure sub-pixel shift of a 2K closeup mapped into `dst_box` against `orig_rgb` within `roi_box`."""
    x0, y0, x1, y1 = dst_box
    rx0, ry0, rx1, ry1 = roi_box
    resized = resize_rgba(crop_rgba, x1 - x0, y1 - y0)
    ix0, iy0 = max(x0, rx0), max(y0, ry0)
    ix1, iy1 = min(x1, rx1), min(y1, ry1)
    if ix1 - ix0 < 16 or iy1 - iy0 < 16:
        return (0.0, 0.0)
    sub_p = resized[iy0 - y0:iy1 - y0, ix0 - x0:ix1 - x0]
    sub_a = orig_rgb[iy0:iy1, ix0:ix1]
    lum_p = 0.299 * sub_p[..., 0] + 0.587 * sub_p[..., 1] + 0.114 * sub_p[..., 2]
    lum_a = 0.299 * sub_a[..., 0] + 0.587 * sub_a[..., 1] + 0.114 * sub_a[..., 2]
    fg_er = ndimage.binary_erosion(sub_p[..., 3] > 30.0, iterations=1)
    edge_p = np.hypot(ndimage.sobel(lum_p, axis=0), ndimage.sobel(lum_p, axis=1)) * fg_er.astype(np.float32)
    edge_a = np.hypot(ndimage.sobel(lum_a, axis=0), ndimage.sobel(lum_a, axis=1)) * (sub_p[..., 3] > 10.0).astype(np.float32)
    if np.sum(edge_p > 15.0) < 25:
        return (0.0, 0.0)
    shift, _, _ = phase_cross_correlation(edge_a, edge_p, upsample_factor=10)
    return (float(np.clip(shift[0], -max_shift, max_shift)), float(np.clip(shift[1], -max_shift, max_shift)))


class PartStore:
    """Memory-efficient tight bounding-box store for extracted parts ([bx0, by0, bx1, by1, crop_f32])."""

    def __init__(self, width, height, pad=36):
        self.W = width
        self.H = height
        self.pad = pad
        self.crops = {}

    def store_full(self, pid, arr):
        nz = arr[..., 3] > 2.0
        if np.any(nz):
            ys, xs = np.where(nz)
            bx0 = max(0, int(xs.min()) - self.pad)
            by0 = max(0, int(ys.min()) - self.pad)
            bx1 = min(self.W, int(xs.max()) + self.pad + 1)
            by1 = min(self.H, int(ys.max()) + self.pad + 1)
            crop = arr[by0:by1, bx0:bx1].copy()
        else:
            bx0, by0, bx1, by1 = 0, 0, 16, 16
            crop = np.zeros((16, 16, 4), dtype=np.float32)
        self.crops[pid] = [bx0, by0, bx1, by1, crop]

    def store_from_box(self, pid, crop_rgba, dst_box, shift_yx=(0.0, 0.0)):
        x0, y0, x1, y1 = dst_box
        tw, th = x1 - x0, y1 - y0
        resized = resize_rgba(crop_rgba, tw, th)
        dy, dx = float(shift_yx[0]), float(shift_yx[1])
        if math.hypot(dy, dx) > 0.15:
            shifted = np.empty_like(resized)
            for c in range(4):
                shifted[..., c] = ndimage.shift(resized[..., c], shift=(dy, dx), order=1, mode='nearest')
            resized = np.clip(shifted, 0.0, 255.0)
        nz = resized[..., 3] > 2.0
        if not np.any(nz):
            self.crops[pid] = [0, 0, 16, 16, np.zeros((16, 16, 4), dtype=np.float32)]
            return
        ys, xs = np.where(nz)
        lx0 = max(0, int(xs.min()) - self.pad)
        ly0 = max(0, int(ys.min()) - self.pad)
        lx1 = min(tw, int(xs.max()) + self.pad + 1)
        ly1 = min(th, int(ys.max()) + self.pad + 1)
        self.crops[pid] = [x0 + lx0, y0 + ly0, x0 + lx1, y0 + ly1, resized[ly0:ly1, lx0:lx1].copy()]

    def align_parts_local(self, target_ids, vis_ids, orig_rgb, orig_alpha_clean, max_shift=16.0):
        """Independently align split parts (left/right limbs, hair locks, shawls, shoes) using unoccluded Sobel edges."""
        running_cov = np.zeros((self.H, self.W), dtype=np.float32)
        front_cov = {}
        for pid in reversed(vis_ids):
            bx0, by0, bx1, by1, crop = self.crops[pid]
            front_cov[pid] = running_cov[by0:by1, bx0:bx1].copy()
            sa = crop[..., 3] / 255.0
            running_cov[by0:by1, bx0:bx1] = sa + running_cov[by0:by1, bx0:bx1] * (1.0 - sa)
        del running_cov

        for pid in target_ids:
            if pid not in self.crops or pid not in front_cov:
                continue
            bx0, by0, bx1, by1, crop = self.crops[pid]
            vis_u = (crop[..., 3] > 25.0) & (front_cov[pid] < 0.25)
            if np.sum(vis_u) < 120:
                continue
            sub_o = orig_rgb[by0:by1, bx0:bx1]
            sub_oa = orig_alpha_clean[by0:by1, bx0:bx1]
            lum_p = 0.299 * crop[..., 0] + 0.587 * crop[..., 1] + 0.114 * crop[..., 2]
            lum_o = 0.299 * sub_o[..., 0] + 0.587 * sub_o[..., 1] + 0.114 * sub_o[..., 2]
            edge_p = np.hypot(ndimage.sobel(lum_p, axis=0), ndimage.sobel(lum_p, axis=1)) * ndimage.binary_erosion(vis_u, iterations=1).astype(np.float32)
            edge_o = np.hypot(ndimage.sobel(lum_o, axis=0), ndimage.sobel(lum_o, axis=1)) * ((sub_oa > 15.0) & (front_cov[pid] < 0.25)).astype(np.float32)
            if np.sum(edge_p > 12.0) < 40:
                continue
            sh, _, _ = phase_cross_correlation(edge_o, edge_p, upsample_factor=10)
            dy, dx = float(sh[0]), float(sh[1])
            if 0.25 < math.hypot(dy, dx) <= max_shift:
                print(f'  [ALIGN-PART] {pid:22s}: dy={dy:+.2f}, dx={dx:+.2f}', flush=True)
                pad_s = int(math.ceil(max(abs(dy), abs(dx)))) + 2
                nbx0, nby0 = max(0, bx0 - pad_s), max(0, by0 - pad_s)
                nbx1, nby1 = min(self.W, bx1 + pad_s), min(self.H, by1 + pad_s)
                padded = np.zeros((nby1 - nby0, nbx1 - nbx0, 4), dtype=np.float32)
                padded[by0 - nby0:by1 - nby0, bx0 - nbx0:bx1 - nbx0] = crop
                shifted = np.empty_like(padded)
                for c in range(4):
                    shifted[..., c] = ndimage.shift(padded[..., c], shift=(dy, dx), order=1, mode='constant', cval=0.0)
                self.crops[pid] = [nbx0, nby0, nbx1, nby1, np.clip(shifted, 0.0, 255.0)]


def solve_harmonic_offset(fg, vis_clean, d_known, lam=3e-4, max_nodes=6000):
    """Solve screened harmonic offset Δd=0 on unk = fg & ~vis_clean with Dirichlet boundary on vis_clean."""
    h, w = fg.shape
    unk = fg & (~vis_clean)
    n_unk = int(np.sum(unk))
    if n_unk == 0 or not np.any(vis_clean):
        return np.zeros((h, w, 3), dtype=np.float32)

    ds = 1 if n_unk <= max_nodes else max(2, int(math.ceil(math.sqrt(n_unk / (max_nodes * 0.85)))))
    if ds > 1:
        ph = ((h + ds - 1) // ds) * ds
        pw = ((w + ds - 1) // ds) * ds
        hs, ws = ph // ds, pw // ds
        fg_p = np.pad(fg, ((0, ph - h), (0, pw - w)), mode='constant', constant_values=False)
        vis_p = np.pad(vis_clean, ((0, ph - h), (0, pw - w)), mode='constant', constant_values=False)
        dk_p = np.pad(d_known, ((0, ph - h), (0, pw - w), (0, 0)), mode='constant', constant_values=0.0)
        fg_s = fg_p.reshape(hs, ds, ws, ds).any(axis=(1, 3))
        vis_cnt = vis_p.reshape(hs, ds, ws, ds).sum(axis=(1, 3))
        vis_s = vis_cnt > 0
        dk_blk = (dk_p * vis_p[..., None]).reshape(hs, ds, ws, ds, 3).sum(axis=(1, 3))
        d_s = np.where(vis_s[..., None], dk_blk / np.maximum(vis_cnt[..., None], 1.0), 0.0).astype(np.float32)
    else:
        hs, ws = h, w
        fg_s, vis_s, d_s = fg, vis_clean, d_known

    unk_s = fg_s & (~vis_s)
    n_nodes = int(np.sum(unk_s))
    if n_nodes == 0:
        return np.zeros((h, w, 3), dtype=np.float32)

    idx_map = np.full((hs, ws), -1, dtype=np.int32)
    idx_map[unk_s] = np.arange(n_nodes, dtype=np.int32)

    diag = np.full(n_nodes, lam, dtype=np.float64)
    B = np.zeros((n_nodes, 3), dtype=np.float64)
    rows_l, cols_l, vals_l = [], [], []

    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        y_src = slice(max(0, -dy), hs - max(0, dy))
        x_src = slice(max(0, -dx), ws - max(0, dx))
        y_nbr = slice(max(0, dy), hs - max(0, -dy))
        x_nbr = slice(max(0, dx), ws - max(0, -dx))

        u_sub = idx_map[y_src, x_src]
        valid_u = u_sub >= 0
        if not np.any(valid_u):
            continue

        v_sub = idx_map[y_nbr, x_nbr]
        m_uu = valid_u & (v_sub >= 0)
        if np.any(m_uu):
            ui, vi = u_sub[m_uu], v_sub[m_uu]
            np.add.at(diag, ui, 1.0)
            rows_l.append(ui)
            cols_l.append(vi)
            vals_l.append(np.full(len(ui), -1.0, dtype=np.float64))

        m_uv = valid_u & vis_s[y_nbr, x_nbr]
        if np.any(m_uv):
            ui = u_sub[m_uv]
            np.add.at(diag, ui, 1.0)
            np.add.at(B, ui, d_s[y_nbr, x_nbr][m_uv])

    rows_l.append(np.arange(n_nodes, dtype=np.int32))
    cols_l.append(np.arange(n_nodes, dtype=np.int32))
    vals_l.append(diag)

    A = sparse.coo_matrix(
        (np.concatenate(vals_l), (np.concatenate(rows_l), np.concatenate(cols_l))),
        shape=(n_nodes, n_nodes),
    ).tocsc()
    sol = spla.spsolve(A, B)
    if sol.ndim == 1:
        sol = sol[:, None]

    off_s = d_s.copy()
    off_s[unk_s] = sol.astype(np.float32)

    if ds > 1:
        off_full = np.empty((h, w, 3), dtype=np.float32)
        for c in range(3):
            off_full[..., c] = ndimage.zoom(off_s[..., c], ds, order=1)[:h, :w]
    else:
        off_full = off_s

    off_full[vis_clean] = d_known[vis_clean]
    return np.clip(off_full, -75.0, 75.0)


def fit_lab_affine(src_lab_vals, ref_lab_vals, shift_only=False):
    scales, shifts = [], []
    for c in range(3):
        sv, rv = src_lab_vals[:, c], ref_lab_vals[:, c]
        s_lo, s_hi = np.percentile(sv, [10, 90])
        r_lo, r_hi = np.percentile(rv, [10, 90])
        s_trim = sv[(sv >= s_lo) & (sv <= s_hi)]
        r_trim = rv[(rv >= r_lo) & (rv <= r_hi)]
        if len(s_trim) < 50:
            s_trim, r_trim = sv, rv
        s_mean, r_mean = float(np.mean(s_trim)), float(np.mean(r_trim))
        s_std, r_std = float(np.std(s_trim)), float(np.std(r_trim))
        sc = 1.0 if (shift_only or s_std <= 2.5) else float(np.clip(r_std / max(s_std, 1.5), 0.92, 1.12))
        sh = float(np.clip(r_mean - sc * s_mean, -14.0, 14.0))
        scales.append(sc)
        shifts.append(sh)
    return scales, shifts


def apply_lab_affine_crop(crop, scales, shifts):
    fg = crop[..., 3] > 2.0
    if not np.any(fg):
        return crop
    lab = rgb2lab(np.clip(crop[..., :3][fg], 0.0, 255.0) / 255.0)
    for c in range(3):
        lab[:, c] = lab[:, c] * scales[c] + shifts[c]
    lab[:, 0] = np.clip(lab[:, 0], 0.0, 100.0)
    rgb_new = np.clip(lab2rgb(lab) * 255.0, 0.0, 255.0).astype(np.float32)
    out = crop.copy()
    out[..., :3][fg] = rgb_new
    return out


def reconstruct_from_original(
    store,
    vis_ids,
    orig_rgb,
    orig_alpha_clean,
    sheer_parts=(),
    large_underlays=(),
    skin_parts=(),
    skin_anchor_ids=('torso_body', 'face_base'),
    skip_calib_ids=('neck_shadow',),
    expr_inherit=None,
    thin_line_parts=(),
    fringe_fix_parts=(),
    wisp_recover_parts=(),
    owner_candidates=(),
    audit_y_limit=None,
    ghost_underlay_ids=(),
    refine_open_sheer=True,
):
    """
    Single-pass reconstruction pipeline:
      5A: Fast foreground-only CIELAB affine pre-calibration for occluded areas
      5B: 100% original-pixel cut on visible regions + screened harmonic Poisson inpaint blending
          + Porter-Duff solving for sheer fabrics and dark-fringe hair/line edges
      5C: Global pure-background overhang clamp + stray original-strand recovery
      5D: Ghost underlay cleanup under sheer areas + open-air sheer Alpha/RGB exponent fidelity
    """
    W, H = store.W, store.H
    y_lim = audit_y_limit or H
    orig_alpha_f = orig_alpha_clean / 255.0
    sheer_set = set(sheer_parts)
    underlay_set = set(large_underlays)
    skin_set = set(skin_parts)
    skip_set = set(skip_calib_ids)
    thin_set = set(thin_line_parts)
    fringe_set = set(fringe_fix_parts)
    wisp_set = set(wisp_recover_parts)

    # --- 5A: CIELAB pre-calibration ---
    running_cov = np.zeros((H, W), dtype=np.float32)
    front_cov = {}
    for pid in reversed(vis_ids):
        bx0, by0, bx1, by1, crop = store.crops[pid]
        front_cov[pid] = running_cov[by0:by1, bx0:bx1].copy()
        sa = crop[..., 3] / 255.0
        running_cov[by0:by1, bx0:bx1] = sa + running_cov[by0:by1, bx0:bx1] * (1.0 - sa)
    del running_cov

    skin_src, skin_ref = [], []
    for spid in skin_anchor_ids:
        if spid not in store.crops or spid not in front_cov:
            continue
        bx0, by0, bx1, by1, crop = store.crops[spid]
        vm = (crop[..., 3] > 180) & (front_cov[spid] * 255.0 < 20) & (orig_alpha_clean[by0:by1, bx0:bx1] > 180)
        if np.sum(vm) > 200:
            skin_src.append(rgb2lab(np.clip(crop[..., :3][vm][::4], 0.0, 255.0) / 255.0))
            skin_ref.append(rgb2lab(np.clip(orig_rgb[by0:by1, bx0:bx1][vm][::4], 0.0, 255.0) / 255.0))
    skin_scales, skin_shifts = (
        fit_lab_affine(np.concatenate(skin_src, axis=0), np.concatenate(skin_ref, axis=0), shift_only=True)
        if skin_src else ([1.0, 1.0, 1.0], [0.0, 0.0, 0.0])
    )

    calib_params = {}
    for pid in vis_ids:
        if pid in skip_set:
            continue
        bx0, by0, bx1, by1, crop = store.crops[pid]
        vm = (crop[..., 3] > 180) & (front_cov[pid] * 255.0 < 20) & (orig_alpha_clean[by0:by1, bx0:bx1] > 180)
        cnt = int(np.sum(vm))
        if pid in skin_set and cnt < 5000:
            scales, shifts = skin_scales, skin_shifts
        elif cnt >= 500:
            src_l = rgb2lab(np.clip(crop[..., :3][vm][::4], 0.0, 255.0) / 255.0)
            ref_l = rgb2lab(np.clip(orig_rgb[by0:by1, bx0:bx1][vm][::4], 0.0, 255.0) / 255.0)
            scales, shifts = fit_lab_affine(src_l, ref_l, shift_only=(pid in skin_set))
        else:
            continue
        calib_params[pid] = (scales, shifts)
        store.crops[pid][4] = apply_lab_affine_crop(crop, scales, shifts)

    if expr_inherit:
        for ep, parent in expr_inherit.items():
            if ep in store.crops and parent in calib_params:
                store.crops[ep][4] = apply_lab_affine_crop(store.crops[ep][4], *calib_params[parent])
    del front_cov
    gc.collect()

    # --- 5B: Original cut + Poisson + Porter-Duff ---
    trans_crops = {}
    running_T = np.ones((H, W), dtype=np.float32)
    for pid in reversed(vis_ids):
        bx0, by0, bx1, by1, crop = store.crops[pid]
        trans_crops[pid] = running_T[by0:by1, bx0:bx1].copy()
        if pid not in skip_set:
            running_T[by0:by1, bx0:bx1] *= (1.0 - crop[..., 3] / 255.0)
    del running_T

    outer_dil = ndimage.binary_dilation(orig_alpha_clean > 4.0, iterations=3).astype(np.float32)
    outer_env = np.clip(ndimage.gaussian_filter(outer_dil, sigma=1.0) * 1.15, 0.0, 1.0)
    del outer_dil

    B_comp = np.zeros((H, W, 4), dtype=np.float32)
    for pid in vis_ids:
        bx0, by0, bx1, by1, crop = store.crops[pid]
        T_i = trans_crops[pid]
        anc_rgb_c = orig_rgb[by0:by1, bx0:bx1]
        anc_af_c = orig_alpha_f[by0:by1, bx0:bx1]

        if pid not in skip_set:
            crop[..., 3] *= outer_env[by0:by1, bx0:bx1]
            a_i = crop[..., 3] / 255.0

            if pid not in sheer_set:
                if pid in wisp_set:
                    rad = 16 if 'hair' in pid else 4
                    cur_fg = crop[..., 3] > 10.0
                    recover = ndimage.binary_dilation(cur_fg, iterations=rad) & (~cur_fg) & (T_i > 0.90) & (anc_af_c > 0.10)
                    if np.any(recover):
                        crop[recover, :3] = anc_rgb_c[recover]
                        crop[recover, 3] = anc_af_c[recover] * 255.0

                overhang = (T_i > 0.94) & (anc_af_c < 0.05) & (crop[..., 3] > 0.0)
                if np.any(overhang):
                    crop[overhang, 3] *= np.clip(anc_af_c[overhang] / 0.05, 0.0, 1.0)

                fg = crop[..., 3] > 6.0
                if pid in underlay_set:
                    raw_vis = fg & (T_i > 0.94) & (crop[..., 3] > 165.0) & (anc_af_c > 0.72)
                    occ_pts = fg & (T_i <= 0.94)
                elif pid in thin_set:
                    raw_vis = fg & (T_i > 0.88) & (crop[..., 3] > 35.0) & (anc_af_c > 0.30)
                    occ_pts = fg & (T_i <= 0.88)
                else:
                    raw_vis = fg & (T_i > 0.90) & (crop[..., 3] > 95.0) & (anc_af_c > 0.45)
                    occ_pts = fg & (T_i <= 0.90)
                occ_buf = ndimage.binary_dilation(occ_pts, iterations=1) if np.any(occ_pts) else np.zeros_like(fg)
                vis_clean = raw_vis & (~occ_buf)

                if np.any(vis_clean):
                    if pid == 'face_base':
                        fg_inner = ndimage.binary_erosion(fg, iterations=14)
                        unk_soft = fg_inner & (~vis_clean)
                        if np.any(unk_soft):
                            sm = np.stack([ndimage.gaussian_filter(crop[..., c], sigma=7.0) for c in range(3)], axis=-1)
                            crop[..., :3] = np.where(unk_soft[..., None], 0.45 * crop[..., :3] + 0.55 * sm, crop[..., :3])

                    d_known = np.where(vis_clean[..., None], anc_rgb_c - crop[..., :3], 0.0)
                    offset = solve_harmonic_offset(fg, vis_clean, d_known, lam=3e-4)
                    crop[..., :3] = np.where(
                        vis_clean[..., None],
                        anc_rgb_c,
                        np.where(fg[..., None], np.clip(crop[..., :3] + offset, 0.0, 255.0), crop[..., :3]),
                    )

                if pid in fringe_set:
                    B_rgb = B_comp[by0:by1, bx0:bx1, :3]
                    B_a = B_comp[by0:by1, bx0:bx1, 3] / 255.0
                    a_cur = crop[..., 3] / 255.0
                    fringe_over = (T_i > 0.90) & (B_a > 0.85) & (anc_af_c > 0.85) & (a_cur > 0.05) & (a_cur < 0.96) & (~vis_clean)
                    if np.any(fringe_over):
                        req_a = np.zeros_like(a_cur)
                        for c in range(3):
                            ac_c, bc_c = anc_rgb_c[..., c], B_rgb[..., c]
                            r_hi = np.where(ac_c > bc_c, (ac_c - bc_c) / np.maximum(255.0 - bc_c, 1.0), 0.0)
                            r_lo = np.where(ac_c < bc_c, (bc_c - ac_c) / np.maximum(bc_c, 1.0), 0.0)
                            req_a = np.maximum(req_a, np.maximum(r_hi, r_lo))
                        new_a = np.clip(np.maximum(a_cur, req_a + 0.02), 0.05, 1.0)
                        solved_rgb = np.clip((anc_rgb_c - (1.0 - new_a[..., None]) * B_rgb) / np.maximum(new_a[..., None], 0.05), 0.0, 255.0)
                        crop[..., :3] = np.where(fringe_over[..., None], solved_rgb, crop[..., :3])
                        crop[..., 3] = np.where(fringe_over, new_a * 255.0, crop[..., 3])
            else:
                if pid in wisp_set:
                    cur_fg = crop[..., 3] > 8.0
                    rec_sh = ndimage.binary_dilation(cur_fg, iterations=12) & (~cur_fg) & (T_i > 0.90) & (anc_af_c > 0.06)
                    if np.any(rec_sh):
                        crop[rec_sh, :3] = anc_rgb_c[rec_sh]
                        crop[rec_sh, 3] = anc_af_c[rec_sh] * 255.0
                    a_i = crop[..., 3] / 255.0
                overhang_sh = (T_i > 0.92) & (anc_af_c < 0.03) & (crop[..., 3] > 0.0)
                if np.any(overhang_sh):
                    crop[overhang_sh, 3] *= np.clip(anc_af_c[overhang_sh] / 0.03, 0.0, 1.0)
                    a_i = crop[..., 3] / 255.0

                m_sheer = (T_i > 0.85) & (a_i > 0.05) & (anc_af_c > 0.05)
                orig_sheer_rgb = crop[..., :3].copy()
                if np.any(m_sheer):
                    w_T = ndimage.gaussian_filter(m_sheer.astype(np.float32), sigma=2.5)
                    w_T = np.where((T_i >= 0.55) & (a_i >= 0.02) & (anc_af_c >= 0.02), w_T, 0.0)
                    B_rgb = B_comp[by0:by1, bx0:bx1, :3]
                    B_a = B_comp[by0:by1, bx0:bx1, 3] / 255.0
                    a_min = np.zeros_like(a_i)
                    for c in range(3):
                        anc_c, b_c = anc_rgb_c[..., c], B_rgb[..., c]
                        req_hi = np.where(anc_c > b_c, (anc_c - b_c) / np.maximum(255.0 - b_c, 1.0), 0.0)
                        req_lo = np.where(anc_c < b_c, (b_c - anc_c) / np.maximum(b_c, 1.0), 0.0)
                        a_min = np.maximum(a_min, np.maximum(req_hi, req_lo))
                    a_over = np.clip(np.maximum(a_i, a_min + 0.03), 0.06, 0.98)
                    a_over = np.where(m_sheer, ndimage.gaussian_filter(a_over, sigma=1.2), a_i)
                    a_over = np.clip(np.maximum(a_over, a_min + 0.015), 0.05, 0.99)
                    rgb_over = np.clip((anc_rgb_c - (1.0 - a_over[..., None]) * B_rgb) / np.maximum(a_over[..., None], 0.05), 0.0, 255.0)
                    bg_mix = np.clip((B_a - 0.08) / 0.72, 0.0, 1.0)
                    target_rgb = anc_rgb_c * (1.0 - bg_mix[..., None]) + rgb_over * bg_mix[..., None]
                    target_a = np.clip(anc_af_c, 0.0, 1.0) * (1.0 - bg_mix) + a_over * bg_mix
                    crop[..., :3] = crop[..., :3] * (1.0 - w_T[..., None]) + target_rgb * w_T[..., None]
                    crop[..., 3] = np.clip((a_i * (1.0 - w_T) + target_a * w_T) * 255.0, 0.0, 255.0)

                    fg_sh = crop[..., 3] > 6.0
                    vis_sh = fg_sh & (T_i > 0.85) & (w_T > 0.65)
                    if np.any(vis_sh) and np.sum(fg_sh & (~vis_sh)) > 500:
                        d_sh = np.where(vis_sh[..., None], crop[..., :3] - orig_sheer_rgb, 0.0)
                        off_sh = solve_harmonic_offset(fg_sh, vis_sh, d_sh, lam=3e-4)
                        unk_sh = fg_sh & (~vis_sh)
                        crop[..., :3] = np.where(unk_sh[..., None], np.clip(orig_sheer_rgb + off_sh, 0.0, 255.0), crop[..., :3])

            crop[crop[..., 3] < 2.0] = 0.0
            store.crops[pid][4] = crop

        composite_over(B_comp[by0:by1, bx0:bx1], crop, 1.0)

    del trans_crops, outer_env, B_comp
    gc.collect()

    # --- 5C: Global pure-background overhang clamp & stray original-strand recovery ---
    outer_clear_bg = orig_alpha_clean[:y_lim, :] < 18.0
    for pid in vis_ids:
        if pid in skip_set:
            continue
        bx0, by0, bx1, by1, crop = store.crops[pid]
        y1_c = min(by1, y_lim)
        if y1_c <= by0:
            continue
        sub_bg = outer_clear_bg[by0:y1_c, bx0:bx1]
        sub_oa = orig_alpha_clean[by0:y1_c, bx0:bx1]
        c_sub = crop[:y1_c - by0]
        clamp_m = sub_bg & (c_sub[..., 3] > sub_oa + 8.0)
        if np.any(clamp_m):
            c_sub[clamp_m, 3] = sub_oa[clamp_m]
            c_sub[c_sub[..., 3] < 2.0] = 0.0
    del outer_clear_bg

    if owner_candidates:
        comp_pre = np.zeros((H, W, 4), dtype=np.float32)
        for pid in vis_ids:
            bx0, by0, bx1, by1, crop = store.crops[pid]
            composite_over(comp_pre[by0:by1, bx0:bx1], crop, 1.0)
        missed_fg = np.zeros((H, W), dtype=bool)
        missed_fg[:y_lim, :] = (orig_alpha_clean[:y_lim, :] > 35.0) & (comp_pre[:y_lim, :, 3] < 25.0)
        del comp_pre
        if np.any(missed_fg):
            lbl_m, _ = ndimage.label(missed_fg)
            recovered_px = 0
            for idx_m, sl in enumerate(ndimage.find_objects(lbl_m), 1):
                if sl is None:
                    continue
                ys_s, xs_s = sl
                sub_mask = (lbl_m[ys_s, xs_s] == idx_m)
                area_m = int(sub_mask.sum())
                if area_m < 8:
                    continue
                cy, cx = (ys_s.start + ys_s.stop) * 0.5, (xs_s.start + xs_s.stop) * 0.5
                best_pid, best_dist = None, 1e9
                for cpid in owner_candidates:
                    if cpid not in store.crops:
                        continue
                    bx0, by0, bx1, by1, crop = store.crops[cpid]
                    if not (bx0 - 200 <= cx <= bx1 + 200 and by0 - 200 <= cy <= by1 + 200):
                        continue
                    c_ys, c_xs = np.where(crop[..., 3] > 30.0)
                    if len(c_ys) == 0:
                        continue
                    md = float(math.sqrt(float(((c_ys + by0 - cy) ** 2 + (c_xs + bx0 - cx) ** 2).min())))
                    if md < best_dist:
                        best_dist, best_pid = md, cpid
                if best_pid is not None and best_dist <= 180.0:
                    bx0, by0, bx1, by1, crop = store.crops[best_pid]
                    ny0, ny1 = min(by0, max(0, ys_s.start - 16)), max(by1, min(H, ys_s.stop + 16))
                    nx0, nx1 = min(bx0, max(0, xs_s.start - 16)), max(bx1, min(W, xs_s.stop + 16))
                    if (nx0, ny0, nx1, ny1) != (bx0, by0, bx1, by1):
                        new_crop = np.zeros((ny1 - ny0, nx1 - nx0, 4), dtype=np.float32)
                        new_crop[by0 - ny0:by1 - ny0, bx0 - nx0:bx1 - nx0] = crop
                        crop = new_crop
                        store.crops[best_pid] = [nx0, ny0, nx1, ny1, crop]
                        bx0, by0 = nx0, ny0
                    crop_sub = crop[ys_s.start - by0:ys_s.stop - by0, xs_s.start - bx0:xs_s.stop - bx0]
                    crop_sub[sub_mask, :3] = orig_rgb[ys_s, xs_s][sub_mask]
                    crop_sub[sub_mask, 3] = orig_alpha_clean[ys_s, xs_s][sub_mask]
                    recovered_px += area_m
            print(f'  [RECOVER] Restored {recovered_px} missed 1.png foreground pixels into nearest owner parts.', flush=True)
        del missed_fg
        gc.collect()

    # --- 5D: Ghost underlay clamp & open-air sheer Alpha/RGB exponent fidelity ---
    if refine_open_sheer and sheer_parts:
        if ghost_underlay_ids:
            sheer_a_only = np.zeros((H, W), dtype=np.float32)
            for pid in sheer_parts:
                if pid in store.crops:
                    bx0, by0, bx1, by1, crop = store.crops[pid]
                    sa = crop[..., 3] / 255.0
                    sheer_a_only[by0:by1, bx0:bx1] = sa + sheer_a_only[by0:by1, bx0:bx1] * (1.0 - sa)
            ghost_zone = np.zeros((H, W), dtype=bool)
            ghost_zone[:y_lim, :] = (orig_alpha_clean[:y_lim, :] < 230.0) & (sheer_a_only[:y_lim, :] > 0.08)
            ghost_keep = 1.0 - ndimage.gaussian_filter(ghost_zone.astype(np.float32), sigma=1.2)
            for upid in ghost_underlay_ids:
                if upid in store.crops:
                    bx0, by0, bx1, by1, crop = store.crops[upid]
                    crop[..., 3] *= ghost_keep[by0:by1, bx0:bx1]
                    crop[crop[..., 3] < 2.0] = 0.0
            del sheer_a_only, ghost_zone, ghost_keep

        non_sheer_a = np.zeros((H, W), dtype=np.float32)
        comp_all = np.zeros((H, W, 4), dtype=np.float32)
        for pid in vis_ids:
            bx0, by0, bx1, by1, crop = store.crops[pid]
            composite_over(comp_all[by0:by1, bx0:bx1], crop, 1.0)
            if pid not in sheer_set:
                sa = crop[..., 3] / 255.0
                non_sheer_a[by0:by1, bx0:bx1] = sa + non_sheer_a[by0:by1, bx0:bx1] * (1.0 - sa)

        open_sheer = np.zeros((H, W), dtype=bool)
        open_sheer[:y_lim, :] = (
            (non_sheer_a[:y_lim, :] < 0.06)
            & (orig_alpha_clean[:y_lim, :] > 8.0)
            & (orig_alpha_clean[:y_lim, :] < 252.0)
            & (comp_all[:y_lim, :, 3] > 8.0)
        )
        if np.any(open_sheer):
            target_af = np.clip(orig_alpha_clean / 255.0, 0.0, 0.995)
            comp_af = np.clip(comp_all[..., 3] / 255.0, 0.01, 0.995)
            p_exp = np.where(
                open_sheer,
                np.clip(np.log(1.0 - target_af) / np.minimum(np.log(1.0 - comp_af), -1e-4), 0.12, 3.0),
                1.0,
            )
            for pid in sheer_parts:
                if pid not in store.crops:
                    continue
                bx0, by0, bx1, by1, crop = store.crops[pid]
                m_sub = open_sheer[by0:by1, bx0:bx1] & (crop[..., 3] > 4.0)
                if np.any(m_sub):
                    a_f = np.clip(crop[..., 3] / 255.0, 0.0, 0.995)
                    new_a = 1.0 - np.power(1.0 - a_f, p_exp[by0:by1, bx0:bx1])
                    crop[m_sub, 3] = np.clip(new_a[m_sub] * 255.0, 0.0, 255.0)

            B_sh = np.zeros((H, W, 4), dtype=np.float32)
            T_sh = np.ones((H, W), dtype=np.float32)
            trans_sh = {}
            for pid in reversed(vis_ids):
                bx0, by0, bx1, by1, crop = store.crops[pid]
                trans_sh[pid] = T_sh[by0:by1, bx0:bx1].copy()
                T_sh[by0:by1, bx0:bx1] *= (1.0 - crop[..., 3] / 255.0)
            for pid in vis_ids:
                bx0, by0, bx1, by1, crop = store.crops[pid]
                if pid in sheer_set:
                    m_top = open_sheer[by0:by1, bx0:bx1] & (trans_sh[pid] > 0.90) & (crop[..., 3] > 6.0)
                    if np.any(m_top):
                        a_c = np.maximum(crop[..., 3:4] / 255.0, 0.04)
                        b_sub = B_sh[by0:by1, bx0:bx1]
                        b_rgb = b_sub[..., :3]
                        b_a = b_sub[..., 3:4] / 255.0
                        out_a = a_c + b_a * (1.0 - a_c)
                        solved = np.clip((orig_rgb[by0:by1, bx0:bx1] * out_a - b_rgb * b_a * (1.0 - a_c)) / a_c, 0.0, 255.0)
                        crop[m_top, :3] = solved[m_top]
                composite_over(B_sh[by0:by1, bx0:bx1], crop, 1.0)
            del B_sh, T_sh, trans_sh
        del non_sheer_a, comp_all, open_sheer
        gc.collect()


def emit_parts_and_rig(store, part_meta, out_dir, orig_path, manifest_extra=None):
    """Write tight padded RGBA PNGs + original reference + rig.json."""
    out_parts = os.path.join(out_dir, 'parts')
    out_ref = os.path.join(out_dir, 'reference')
    os.makedirs(out_parts, exist_ok=True)
    os.makedirs(out_ref, exist_ok=True)
    for fn in os.listdir(out_parts):
        if fn.endswith('.png'):
            os.remove(os.path.join(out_parts, fn))
    shutil.copy2(orig_path, os.path.join(out_ref, 'original.png'))

    parts_manifest = []
    for zidx, m in enumerate(part_meta):
        pid, pad, name, name_zh, group, pivot, cols, rows, inpainted, note, def_vis, clip_by = m
        bx0, by0, bx1, by1, crop = store.crops[pid]
        pad_hd = pad * 2
        mask_c = crop[..., 3] > 8
        if not np.any(mask_c):
            print(f'  [WARN] {pid} is empty!', flush=True)
            Image.fromarray(np.zeros((16, 16, 4), dtype=np.uint8)).save(os.path.join(out_parts, f'{pid}.png'))
            bounds = {'x': 0, 'y': 0, 'w': 16, 'h': 16}
        else:
            ys, xs = np.where(mask_c)
            cx0 = max(0, int(xs.min()) - pad_hd)
            cy0 = max(0, int(ys.min()) - pad_hd)
            cx1 = min(crop.shape[1] - 1, int(xs.max()) + pad_hd)
            cy1 = min(crop.shape[0] - 1, int(ys.max()) + pad_hd)
            cropped_u8 = np.clip(crop[cy0:cy1 + 1, cx0:cx1 + 1], 0, 255).astype(np.uint8)
            Image.fromarray(cropped_u8).save(os.path.join(out_parts, f'{pid}.png'))
            bounds = {'x': bx0 + cx0, 'y': by0 + cy0, 'w': cx1 - cx0 + 1, 'h': cy1 - cy0 + 1}
        entry = {
            'id': pid, 'name': name, 'nameZh': name_zh, 'group': group,
            'zIndex': zidx, 'pivot': pivot, 'meshCols': cols, 'meshRows': rows,
            'src': f'./parts/{pid}.png', 'bounds': bounds, 'visible': def_vis,
            'opacity': 1.0, 'inpainted': inpainted, 'note': note,
        }
        if clip_by:
            entry['clipBy'] = clip_by
        parts_manifest.append(entry)

    manifest = {
        'modelName': '角色立绘商业级拆图套件',
        'modelEngine': '原生原图直切 + Nano Banana 3 模具 + 泊松无缝补全',
        'version': '1.0.0',
        'canvasWidth': store.W,
        'canvasHeight': store.H,
        'psdFile': './model-HD.psd',
        'parts': parts_manifest,
    }
    if manifest_extra:
        manifest.update(manifest_extra)
    with open(os.path.join(out_dir, 'rig.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


def over_bg(rgba_arr, bg_rgb=(255, 255, 255)):
    out = np.empty((rgba_arr.shape[0], rgba_arr.shape[1], 3), dtype=np.uint8)
    af = rgba_arr[..., 3:4] / 255.0
    out[:] = np.clip(rgba_arr[..., :3] * af + np.array(bg_rgb, dtype=np.float32) * (1.0 - af), 0, 255).astype(np.uint8)
    return out


def run_pixel_audit_and_qa(
    out_dir,
    qa_dir,
    orig_rgba,
    store,
    manifest,
    face_box,
    detail_boxes,
    strip_subsets,
    regions=None,
    audit_y_limit=None,
    dark_rois=None,
):
    """Reload disk PNGs, compute full/regional RGB MAE, dark-bg & alpha audit, and emit 5 QA images."""
    os.makedirs(qa_dir, exist_ok=True)
    W, H = store.W, store.H
    y_lim = audit_y_limit or H
    orig_alpha = orig_rgba[..., 3]

    comp_disk = np.zeros((H, W, 4), dtype=np.float32)
    for p in manifest['parts']:
        if not p['visible']:
            continue
        im = np.array(Image.open(os.path.join(out_dir, p['src'])).convert('RGBA'), dtype=np.float32)
        b = p['bounds']
        composite_over(comp_disk[b['y']:b['y'] + b['h'], b['x']:b['x'] + b['w']], im, 1.0)

    orig_w = over_bg(orig_rgba, (255, 255, 255)).astype(np.float32)
    comp_w = over_bg(comp_disk, (255, 255, 255)).astype(np.float32)
    m_op = orig_alpha[:y_lim, :] > 180.0
    diff_op = comp_disk[:y_lim, :][m_op, :3] - orig_rgba[:y_lim, :][m_op, :3]
    total_mae = float(np.abs(diff_op).mean())
    print(f'[AUDIT] Full opaque RGB bias={diff_op.mean(axis=0).round(3)}, total MAE={total_mae:.3f}', flush=True)

    if regions:
        for rname, (ry0, ry1, rx0, rx1) in regions:
            rm = orig_alpha[ry0:ry1, rx0:rx1] > 180.0
            if np.any(rm):
                d = comp_w[ry0:ry1, rx0:rx1][rm] - orig_w[ry0:ry1, rx0:rx1][rm]
                print(f'  Region {rname:12s}: RGB MAE={np.abs(d).mean():.3f}, max={np.abs(d).max():.1f}', flush=True)

    abs_diff_w = np.abs(comp_w[:y_lim] - orig_w[:y_lim])
    max_diff = abs_diff_w.max(axis=-1)
    labeled, n_cc = ndimage.label(max_diff > 30.0)
    cc_list = []
    if n_cc > 0:
        for idx_cc, sl in enumerate(ndimage.find_objects(labeled), 1):
            if sl is None:
                continue
            ys_s, xs_s = sl
            sub_m = (labeled[ys_s, xs_s] == idx_cc)
            area = int(sub_m.sum())
            if area < 80:
                continue
            y0, y1, x0, x1 = ys_s.start, ys_s.stop, xs_s.start, xs_s.stop
            cc_list.append((
                area, x0, y0, x1, y1,
                float(max_diff[y0:y1, x0:x1][sub_m].mean()),
                float(max_diff[y0:y1, x0:x1][sub_m].max()),
                float(orig_alpha[y0:y1, x0:x1][sub_m].mean()),
                float(comp_disk[y0:y1, x0:x1, 3][sub_m].mean()),
            ))
    cc_list.sort(reverse=True)
    print(f'[AUDIT] Connected components (max RGB diff > 30, area >= 80px): total={len(cc_list)}', flush=True)
    for i, item in enumerate(cc_list[:15], 1):
        area, x0, y0, x1, y1, md, mx, oa, ca = item
        print(f'  #{i:02d} area={area:5d} box=({x0:4d},{y0:4d},{x1:4d},{y1:4d}) mean={md:5.1f} peak={mx:5.1f} origA={oa:5.1f} compA={ca:5.1f}', flush=True)

    # 1) Face 3x diff heatmap
    fx0, fy0, fx1, fy1 = face_box
    fw, fh = fx1 - fx0, fy1 - fy0
    f_orig = over_bg(orig_rgba[fy0:fy1, fx0:fx1], (255, 255, 255))
    f_comp = over_bg(comp_disk[fy0:fy1, fx0:fx1], (255, 255, 255))
    f_diff3 = np.clip(np.abs(f_comp.astype(np.float32) - f_orig.astype(np.float32)) * 3.0, 0, 255).astype(np.uint8)
    diag_f = Image.new('RGB', (fw * 3, fh))
    diag_f.paste(Image.fromarray(f_orig), (0, 0))
    diag_f.paste(Image.fromarray(f_comp), (fw, 0))
    diag_f.paste(Image.fromarray(f_diff3), (fw * 2, 0))
    diag_f.save(os.path.join(qa_dir, 'diag_face_diff.png'))

    # 2) Full 3x diff heatmap
    full_diff_pil = Image.fromarray(np.clip(abs_diff_w * 3.0, 0, 255).astype(np.uint8)).resize((768, int(round(768 * y_lim / W))), Image.Resampling.BILINEAR)
    draw_d = ImageDraw.Draw(full_diff_pil)
    sx_d, sy_d = full_diff_pil.width / float(W), full_diff_pil.height / float(y_lim)
    for i, item in enumerate(cc_list[:15], 1):
        _, x0, y0, x1, y1, *_ = item
        rx0, ry0 = int(x0 * sx_d), int(y0 * sy_d)
        rx1, ry1 = max(int(x1 * sx_d), rx0 + 4), max(int(y1 * sy_d), ry0 + 4)
        draw_d.rectangle([rx0, ry0, rx1, ry1], outline=(255, 70, 120), width=2)
        draw_d.text((rx0 + 2, max(0, ry0 - 12)), f'#{i}', fill=(255, 230, 80))
    full_diff_pil.save(os.path.join(qa_dir, 'diag_full_audit_diff.png'))

    # 3) 50% split comparison + detail crops
    orig_bg = over_bg(orig_rgba, (246, 248, 252))
    comp_bg = over_bg(comp_disk, (246, 248, 252))
    split_img = comp_bg.copy()
    split_img[:, :W // 2] = orig_bg[:, :W // 2]
    split_img[:, W // 2 - 3:W // 2 + 3] = [244, 114, 182]
    sp_h = 1600
    sp_w = int(round(sp_h * W / H))
    qa_split = Image.new('RGB', (sp_w + 420, sp_h), (24, 28, 36))
    qa_split.paste(Image.fromarray(split_img).resize((sp_w, sp_h), Image.Resampling.LANCZOS), (0, 0))
    comp_pil = Image.fromarray(comp_bg)
    for idx_z, zb in enumerate(detail_boxes[:4]):
        qa_split.paste(comp_pil.crop(zb).resize((400, 400), Image.Resampling.LANCZOS), (sp_w + 10, idx_z * 400))
    qa_split.save(os.path.join(qa_dir, 'sanity_split.png'))

    # 4) Stripped occlusion panels
    if strip_subsets:
        pw_s = 600
        ph_s = int(round(pw_s * H / W))
        strip_img = Image.new('RGB', (pw_s * len(strip_subsets), ph_s), (246, 248, 252))
        for idx_s, vis_set in enumerate(strip_subsets):
            canvas = np.zeros((H, W, 4), dtype=np.float32)
            canvas[..., :3] = (246, 248, 252)
            canvas[..., 3] = 255.0
            for p in manifest['parts']:
                if p['id'] in vis_set:
                    bx0, by0, bx1, by1, crop = store.crops[p['id']]
                    composite_over(canvas[by0:by1, bx0:bx1], crop, 1.0)
            tile = Image.fromarray(np.clip(canvas[..., :3], 0, 255).astype(np.uint8)).resize((pw_s, ph_s), Image.Resampling.LANCZOS)
            strip_img.paste(tile, (idx_s * pw_s, 0))
        strip_img.save(os.path.join(qa_dir, 'sanity_stripped.png'))

    # 5) Dark-background (#1e2330) & Semi-transparent Alpha QA
    orig_dark = over_bg(orig_rgba, (30, 35, 48)).astype(np.float32)
    comp_dark = over_bg(comp_disk, (30, 35, 48)).astype(np.float32)
    roi_list = list(dark_rois) if dark_rois else [
        ('face', face_box),
        ('full_body', (0, 0, W, y_lim)),
    ]
    dark_fg_mae, semi_dark_mae = 0.0, 0.0
    print('[DARK-AUDIT] Dark-bg (#1e2330) & Semi-transparent Alpha Audit:', flush=True)
    tiles = []
    for rname, (rx0, ry0, rx1, ry1) in roi_list:
        oa_r = orig_alpha[ry0:ry1, rx0:rx1]
        ca_r = comp_disk[ry0:ry1, rx0:rx1, 3]
        fg_r = (oa_r > 10.0) | (ca_r > 10.0)
        dr = np.abs(comp_dark[ry0:ry1, rx0:rx1] - orig_dark[ry0:ry1, rx0:rx1])
        d_mae = float(dr[fg_r].mean()) if np.any(fg_r) else 0.0
        semi_r = (oa_r > 10.0) & (oa_r < 245.0)
        s_mae = float(dr[semi_r].mean()) if np.any(semi_r) else 0.0
        if rname == 'full_body':
            dark_fg_mae, semi_dark_mae = d_mae, s_mae
        semi_info = (
            f'semi_px={int(semi_r.sum())} origA={oa_r[semi_r].mean():.1f} compA={ca_r[semi_r].mean():.1f} semi_darkMAE={s_mae:.2f}'
            if np.any(semi_r) else 'semi_px=0'
        )
        print(f'  {rname:12s}: darkMAE_fg={d_mae:.2f}, {semi_info}', flush=True)
        if rname != 'full_body' and len(tiles) < 3:
            o_t = Image.fromarray(orig_dark[ry0:ry1, rx0:rx1].astype(np.uint8))
            c_t = Image.fromarray(comp_dark[ry0:ry1, rx0:rx1].astype(np.uint8))
            d_t = Image.fromarray(np.clip(dr * 3.0, 0, 255).astype(np.uint8))
            tw = max(64, int(round(420 * (rx1 - rx0) / max(1, ry1 - ry0))))
            row_im = Image.new('RGB', (tw * 3, 420), (30, 35, 48))
            row_im.paste(o_t.resize((tw, 420), Image.Resampling.LANCZOS), (0, 0))
            row_im.paste(c_t.resize((tw, 420), Image.Resampling.LANCZOS), (tw, 0))
            row_im.paste(d_t.resize((tw, 420), Image.Resampling.LANCZOS), (tw * 2, 0))
            tiles.append(row_im)
    if tiles:
        max_w = max(t.width for t in tiles)
        dark_cmp = Image.new('RGB', (max_w, sum(t.height for t in tiles)), (20, 24, 33))
        yy_c = 0
        for t in tiles:
            dark_cmp.paste(t, (0, yy_c))
            yy_c += t.height
        dark_cmp.save(os.path.join(qa_dir, 'diag_dark_compare.png'))

    return {'total_mae': total_mae, 'leak_components': len(cc_list), 'dark_fg_mae': dark_fg_mae, 'semi_dark_mae': semi_dark_mae}
