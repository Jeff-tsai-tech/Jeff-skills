"""
Universal interactive 3D exploded-layer viewer + gallery + complementary curtain comparator.

Usage:
  python build_viewer.py --dir <parts_dir> [--out <index.html>] [--title <page_title>]
"""

import os
import json
import argparse

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__ · 3D 立体拆层检视台</title>
<style>
  :root {
    --bg: #0b0e14;
    --surface: #141821;
    --surface-2: #1c2230;
    --surface-3: #262e40;
    --border: rgba(255, 255, 255, 0.085);
    --border-strong: rgba(255, 255, 255, 0.18);
    --text: #f0f4fc;
    --text-muted: #94a0b8;
    --accent: #f472b6;
    --accent-cyan: #38bdf8;
    --accent-emerald: #34d399;
    --accent-soft: rgba(244, 114, 182, 0.16);
    --radius: 14px;
    --shadow: 0 16px 44px rgba(0, 0, 0, 0.48);
  }

  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    min-height: 100vh;
    -webkit-font-smoothing: antialiased;
  }

  /* Preview backgrounds */
  .bg-studio {
    background:
      radial-gradient(circle at 50% 38%, rgba(244, 114, 182, 0.11) 0%, rgba(56, 189, 248, 0.05) 36%, rgba(11, 14, 20, 0.98) 78%),
      #0b0e14;
  }
  .bg-checker {
    background-color: #1e2330;
    background-image:
      linear-gradient(45deg, #282e3d 25%, transparent 25%),
      linear-gradient(-45deg, #282e3d 25%, transparent 25%),
      linear-gradient(45deg, transparent 75%, #282e3d 75%),
      linear-gradient(-45deg, transparent 75%, #282e3d 75%);
    background-size: 20px 20px;
    background-position: 0 0, 0 10px, 10px -10px, -10px 0px;
  }
  .bg-checker-light {
    background-color: #f3f5f9;
    background-image:
      linear-gradient(45deg, #e1e6f0 25%, transparent 25%),
      linear-gradient(-45deg, #e1e6f0 25%, transparent 25%),
      linear-gradient(45deg, transparent 75%, #e1e6f0 75%),
      linear-gradient(-45deg, transparent 75%, #e1e6f0 75%);
    background-size: 20px 20px;
    background-position: 0 0, 0 10px, 10px -10px, -10px 0px;
  }
  .bg-dark { background: #090b10; }
  .bg-white { background: #ffffff; }
  .bg-green { background: #00c853; }

  /* Header */
  header {
    position: sticky;
    top: 0;
    z-index: 60;
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    background: rgba(11, 14, 20, 0.86);
    border-bottom: 1px solid var(--border);
    padding: 12px 22px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .brand-thumb {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    object-fit: cover;
    object-position: center 14%;
    border: 1px solid var(--border-strong);
    background: #1a1f2b;
  }
  .brand h1 {
    margin: 0;
    font-size: 15.5px;
    font-weight: 650;
    letter-spacing: -0.01em;
  }
  .brand .meta {
    margin-top: 2px;
    font-size: 11.5px;
    color: var(--text-muted);
    display: flex;
    gap: 7px;
    flex-wrap: wrap;
  }
  .pill-badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 500;
    background: var(--surface-2);
    border: 1px solid var(--border);
    color: var(--text-muted);
  }
  .pill-badge.accent {
    background: var(--accent-soft);
    border-color: rgba(244, 114, 182, 0.35);
    color: #f9a8d4;
  }
  .pill-badge.emerald {
    background: rgba(52, 211, 153, 0.14);
    border-color: rgba(52, 211, 153, 0.35);
    color: #6ee7b7;
  }

  .nav-tabs {
    display: inline-flex;
    background: var(--surface);
    padding: 4px;
    border-radius: 12px;
    border: 1px solid var(--border);
    gap: 4px;
  }
  .nav-tab {
    border: none;
    background: transparent;
    color: var(--text-muted);
    padding: 7px 14px;
    border-radius: 9px;
    font-size: 13px;
    font-weight: 550;
    cursor: pointer;
    transition: all 0.16s ease;
  }
  .nav-tab:hover { color: var(--text); }
  .nav-tab.active {
    background: linear-gradient(135deg, rgba(244, 114, 182, 0.25), rgba(56, 189, 248, 0.18));
    color: #fff;
    box-shadow: inset 0 0 0 1px rgba(244, 114, 182, 0.38);
  }

  .bg-switcher {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--surface);
    padding: 5px 8px;
    border-radius: 10px;
    border: 1px solid var(--border);
    font-size: 12px;
    color: var(--text-muted);
  }
  .bg-dot {
    width: 21px;
    height: 21px;
    border-radius: 6px;
    border: 2px solid rgba(255,255,255,0.12);
    cursor: pointer;
    transition: transform 0.15s, border-color 0.15s;
  }
  .bg-dot:hover { transform: scale(1.1); }
  .bg-dot.active { border-color: var(--accent); }

  main {
    max-width: 1640px;
    margin: 0 auto;
    padding: 16px 22px 48px;
  }
  .view-section { display: none; }
  .view-section.active { display: block; }

  .btn {
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    padding: 6px 11px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 550;
    cursor: pointer;
    transition: all 0.15s;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
  }
  .btn:hover { background: var(--surface-3); border-color: var(--border-strong); }
  .btn.active {
    background: var(--accent-soft);
    border-color: rgba(244, 114, 182, 0.55);
    color: #fbcfe8;
  }
  .btn.primary {
    background: linear-gradient(135deg, #ec4899, #8b5cf6);
    border-color: transparent;
    color: #fff;
    box-shadow: 0 4px 16px rgba(236, 72, 153, 0.35);
  }
  .btn.primary:hover { filter: brightness(1.08); }

  .mini-btn {
    border: 1px solid var(--border);
    background: var(--surface-3);
    color: var(--text-muted);
    border-radius: 6px;
    font-size: 11px;
    padding: 3px 7px;
    cursor: pointer;
  }
  .mini-btn:hover { color: #fff; border-color: var(--accent); }

  /* ======================== 3D DIORAMA VIEW ======================== */
  .diorama-layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 360px;
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 1080px) {
    .diorama-layout { grid-template-columns: 1fr; }
  }

  .stage3d-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }

  .stage3d-topbar {
    padding: 11px 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: rgba(20, 24, 33, 0.92);
  }
  .btn-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }

  .viewport3d {
    position: relative;
    height: 76vh;
    min-height: 600px;
    overflow: hidden;
    user-select: none;
    cursor: grab;
    perspective: 2200px;
    perspective-origin: 50% 50%;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .viewport3d:active { cursor: grabbing; }

  /* Subtle 3D floor grid + depth ruler */
  .scene3d-root {
    position: relative;
    flex-shrink: 0;
    width: 3072px;
    height: 5456px;
    transform-style: preserve-3d;
    will-change: transform;
  }

  .floor-grid-3d {
    position: absolute;
    left: 50%;
    top: 50%;
    width: 6400px;
    height: 7400px;
    margin-left: -3200px;
    margin-top: -3700px;
    transform: translateY(2080px) rotateX(90deg);
    background-image:
      linear-gradient(rgba(56, 189, 248, 0.14) 3px, transparent 3px),
      linear-gradient(90deg, rgba(56, 189, 248, 0.14) 3px, transparent 3px);
    background-size: 220px 220px;
    mask-image: radial-gradient(ellipse at center, rgba(0,0,0,0.85) 10%, transparent 66%);
    -webkit-mask-image: radial-gradient(ellipse at center, rgba(0,0,0,0.85) 10%, transparent 66%);
    pointer-events: none;
    transform-style: preserve-3d;
  }

  /* Spine axis line showing Z depth from back to front */
  .z-axis-rail {
    position: absolute;
    left: 50%;
    top: 4040px;
    width: 8px;
    height: 8px;
    transform-style: preserve-3d;
    pointer-events: none;
  }

  /* Individual 3D Layer Slice */
  .slice3d {
    position: absolute;
    left: 0;
    top: 0;
    width: 3072px;
    height: 5456px;
    transform-style: preserve-3d;
    pointer-events: none;
    transition: transform 0.55s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease;
  }
  .slice3d.instant {
    transition: opacity 0.18s ease !important;
  }
  .slice3d.dimmed {
    opacity: 0.14 !important;
  }
  .slice3d.focused .slice-box {
    box-shadow:
      0 0 0 4px rgba(244, 114, 182, 0.95),
      0 0 48px rgba(244, 114, 182, 0.45);
    background: rgba(244, 114, 182, 0.08);
  }

  .slice-box {
    position: absolute;
    pointer-events: auto;
    cursor: pointer;
    border-radius: 10px;
    transition: box-shadow 0.2s ease, background 0.2s ease, border-color 0.2s ease;
  }
  .show-frames .slice-box {
    border: 2px solid rgba(148, 163, 184, 0.24);
    background: rgba(255, 255, 255, 0.025);
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.22);
  }
  .show-frames .slice3d.is-inpainted .slice-box {
    border-color: rgba(52, 211, 153, 0.42);
  }
  .slice-box:hover {
    box-shadow:
      0 0 0 4px rgba(56, 189, 248, 0.9),
      0 0 36px rgba(56, 189, 248, 0.35);
    background: rgba(56, 189, 248, 0.08);
  }

  .slice-box img {
    display: block;
    width: 100%;
    height: 100%;
    pointer-events: none;
    filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.28));
  }

  /* 3D Floating Callout Tag attached to each slice */
  .slice-tag {
    position: absolute;
    top: -18px;
    left: calc(100% + 22px);
    transform: translateY(-50%);
    white-space: nowrap;
    padding: 14px 28px;
    border-radius: 14px;
    background: rgba(15, 19, 29, 0.90);
    border: 3px solid rgba(255, 255, 255, 0.18);
    color: #f8fafc;
    font-size: 52px;
    font-weight: 600;
    letter-spacing: 0.01em;
    box-shadow: 0 12px 32px rgba(0,0,0,0.48);
    pointer-events: auto;
    cursor: pointer;
    display: none;
    align-items: center;
    gap: 14px;
  }
  .slice-tag::before {
    content: "";
    position: absolute;
    right: 100%;
    top: 50%;
    width: 24px;
    height: 3px;
    background: rgba(244, 114, 182, 0.75);
  }
  .slice-tag.left-side {
    left: auto;
    right: calc(100% + 22px);
  }
  .slice-tag.left-side::before {
    right: auto;
    left: 100%;
  }
  .slice-tag .tag-z {
    font-family: ui-monospace, monospace;
    font-size: 40px;
    color: #f9a8d4;
  }
  .slice-tag .tag-badge {
    font-size: 34px;
    padding: 3px 12px;
    border-radius: 8px;
    background: rgba(52, 211, 153, 0.22);
    color: #6ee7b7;
  }

  .show-labels-key .slice3d.is-key-label .slice-tag { display: inline-flex; }
  .show-labels-all .slice3d .slice-tag { display: inline-flex; }
  .slice3d.focused .slice-tag {
    display: inline-flex !important;
    border-color: var(--accent);
    background: rgba(24, 18, 34, 0.96);
    z-index: 999;
  }

  /* 3D HUD controls floating inside viewport */
  .hud-bottom {
    position: absolute;
    left: 14px;
    right: 14px;
    bottom: 14px;
    z-index: 40;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    pointer-events: none;
  }
  .hud-pill {
    pointer-events: auto;
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: rgba(14, 18, 26, 0.84);
    border: 1px solid var(--border-strong);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 8px 13px;
    border-radius: 12px;
    font-size: 12px;
    color: var(--text);
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.35);
  }
  .hud-pill label {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    color: var(--text-muted);
    font-size: 12px;
  }
  .hud-pill input[type="range"] {
    width: 118px;
    accent-color: var(--accent);
    cursor: pointer;
  }
  .hud-pill strong {
    color: #fff;
    font-family: ui-monospace, monospace;
    min-width: 38px;
    text-align: right;
  }

  .hud-top-info {
    position: absolute;
    left: 14px;
    top: 14px;
    z-index: 40;
    pointer-events: none;
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-width: 340px;
  }
  .hint-chip {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: rgba(14, 18, 26, 0.72);
    border: 1px solid var(--border);
    backdrop-filter: blur(8px);
    padding: 6px 11px;
    border-radius: 999px;
    font-size: 11.5px;
    color: #cbd5e1;
    width: fit-content;
  }
  .active-part-card {
    pointer-events: auto;
    background: rgba(18, 22, 33, 0.92);
    border: 1px solid rgba(244, 114, 182, 0.45);
    backdrop-filter: blur(12px);
    padding: 11px 13px;
    border-radius: 12px;
    box-shadow: 0 12px 30px rgba(0,0,0,0.45);
    display: none;
  }
  .active-part-card.show { display: block; }

  /* Right Sidebar (3D Layer Inspector) */
  .sidebar-panel {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    display: flex;
    flex-direction: column;
    max-height: calc(76vh + 94px);
  }
  .sidebar-header {
    padding: 13px 15px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .sidebar-header-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .layer-list {
    overflow-y: auto;
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .layer-row {
    display: grid;
    grid-template-columns: 24px 36px minmax(0, 1fr) auto;
    align-items: center;
    gap: 8px;
    padding: 6px 8px;
    border-radius: 9px;
    background: transparent;
    border: 1px solid transparent;
    cursor: pointer;
    transition: background 0.12s, border-color 0.12s;
  }
  .layer-row:hover, .layer-row.focused {
    background: var(--surface-2);
    border-color: rgba(244, 114, 182, 0.45);
  }
  .layer-row.hidden-layer { opacity: 0.4; }
  .layer-mini {
    width: 34px;
    height: 34px;
    border-radius: 6px;
    object-fit: contain;
    padding: 2px;
    border: 1px solid var(--border);
  }
  .layer-name {
    font-size: 12.5px;
    font-weight: 550;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .layer-meta {
    font-size: 10.5px;
    color: var(--text-muted);
    font-family: ui-monospace, monospace;
  }
  .eye-btn {
    border: none;
    background: transparent;
    color: var(--text);
    cursor: pointer;
    font-size: 14px;
    padding: 0;
  }

  /* ======================== GALLERY VIEW ======================== */
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 18px;
  }
  .filter-group {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }
  .chip {
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text-muted);
    padding: 7px 13px;
    border-radius: 999px;
    font-size: 12.5px;
    cursor: pointer;
    transition: all 0.15s;
  }
  .chip:hover { border-color: var(--border-strong); color: var(--text); }
  .chip.active {
    background: var(--accent-soft);
    border-color: rgba(244, 114, 182, 0.55);
    color: #fbcfe8;
    font-weight: 600;
  }
  .chip.inpaint-toggle.active {
    background: rgba(52, 211, 153, 0.16);
    border-color: rgba(52, 211, 153, 0.55);
    color: #6ee7b7;
  }
  .search-input {
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 8px 13px;
    border-radius: 10px;
    font-size: 13px;
    width: 240px;
    outline: none;
  }
  .search-input:focus { border-color: var(--accent); }

  .gallery-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    gap: 16px;
  }
  .part-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    display: flex;
    flex-direction: column;
    cursor: pointer;
    transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
  }
  .part-card:hover {
    transform: translateY(-3px);
    border-color: rgba(244, 114, 182, 0.45);
    box-shadow: var(--shadow);
  }
  .part-thumb-wrap {
    position: relative;
    height: 205px;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 14px;
    overflow: hidden;
  }
  .part-thumb-wrap img {
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
    filter: drop-shadow(0 2px 6px rgba(0,0,0,0.22));
    transition: transform 0.2s ease;
  }
  .part-card:hover .part-thumb-wrap img { transform: scale(1.05); }
  .z-tag {
    position: absolute;
    top: 8px;
    left: 8px;
    font-size: 11px;
    font-weight: 650;
    padding: 2px 7px;
    border-radius: 6px;
    background: rgba(15, 17, 23, 0.78);
    color: #e2e8f0;
    border: 1px solid rgba(255,255,255,0.12);
    backdrop-filter: blur(6px);
  }
  .inpaint-tag {
    position: absolute;
    top: 8px;
    right: 8px;
    font-size: 10.5px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 6px;
    background: rgba(16, 185, 129, 0.22);
    color: #6ee7b7;
    border: 1px solid rgba(52, 211, 153, 0.4);
    backdrop-filter: blur(6px);
  }
  .part-info {
    padding: 11px 13px 13px;
    border-top: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 4px;
    flex: 1;
  }
  .part-title { font-size: 13.5px; font-weight: 600; color: var(--text); line-height: 1.3; }
  .part-sub {
    font-size: 11.5px;
    color: var(--text-muted);
    font-family: ui-monospace, monospace;
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }
  .part-note { margin-top: 4px; font-size: 11.5px; color: #8f9bb3; line-height: 1.45; }

  /* ======================== 2D COMPARE VIEW ======================== */
  .compare-stage {
    position: relative;
    height: 76vh;
    min-height: 580px;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: grab;
    user-select: none;
  }
  .compare-stage:active { cursor: grabbing; }
  .canvas-2d {
    position: relative;
    flex-shrink: 0;
    width: 3072px;
    height: 5456px;
    transform-origin: center center;
  }
  .canvas-2d img.layer2d {
    position: absolute;
    pointer-events: none;
  }
  .compare-layers {
    position: absolute;
    left: 0; top: 0;
    width: 3072px;
    height: 5456px;
    pointer-events: none;
  }
  .compare-curtain {
    position: absolute;
    inset: 0;
    z-index: 500;
    pointer-events: none;
  }
  .compare-curtain img {
    position: absolute;
    left: 0; top: 0;
    width: 3072px; height: 5456px;
    object-fit: contain;
  }
  .compare-divider {
    position: absolute;
    top: 0; bottom: 0;
    width: 3px;
    background: var(--accent);
    box-shadow: 0 0 14px rgba(244, 114, 182, 0.95);
    z-index: 501;
  }

  /* Raw Layers Grid */
  .raw-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 16px;
  }
  .raw-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    cursor: pointer;
    transition: transform 0.16s, border-color 0.16s;
  }
  .raw-card:hover { transform: translateY(-2px); border-color: var(--accent); }
  .raw-card img { width: 100%; height: 310px; object-fit: contain; background: #10131c; display: block; }
  .raw-info { padding: 12px 14px; border-top: 1px solid var(--border); }

  /* Lightbox Modal */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    z-index: 120;
    background: rgba(7, 9, 14, 0.86);
    backdrop-filter: blur(10px);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 20px;
  }
  .modal-backdrop.open { display: flex; }
  .modal-box {
    width: min(1080px, 95vw);
    height: min(86vh, 820px);
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: 18px;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
    display: grid;
    grid-template-columns: minmax(0, 1fr) 310px;
    overflow: hidden;
  }
  @media (max-width: 820px) {
    .modal-box { grid-template-columns: 1fr; grid-template-rows: 1fr auto; }
  }
  .modal-stage {
    position: relative;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: grab;
  }
  .modal-stage:active { cursor: grabbing; }
  .modal-stage img {
    max-width: 82%;
    max-height: 82%;
    object-fit: contain;
    transform-origin: center center;
    filter: drop-shadow(0 4px 16px rgba(0,0,0,0.35));
    pointer-events: none;
  }
  .modal-side {
    padding: 20px;
    border-left: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 16px;
    overflow-y: auto;
  }
  .kv-table {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 8px 12px;
    font-size: 12.5px;
    margin-top: 12px;
  }
  .kv-table .k { color: var(--text-muted); }
  .kv-table .v { font-family: ui-monospace, monospace; text-align: right; color: var(--text); }
</style>
</head>
<body>

<header>
  <div class="brand">
    <img class="brand-thumb" src="./reference/original.png" alt="Master" />
    <div>
      <h1 id="pageTitleH1">__PAGE_TITLE__ · 3D 立体拆层检视台</h1>
      <div class="meta">
        <span class="pill-badge accent" id="partCountBadge">85 个独立散件</span>
        <span class="pill-badge emerald" id="inpaintCountBadge">遮挡补全层</span>
        <span class="pill-badge" id="canvasSizeBadge">3072×5456 (原生原图)</span>
        <span class="pill-badge">原图直切 · 泊松补全</span>
      </div>
    </div>
  </div>

  <div class="nav-tabs">
    <button class="nav-tab active" data-view="diorama3d">✨ 3D 立体分层</button>
    <button class="nav-tab" data-view="gallery" id="galleryTabBtn">散图画廊 (85)</button>
    <button class="nav-tab" data-view="compare2d">原图对比 &amp; 掀层</button>
    <button class="nav-tab" data-view="raw" id="rawTabBtn">AI 原层对照</button>
  </div>

  <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
    <a class="btn primary" id="psdDownloadBtn" href="./model-HD.psd" download="model-HD.psd" style="text-decoration:none; display:inline-flex; align-items:center; gap:6px; padding:7px 12px;">
      📦 下载多层 PSD
    </a>
    <div class="bg-switcher" title="切换预览背景底色">
    <span>底色</span>
    <button class="bg-dot bg-studio active" data-bg="bg-studio" title="3D 暗黑展台"></button>
    <button class="bg-dot bg-checker" data-bg="bg-checker" title="深色棋盘格"></button>
    <button class="bg-dot bg-checker-light" data-bg="bg-checker-light" title="浅色棋盘格"></button>
    <button class="bg-dot bg-white" data-bg="bg-white" title="纯白"></button>
    <button class="bg-dot bg-green" data-bg="bg-green" title="纯绿幕边缘检查"></button>
  </div>
  </div>
</header>

<main>
  <!-- ==================== VIEW 1: 3D EXPLODED LAYER DIORAMA ==================== -->
  <section id="view-diorama3d" class="view-section active">
    <div class="diorama-layout">
      <div class="stage3d-card">
        <div class="stage3d-topbar">
          <div class="btn-row">
            <button class="btn primary" id="toggleExplodeAnimBtn">🎬 拼合 ↔ 3D 拆开</button>
            <button class="btn active" data-cam="iso">3D 斜侧 45°</button>
            <button class="btn" data-cam="side">深侧纵览 68°</button>
            <button class="btn" data-cam="arms">衣袖 &amp; 逐指特写</button>
            <button class="btn" data-cam="dress">裙带飘带特写</button>
            <button class="btn" data-cam="face">面部 7 层果冻眼</button>
            <button class="btn" data-cam="front">正面合图</button>
          </div>
          <div class="btn-row">
            <button class="btn active" id="modeTierBtn" title="按结构层次分大组展开，更清爽直观">结构阶梯</button>
            <button class="btn" id="modeUniformBtn" title="全部散件严格按 zIndex 等距排开">全层等距展开</button>
            <button class="btn active" id="toggleFramesBtn">切片框</button>
            <button class="btn" id="toggleLabelsBtn">标签: 已关闭</button>
            <button class="btn" id="toggleAutoOrbitBtn">自动缓转</button>
          </div>
        </div>

        <div class="viewport3d bg-studio show-frames" id="viewport3d">
          <div class="hud-top-info">
            <div class="hint-chip">🖱️ 左键拖动 3D 旋转 · 滚轮缩放 · 右键/Shift 拖动平移 · 点击任意切片聚焦</div>
            <div class="active-part-card" id="activePartCard">
              <div style="display:flex; justify-content:space-between; align-items:start; gap:10px;">
                <div>
                  <div id="apcTitle" style="font-size:14px; font-weight:650;"></div>
                  <div id="apcSub" style="font-size:11px; color:var(--text-muted); font-family:ui-monospace, monospace; margin-top:2px;"></div>
                </div>
                <button class="mini-btn" id="apcClearBtn">取消聚焦</button>
              </div>
              <div id="apcNote" style="font-size:12px; color:#cbd5e1; margin-top:7px; line-height:1.45;"></div>
              <div style="margin-top:9px; display:flex; gap:6px;">
                <button class="mini-btn" id="apcInspectBtn">🔍 放大看这张散图</button>
                <button class="mini-btn" id="apcHideBtn">隐藏此层</button>
              </div>
            </div>
          </div>

          <div class="scene3d-root" id="scene3dRoot">
            <div class="floor-grid-3d" id="floorGrid3d"></div>
          </div>

          <div class="hud-bottom">
            <div class="hud-pill">
              <label>
                <span>Z 轴拆层间距</span>
                <input type="range" id="zSpreadSlider" min="0" max="100" value="58" />
                <strong id="zSpreadVal">58%</strong>
              </label>
              <label style="margin-left:6px;">
                <span>水平旋转</span>
                <input type="range" id="rotYSlider" min="-85" max="85" value="-38" />
                <strong id="rotYVal">-38°</strong>
              </label>
              <label style="margin-left:6px;">
                <span>俯仰</span>
                <input type="range" id="rotXSlider" min="-35" max="35" value="8" />
                <strong id="rotXVal">8°</strong>
              </label>
            </div>

            <div class="hud-pill">
              <span style="color:var(--text-muted);">表情切片</span>
              <button class="mini-btn active" data-expr="default">微笑默认</button>
              <button class="mini-btn" data-expr="happy">开心张嘴</button>
              <button class="mini-btn" data-expr="starry">星芒嘟嘴</button>
              <span style="color:var(--text-muted); margin-left:6px;" id="zoom3dLabel">31%</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Right 3D Layer Sidebar -->
      <aside class="sidebar-panel">
        <div class="sidebar-header">
          <div class="sidebar-header-top">
            <div>
              <strong style="font-size:13.5px;" id="sidebarZTitle">3D 层级大纲 (从前到后)</strong>
              <div style="font-size:11px; color:var(--text-muted); margin-top:2px;">点击高亮并显示标签 · 双击放大看单图</div>
            </div>
            <button class="mini-btn" id="resetLayersBtn">恢复默认</button>
          </div>
          <div class="btn-row">
            <button class="mini-btn" data-strip="no_sleeves">脱衣袖看裸臂</button>
            <button class="mini-btn" data-strip="no_flap">掀前裙片看双腿</button>
            <button class="mini-btn" data-strip="no_shoes">脱鞋看赤足</button>
            <button class="mini-btn" data-strip="clean_face">掀刘海看脸底</button>
            <button class="mini-btn" data-strip="inpaint_only">仅看补全层</button>
          </div>
        </div>
        <div class="layer-list" id="layerList3d"></div>
      </aside>
    </div>
  </section>

  <!-- ==================== VIEW 2: GALLERY ==================== -->
  <section id="view-gallery" class="view-section">
    <div class="toolbar">
      <div class="filter-group" id="groupFilters">
        <button class="chip active" data-group="all">全部</button>
        <button class="chip" data-group="hand">手掌与手指</button>
        <button class="chip" data-group="body">身体骨骼与裸臂</button>
        <button class="chip" data-group="cloth">服饰、空袖与鞋履</button>
        <button class="chip" data-group="accessory">飘带与珠宝配饰</button>
        <button class="chip" data-group="hair">头发分束与狐耳</button>
        <button class="chip" data-group="face">面部微拆件</button>
        <button class="chip inpaint-toggle" id="inpaintOnlyBtn">✨ 仅看遮挡补全层</button>
      </div>
      <input id="searchInput" class="search-input" type="search" placeholder="搜索部件名 / Part ID..." />
    </div>
    <div class="gallery-grid" id="galleryGrid"></div>
  </section>

  <!-- ==================== VIEW 3: 2D COMPARE ==================== -->
  <section id="view-compare2d" class="view-section">
    <div class="stage3d-card">
      <div class="stage3d-topbar">
        <div class="btn-row" id="compare2dPresets">
          <button class="btn active" data-p2d="default">完整叠合 vs 原图</button>
          <button class="btn" data-p2d="no_sleeves">脱衣袖看裸臂</button>
          <button class="btn" data-p2d="no_flap">掀开前裙片看双腿</button>
          <button class="btn" data-p2d="no_shoes">脱高跟鞋看赤足</button>
          <button class="btn" data-p2d="clean_face">掀开刘海看脸底</button>
          <button class="btn" data-p2d="happy">开心闭眼 + 张口A</button>
          <button class="btn" data-p2d="starry">星芒眼 + 嘟嘴</button>
        </div>
        <div class="btn-row">
          <span class="pill-badge">左侧: 1.png 原生原图 · 右侧: 散件叠合</span>
          <label style="font-size:12px; color:var(--text-muted); display:inline-flex; align-items:center; gap:8px;">
            <span>卷帘</span>
            <input type="range" id="curtainSlider" min="0" max="100" value="50" style="width:150px; accent-color:var(--accent);" />
            <strong id="curtainVal" style="font-family:ui-monospace,monospace; color:#fff; width:36px;">50%</strong>
          </label>
          <button class="btn" id="reset2dBtn">重置缩放</button>
        </div>
      </div>
      <div class="compare-stage bg-checker" id="compareStage2d">
        <div class="canvas-2d" id="canvas2d">
          <div class="compare-layers" id="compareLayers2d"></div>
          <div class="compare-curtain" id="compareCurtain">
            <img src="./reference/original.png" alt="Original" id="curtainOrigImg" />
            <div class="compare-divider" id="curtainDivider"></div>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== VIEW 4: RAW NB3 LAYERS ==================== -->
  <section id="view-raw" class="view-section">
    <div style="margin-bottom:16px; color:var(--text-muted); font-size:13px; line-height:1.6;">
      以下为原生基准原图与 <code style="color:#f9a8d4;">gemini-nano-banana-3</code> 生成的原始隔离及遮挡补全模具层。采用<strong>双底色策略</strong>（肤色与发丝用纯白底，半透明薄纱、飘带、绒毛、饰品与五官用纯蓝幕 <code style="color:#93c5fd;">#0044FF</code>），对所有直接可见像素 <strong>100% 从原生原图直切</strong>，被遮挡隐藏区通过残差调和泊松无缝补全并导出为商业分组 PSD。
    </div>
    <div class="raw-grid" id="rawGrid"></div>
  </section>
</main>

<!-- LIGHTBOX MODAL -->
<div class="modal-backdrop" id="lightboxModal">
  <div class="modal-box">
    <div class="modal-stage bg-checker" id="modalStage">
      <img id="modalImg" src="" alt="" />
      <div class="hud-pill" style="position:absolute; left:14px; bottom:14px;">
        <span id="modalZoomLabel">100%</span>
        <button class="mini-btn" id="modalZoomOut">-</button>
        <button class="mini-btn" id="modalZoomReset">1:1</button>
        <button class="mini-btn" id="modalZoomIn">+</button>
      </div>
    </div>
    <div class="modal-side">
      <div>
        <div style="display:flex; justify-content:space-between; align-items:start; gap:8px;">
          <div>
            <div id="modalTitle" style="font-size:17px; font-weight:650;"></div>
            <div id="modalSub" style="font-size:12px; color:var(--text-muted); font-family:ui-monospace, monospace; margin-top:3px;"></div>
          </div>
          <button class="mini-btn" id="modalCloseBtn" style="font-size:14px; padding:4px 9px;">✕</button>
        </div>
        <div id="modalBadges" style="display:flex; gap:6px; flex-wrap:wrap; margin-top:12px;"></div>
        <p id="modalNote" style="font-size:13px; color:#cbd5e1; line-height:1.55; margin:14px 0 0;"></p>
        <div class="kv-table" id="modalKV"></div>
      </div>
      <div style="display:flex; flex-direction:column; gap:8px;">
        <div style="display:flex; gap:8px;">
          <button class="btn" id="modalPrevBtn" style="flex:1; justify-content:center;">← 上一个</button>
          <button class="btn" id="modalNextBtn" style="flex:1; justify-content:center;">下一个 →</button>
        </div>
        <a id="modalDownloadLink" class="btn active" style="justify-content:center; text-decoration:none;" download>下载此透明 PNG 散图</a>
      </div>
    </div>
  </div>
</div>

<script>
const RIG = __RIG_JSON_PLACEHOLDER__;

const GROUP_LABELS = {
  hand: '手掌与手指',
  body: '身体骨骼与裸臂',
  cloth: '服饰、空袖与鞋履',
  accessory: '飘带与珠宝配饰',
  hair: '头发分束与狐耳',
  face: '面部微拆件',
};

const KEY_LABEL_IDS = new Set(
  Array.isArray(RIG.keyLabelIds) && RIG.keyLabelIds.length
    ? RIG.keyLabelIds
    : RIG.parts.filter(p => p.inpainted || (p.bounds.w * p.bounds.h > (RIG.canvasWidth * RIG.canvasHeight * 0.008))).map(p => p.id)
);

const TIER_MAP = (RIG.tierMap && typeof RIG.tierMap === 'object') ? RIG.tierMap : (() => {
  const map = {};
  const maxZ = Math.max(1, RIG.parts.length - 1);
  RIG.parts.forEach(p => { map[p.id] = (p.zIndex / maxZ) * 35.0; });
  return map;
})();

let currentBgClass = 'bg-studio';
let activeGroup = 'all';
let inpaintOnly = false;
let searchQuery = '';
let filteredParts = [...RIG.parts];
let modalIndex = 0;
let modalZoom = 1, modalPanX = 0, modalPanY = 0;

// Shared layer visibility state
const layerVis = {};
RIG.parts.forEach(p => { layerVis[p.id] = !!p.visible; });

const RES_SCALE = (RIG.canvasWidth || 3072) / 1152;

// 3D Camera & Explode State
let camRotY = -38;
let camRotX = 8;
let camScale = 0.31 / RES_SCALE;
let camPanX = 0;
let camPanY = 0;
let zSpreadPct = 58; // 0..100
let depthMode = 'tier'; // 'tier' | 'uniform'
let labelMode = 'off'; // DEFAULT OFF! User explicitly opts in ('off' | 'key' | 'all')
let showFrames = true;
let focusedPartId = null;
let autoOrbit = false;

// Init header counts & PSD button
const inpaintedCount = RIG.parts.filter(p => p.inpainted).length;
document.getElementById('partCountBadge').textContent = `${RIG.parts.length} 个独立散件`;
document.getElementById('inpaintCountBadge').textContent = `✨ ${inpaintedCount} 个遮挡补全层`;
document.getElementById('canvasSizeBadge').textContent = `${RIG.canvasWidth}×${RIG.canvasHeight} (原生原图)`;
const psdBtn = document.getElementById('psdDownloadBtn');
if (psdBtn && RIG.psdFile) {
  psdBtn.href = RIG.psdFile;
  psdBtn.download = RIG.psdFile.replace('./', ''); psdBtn.textContent = `📦 下载 ${RIG.parts.length}层 HD PSD${RIG.psdSizeMB ? ` (${RIG.psdSizeMB} MB)` : ''}`;
}
document.getElementById('galleryTabBtn').textContent = `散图画廊 (${RIG.parts.length})`;
document.getElementById('rawTabBtn').textContent = `AI 原层对照 (${(RIG.rawLayers || []).length})`;
document.getElementById('sidebarZTitle').textContent = `3D 层级大纲 (Z${RIG.parts.length - 1} → Z00)`;
document.querySelectorAll('#groupFilters .chip[data-group]').forEach(btn => {
  const g = btn.dataset.group;
  if (g === 'all') btn.textContent = `全部 (${RIG.parts.length})`;
  else btn.textContent = `${GROUP_LABELS[g] || g} (${RIG.parts.filter(p => p.group === g).length})`;
});

// Background switcher
function applyBgClass() {
  const allBgs = ['bg-studio', 'bg-checker', 'bg-checker-light', 'bg-dark', 'bg-white', 'bg-green'];
  const vp3d = document.getElementById('viewport3d');
  vp3d.classList.remove(...allBgs);
  vp3d.classList.add(currentBgClass);
  const subBg = currentBgClass === 'bg-studio' ? 'bg-checker' : currentBgClass;
  [
    ...document.querySelectorAll('.part-thumb-wrap'),
    ...document.querySelectorAll('.layer-mini'),
    document.getElementById('compareStage2d'),
    document.getElementById('modalStage'),
  ].forEach(el => {
    if (!el) return;
    el.classList.remove(...allBgs);
    el.classList.add(subBg);
  });
}
document.querySelectorAll('.bg-dot').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.bg-dot').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentBgClass = btn.dataset.bg;
    applyBgClass();
  });
});

// Top Navigation Tabs
document.querySelectorAll('.nav-tab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.view-section').forEach(s => s.classList.remove('active'));
    tab.classList.add('active');
    document.getElementById(`view-${tab.dataset.view}`).classList.add('active');
    if (tab.dataset.view === 'compare2d') fit2d();
    if (tab.dataset.view === 'diorama3d') update3dCamera();
  });
});

// ==================== 3D DIORAMA BUILD & CONTROL ====================
const viewport3d = document.getElementById('viewport3d');
const scene3dRoot = document.getElementById('scene3dRoot');
const sliceEls = {};

function init3dScene() {
  scene3dRoot.style.width = `${RIG.canvasWidth}px`;
  scene3dRoot.style.height = `${RIG.canvasHeight}px`;
  const fgEl = document.getElementById('floorGrid3d');
  if (fgEl) {
    const gw = Math.round(RIG.canvasWidth * 2.08);
    const gh = Math.round(RIG.canvasHeight * 1.36);
    fgEl.style.width = `${gw}px`;
    fgEl.style.height = `${gh}px`;
    fgEl.style.marginLeft = `${-Math.round(gw / 2)}px`;
    fgEl.style.marginTop = `${-Math.round(gh / 2)}px`;
    fgEl.style.transform = `translateY(${Math.round(RIG.canvasHeight * 0.508)}px) rotateX(90deg)`;
  }
  RIG.parts.forEach(p => {
    const slice = document.createElement('div');
    slice.className = 'slice3d';
    slice.style.width = `${RIG.canvasWidth}px`;
    slice.style.height = `${RIG.canvasHeight}px`;
    if (p.inpainted) slice.classList.add('is-inpainted');
    if (KEY_LABEL_IDS.has(p.id)) slice.classList.add('is-key-label');
    slice.dataset.id = p.id;

    const box = document.createElement('div');
    box.className = 'slice-box';
    box.style.left = `${p.bounds.x}px`;
    box.style.top = `${p.bounds.y}px`;
    box.style.width = `${p.bounds.w}px`;
    box.style.height = `${p.bounds.h}px`;

    const img = document.createElement('img');
    img.src = p.src;
    img.alt = p.nameZh;
    box.appendChild(img);

    const tag = document.createElement('div');
    const isLeftSide = (p.bounds.x + p.bounds.w * 0.5) < (RIG.canvasWidth * 0.46);
    tag.className = 'slice-tag' + (isLeftSide ? ' left-side' : '');
    tag.innerHTML = `<span class="tag-z">Z${String(p.zIndex).padStart(2,'0')}</span><span>${p.nameZh}</span>${p.inpainted ? '<span class="tag-badge">补全</span>' : ''}`;
    box.appendChild(tag);

    box.addEventListener('click', (e) => {
      e.stopPropagation();
      setFocusedPart(focusedPartId === p.id ? null : p.id);
    });
    box.addEventListener('dblclick', (e) => {
      e.stopPropagation();
      openLightboxById(p.id);
    });

    slice.appendChild(box);
    scene3dRoot.appendChild(slice);
    sliceEls[p.id] = slice;
  });

  renderLayerList3d();
  update3dSlices(false);
  update3dCamera();
}

function getSliceZ(p) {
  const spread = zSpreadPct / 100;
  if (spread <= 0.001) return p.zIndex * 0.12 * RES_SCALE;
  if (depthMode === 'uniform') {
    const maxZ = RIG.parts.length - 1;
    const norm = (p.zIndex / maxZ) - 0.5;
    return norm * 2800 * RES_SCALE * spread;
  } else {
    const tier = TIER_MAP[p.id] ?? (p.zIndex * 0.42);
    const norm = (tier / 35.0) - 0.5;
    return norm * 2500 * RES_SCALE * spread;
  }
}

function update3dSlices(instant = false) {
  RIG.parts.forEach(p => {
    const el = sliceEls[p.id];
    const vis = !!layerVis[p.id];
    el.style.display = vis ? 'block' : 'none';
    el.classList.toggle('instant', instant);
    let z = getSliceZ(p);
    const isFocused = focusedPartId === p.id;
    if (isFocused) {
      z += 38 * RES_SCALE; // gently pop forward when focused
    }
    el.style.transform = `translate3d(0px, 0px, ${z.toFixed(1)}px)`;
    el.classList.toggle('focused', isFocused);
    el.classList.toggle('dimmed', Boolean(focusedPartId && !isFocused));
  });
}

function update3dCamera() {
  scene3dRoot.style.transform =
    `translate3d(${camPanX.toFixed(1)}px, ${camPanY.toFixed(1)}px, 0px) ` +
    `scale(${camScale.toFixed(4)}) ` +
    `rotateX(${camRotX.toFixed(2)}deg) ` +
    `rotateY(${camRotY.toFixed(2)}deg)`;

  document.getElementById('rotYSlider').value = Math.round(camRotY);
  document.getElementById('rotYVal').textContent = `${Math.round(camRotY)}°`;
  document.getElementById('rotXSlider').value = Math.round(camRotX);
  document.getElementById('rotXVal').textContent = `${Math.round(camRotX)}°`;
  document.getElementById('zSpreadSlider').value = Math.round(zSpreadPct);
  document.getElementById('zSpreadVal').textContent = `${Math.round(zSpreadPct)}%`;
  document.getElementById('zoom3dLabel').textContent = `${Math.round(camScale * RES_SCALE * 100)}%`;
}

function setFocusedPart(pid) {
  focusedPartId = pid;
  update3dSlices(false);
  renderLayerList3d();
  const card = document.getElementById('activePartCard');
  if (!pid) {
    card.classList.remove('show');
    return;
  }
  const p = RIG.parts.find(x => x.id === pid);
  if (!p) return;
  document.getElementById('apcTitle').textContent = `Z${String(p.zIndex).padStart(2,'0')} · ${p.nameZh}`;
  document.getElementById('apcSub').textContent = `${p.id} · ${p.bounds.w}×${p.bounds.h}px${p.inpainted ? ' · ✨ AI 遮挡补全' : ''}`;
  document.getElementById('apcNote').textContent = p.note || '';
  card.classList.add('show');
}

document.getElementById('apcClearBtn').addEventListener('click', () => setFocusedPart(null));
document.getElementById('apcInspectBtn').addEventListener('click', () => {
  if (focusedPartId) openLightboxById(focusedPartId);
});
document.getElementById('apcHideBtn').addEventListener('click', () => {
  if (!focusedPartId) return;
  layerVis[focusedPartId] = false;
  setFocusedPart(null);
  sync2dLayers();
});

// Smooth Camera Tween Helper
let animReq = null;
function animateCameraTo(target, duration = 560) {
  autoOrbit = false;
  document.getElementById('toggleAutoOrbitBtn').classList.remove('active');
  if (animReq) cancelAnimationFrame(animReq);
  const start = {
    rotY: camRotY, rotX: camRotX, scale: camScale,
    panX: camPanX, panY: camPanY, spread: zSpreadPct
  };
  const t0 = performance.now();
  function step(now) {
    const raw = Math.min(1, (now - t0) / duration);
    const t = 1 - Math.pow(1 - raw, 3); // easeOutCubic
    if (target.rotY !== undefined) camRotY = start.rotY + (target.rotY - start.rotY) * t;
    if (target.rotX !== undefined) camRotX = start.rotX + (target.rotX - start.rotX) * t;
    if (target.scale !== undefined) camScale = start.scale + (target.scale - start.scale) * t;
    if (target.panX !== undefined) camPanX = start.panX + (target.panX - start.panX) * t;
    if (target.panY !== undefined) camPanY = start.panY + (target.panY - start.panY) * t;
    if (target.spread !== undefined) zSpreadPct = start.spread + (target.spread - start.spread) * t;
    update3dCamera();
    update3dSlices(true);
    if (raw < 1) animReq = requestAnimationFrame(step);
    else update3dSlices(false);
  }
  animReq = requestAnimationFrame(step);
}

// Camera Presets
const CAM_PRESETS = {
  iso:   { rotY: -38, rotX: 8,  scale: 0.31 / RES_SCALE, panX: 0,   panY: 0,    spread: 58 },
  side:  { rotY: -66, rotX: 6,  scale: 0.27 / RES_SCALE, panX: 0,   panY: 0,    spread: 86 },
  arms:  { rotY: -38, rotX: 6,  scale: 0.56 / RES_SCALE, panX: 40,  panY: 220,  spread: 62 },
  dress: { rotY: -44, rotX: 12, scale: 0.44 / RES_SCALE, panX: 0,   panY: -120, spread: 72 },
  face:  { rotY: -34, rotX: 4,  scale: 0.88 / RES_SCALE, panX: 0,   panY: 560,  spread: 42 },
  front: { rotY: 0,   rotX: 0,  scale: 0.32 / RES_SCALE, panX: 0,   panY: 0,    spread: 0  },
};

document.querySelectorAll('[data-cam]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('[data-cam]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const c = CAM_PRESETS[btn.dataset.cam];
    if (c) animateCameraTo(c, 620);
  });
});

// One-click Assemble <-> Explode Animation!
document.getElementById('toggleExplodeAnimBtn').addEventListener('click', () => {
  if (zSpreadPct > 12) {
    animateCameraTo({ rotY: 0, rotX: 0, spread: 0 }, 700);
  } else {
    animateCameraTo({ rotY: -40, rotX: 8, spread: 64 }, 750);
  }
});

// Depth Mode: Tiered vs Uniform 50
document.getElementById('modeTierBtn').addEventListener('click', () => {
  depthMode = 'tier';
  document.getElementById('modeTierBtn').classList.add('active');
  document.getElementById('modeUniformBtn').classList.remove('active');
  update3dSlices(false);
});
document.getElementById('modeUniformBtn').addEventListener('click', () => {
  depthMode = 'uniform';
  document.getElementById('modeUniformBtn').classList.add('active');
  document.getElementById('modeTierBtn').classList.remove('active');
  update3dSlices(false);
});

// Frames & Labels Toggles
document.getElementById('toggleFramesBtn').addEventListener('click', (e) => {
  showFrames = !showFrames;
  e.currentTarget.classList.toggle('active', showFrames);
  viewport3d.classList.toggle('show-frames', showFrames);
});
document.getElementById('toggleLabelsBtn').addEventListener('click', (e) => {
  const order = ['off', 'key', 'all'];
  labelMode = order[(order.indexOf(labelMode) + 1) % order.length];
  viewport3d.classList.remove('show-labels-key', 'show-labels-all');
  if (labelMode === 'key') {
    viewport3d.classList.add('show-labels-key');
    e.currentTarget.textContent = '标签: 关键部位';
    e.currentTarget.classList.add('active');
  } else if (labelMode === 'all') {
    viewport3d.classList.add('show-labels-all');
    e.currentTarget.textContent = `标签: 全部 ${RIG.parts.length} 层`;
    e.currentTarget.classList.add('active');
  } else {
    e.currentTarget.textContent = '标签: 已关闭';
    e.currentTarget.classList.remove('active');
  }
});

// Auto Orbit
document.getElementById('toggleAutoOrbitBtn').addEventListener('click', (e) => {
  autoOrbit = !autoOrbit;
  e.currentTarget.classList.toggle('active', autoOrbit);
});
let orbitPhase = -0.65;
function orbitLoop() {
  if (autoOrbit && document.getElementById('view-diorama3d').classList.contains('active')) {
    orbitPhase += 0.012;
    camRotY = Math.sin(orbitPhase) * 58;
    update3dCamera();
  }
  requestAnimationFrame(orbitLoop);
}
requestAnimationFrame(orbitLoop);

// Sliders
document.getElementById('zSpreadSlider').addEventListener('input', (e) => {
  zSpreadPct = Number(e.target.value);
  update3dCamera();
  update3dSlices(true);
});
document.getElementById('rotYSlider').addEventListener('input', (e) => {
  autoOrbit = false;
  document.getElementById('toggleAutoOrbitBtn').classList.remove('active');
  camRotY = Number(e.target.value);
  update3dCamera();
});
document.getElementById('rotXSlider').addEventListener('input', (e) => {
  camRotX = Number(e.target.value);
  update3dCamera();
});

// Mouse Drag 3D Rotate / Pan & Wheel Zoom
let dragMode3d = null, lastMX = 0, lastMY = 0, movedDist = 0;
viewport3d.addEventListener('contextmenu', e => e.preventDefault());
viewport3d.addEventListener('mousedown', (e) => {
  if (e.target.closest('.hud-pill') || e.target.closest('.active-part-card')) return;
  autoOrbit = false;
  document.getElementById('toggleAutoOrbitBtn').classList.remove('active');
  dragMode3d = (e.button === 2 || e.shiftKey) ? 'pan' : 'rotate';
  lastMX = e.clientX;
  lastMY = e.clientY;
  movedDist = 0;
});
window.addEventListener('mousemove', (e) => {
  if (!dragMode3d) return;
  const dx = e.clientX - lastMX;
  const dy = e.clientY - lastMY;
  movedDist += Math.hypot(dx, dy);
  lastMX = e.clientX;
  lastMY = e.clientY;
  if (dragMode3d === 'rotate') {
    camRotY = Math.max(-85, Math.min(85, camRotY + dx * 0.38));
    camRotX = Math.max(-38, Math.min(38, camRotX - dy * 0.28));
  } else {
    camPanX += dx;
    camPanY += dy;
  }
  update3dCamera();
});
window.addEventListener('mouseup', () => { dragMode3d = null; });
viewport3d.addEventListener('click', (e) => {
  if (movedDist < 5 && e.target === viewport3d) {
    setFocusedPart(null);
  }
});
viewport3d.addEventListener('wheel', (e) => {
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.1 : 0.91;
  camScale = Math.max(0.16 / RES_SCALE, Math.min(2.0, camScale * factor));
  update3dCamera();
}, { passive: false });

// Expression toggles in 3D view
function setExpression(expr) {
  document.querySelectorAll('[data-expr]').forEach(b => b.classList.toggle('active', b.dataset.expr === expr));
  const openEyeParts = [
    'eye_R_sclera','eye_L_sclera','eye_R_iris','eye_L_iris',
    'eye_R_highlight_sub','eye_L_highlight_sub','eye_R_highlight_main','eye_L_highlight_main',
    'eye_R_lashes_lower','eye_L_lashes_lower','eye_R_lashes_upper','eye_L_lashes_upper',
    'eye_R_crease','eye_L_crease'
  ];
  const closedEyeParts = ['eye_R_closed','eye_L_closed'];
  const starryParts = ['eye_R_starry','eye_L_starry'];
  const openMouthParts = ['mouth_cavity','mouth_tongue','mouth_teeth','mouth_lip_open'];

  if (expr === 'default') {
    openEyeParts.forEach(id => layerVis[id] = true);
    closedEyeParts.forEach(id => layerVis[id] = false);
    starryParts.forEach(id => layerVis[id] = false);
    openMouthParts.forEach(id => layerVis[id] = false);
    layerVis.mouth_pout = false;
    layerVis.mouth_closed = true;
  } else if (expr === 'happy') {
    openEyeParts.forEach(id => layerVis[id] = false);
    closedEyeParts.forEach(id => layerVis[id] = true);
    starryParts.forEach(id => layerVis[id] = false);
    openMouthParts.forEach(id => layerVis[id] = true);
    layerVis.mouth_pout = false;
    layerVis.mouth_closed = false;
  } else if (expr === 'starry') {
    openEyeParts.forEach(id => layerVis[id] = true);
    closedEyeParts.forEach(id => layerVis[id] = false);
    starryParts.forEach(id => layerVis[id] = true);
    openMouthParts.forEach(id => layerVis[id] = false);
    layerVis.mouth_pout = true;
    layerVis.mouth_closed = false;
  }
  update3dSlices(false);
  renderLayerList3d();
  sync2dLayers();
}
document.querySelectorAll('[data-expr]').forEach(btn => {
  btn.addEventListener('click', () => setExpression(btn.dataset.expr));
});

// Quick Strip Presets in 3D Sidebar
function applyStripPreset(mode) {
  RIG.parts.forEach(p => { layerVis[p.id] = !!p.visible; });
  focusedPartId = null;
  document.getElementById('activePartCard').classList.remove('show');
  const hideMatch = (re) => RIG.parts.forEach(p => { if (re.test(p.id)) layerVis[p.id] = false; });
  if (mode === 'no_sleeves') {
    hideMatch(/(sleeve|armband|shawl|cuff)/i);
  } else if (mode === 'no_flap') {
    hideMatch(/(front_flap|waist_|skirt_front|apron|shawl)/i);
  } else if (mode === 'no_shoes') {
    hideMatch(/(shoe|boot|heel|anklet|sock)/i);
  } else if (mode === 'clean_face') {
    RIG.parts.forEach(p => {
      if (p.group === 'face' && !/(face_base|human_ear)/i.test(p.id)) layerVis[p.id] = false;
    });
    hideMatch(/(hair_bangs|hair_side|head_chain|forehead_|hairpin|ahoge)/i);
  } else if (mode === 'inpaint_only') {
    RIG.parts.forEach(p => { layerVis[p.id] = !!p.inpainted; });
  }
  update3dSlices(false);
  renderLayerList3d();
  sync2dLayers();
}

document.querySelectorAll('[data-strip]').forEach(btn => {
  btn.addEventListener('click', () => applyStripPreset(btn.dataset.strip));
});
document.getElementById('resetLayersBtn').addEventListener('click', () => applyStripPreset('default'));

function renderLayerList3d() {
  const list = document.getElementById('layerList3d');
  list.innerHTML = '';
  const reversed = [...RIG.parts].sort((a, b) => b.zIndex - a.zIndex);
  const miniBg = currentBgClass === 'bg-studio' ? 'bg-checker' : currentBgClass;
  reversed.forEach(p => {
    const vis = !!layerVis[p.id];
    const row = document.createElement('div');
    row.className = `layer-row ${vis ? '' : 'hidden-layer'} ${focusedPartId === p.id ? 'focused' : ''}`;
    row.innerHTML = `
      <button class="eye-btn" title="显示/隐藏">${vis ? '👁️' : '🚫'}</button>
      <img class="layer-mini ${miniBg}" src="${p.src}" alt="" />
      <div style="min-width:0;">
        <div class="layer-name">${p.inpainted ? '✨ ' : ''}${p.nameZh}</div>
        <div class="layer-meta">Z${String(p.zIndex).padStart(2,'0')} · ${p.id}</div>
      </div>
      <button class="mini-btn solo-btn" title="仅显示此层">Solo</button>
    `;
    row.querySelector('.eye-btn').addEventListener('click', (e) => {
      e.stopPropagation();
      layerVis[p.id] = !layerVis[p.id];
      update3dSlices(false);
      renderLayerList3d();
      sync2dLayers();
    });
    row.querySelector('.solo-btn').addEventListener('click', (e) => {
      e.stopPropagation();
      const others = RIG.parts.some(o => o.id !== p.id && layerVis[o.id]);
      if (others) {
        RIG.parts.forEach(o => layerVis[o.id] = (o.id === p.id));
        setFocusedPart(p.id);
      } else {
        applyStripPreset('default');
      }
      sync2dLayers();
    });
    row.addEventListener('click', () => {
      if (!layerVis[p.id]) layerVis[p.id] = true;
      setFocusedPart(focusedPartId === p.id ? null : p.id);
    });
    row.addEventListener('dblclick', () => openLightboxById(p.id));
    list.appendChild(row);
  });
}

// ==================== GALLERY VIEW ====================
function renderGallery() {
  const q = searchQuery.trim().toLowerCase();
  filteredParts = RIG.parts.filter(p => {
    if (activeGroup !== 'all' && p.group !== activeGroup) return false;
    if (inpaintOnly && !p.inpainted) return false;
    if (q && !(p.id.toLowerCase().includes(q) || p.nameZh.toLowerCase().includes(q) || p.name.toLowerCase().includes(q) || (p.note || '').toLowerCase().includes(q))) return false;
    return true;
  });
  const grid = document.getElementById('galleryGrid');
  grid.innerHTML = '';
  const thumbBg = currentBgClass === 'bg-studio' ? 'bg-checker' : currentBgClass;
  filteredParts.forEach((p, idx) => {
    const card = document.createElement('div');
    card.className = 'part-card';
    card.innerHTML = `
      <div class="part-thumb-wrap ${thumbBg}">
        <span class="z-tag">Z${String(p.zIndex).padStart(2, '0')}</span>
        ${p.inpainted ? '<span class="inpaint-tag">✨ 遮挡补全</span>' : ''}
        <img loading="lazy" src="${p.src}" alt="${p.nameZh}" />
      </div>
      <div class="part-info">
        <div class="part-title">${p.nameZh}</div>
        <div class="part-sub"><span>${p.id}</span><span>${p.bounds.w}×${p.bounds.h}</span></div>
        <div class="part-note">${p.note || ''}</div>
      </div>
    `;
    card.addEventListener('click', () => openLightbox(idx));
    grid.appendChild(card);
  });
}
document.querySelectorAll('#groupFilters .chip[data-group]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#groupFilters .chip[data-group]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeGroup = btn.dataset.group;
    renderGallery();
  });
});
document.getElementById('inpaintOnlyBtn').addEventListener('click', (e) => {
  inpaintOnly = !inpaintOnly;
  e.currentTarget.classList.toggle('active', inpaintOnly);
  renderGallery();
});
document.getElementById('searchInput').addEventListener('input', (e) => {
  searchQuery = e.target.value;
  renderGallery();
});

// ==================== 2D COMPARE VIEW ====================
const canvas2d = document.getElementById('canvas2d');
const compareLayers2d = document.getElementById('compareLayers2d');
const compareStage2d = document.getElementById('compareStage2d');
const layer2dMap = {};
let scale2d = 0.34, pan2dX = 0, pan2dY = 0;

function init2dCompare() {
  canvas2d.style.width = `${RIG.canvasWidth}px`;
  canvas2d.style.height = `${RIG.canvasHeight}px`;
  compareLayers2d.style.width = `${RIG.canvasWidth}px`;
  compareLayers2d.style.height = `${RIG.canvasHeight}px`;
  const origEl = document.getElementById('curtainOrigImg');
  if (origEl) {
    origEl.style.width = `${RIG.canvasWidth}px`;
    origEl.style.height = `${RIG.canvasHeight}px`;
  }
  RIG.parts.forEach(p => {
    const img = document.createElement('img');
    img.src = p.src;
    img.className = 'layer2d';
    img.style.left = `${p.bounds.x}px`;
    img.style.top = `${p.bounds.y}px`;
    img.style.width = `${p.bounds.w}px`;
    img.style.height = `${p.bounds.h}px`;
    img.style.zIndex = p.zIndex;
    compareLayers2d.appendChild(img);
    layer2dMap[p.id] = img;
  });
  sync2dLayers();
  updateCurtain();
}
function sync2dLayers() {
  RIG.parts.forEach(p => {
    if (layer2dMap[p.id]) layer2dMap[p.id].style.display = layerVis[p.id] ? 'block' : 'none';
  });
}
function update2dTransform() {
  canvas2d.style.transform = `translate(${pan2dX}px, ${pan2dY}px) scale(${scale2d})`;
}
function fit2d() {
  const rect = compareStage2d.getBoundingClientRect();
  if (!rect.height) return;
  scale2d = Math.min((rect.width - 40) / RIG.canvasWidth, (rect.height - 40) / RIG.canvasHeight);
  pan2dX = 0; pan2dY = 0;
  update2dTransform();
}
function updateCurtain() {
  const pct = Number(document.getElementById('curtainSlider').value);
  document.getElementById('curtainVal').textContent = `${pct}%`;
  document.getElementById('curtainOrigImg').style.clipPath = `inset(0 ${100 - pct}% 0 0)`;
  compareLayers2d.style.clipPath = `inset(0 0 0 ${pct}%)`;
  document.getElementById('curtainDivider').style.left = `${pct}%`;
  document.getElementById('curtainDivider').style.display = (pct <= 0 || pct >= 100) ? 'none' : 'block';
}
document.getElementById('curtainSlider').addEventListener('input', updateCurtain);
document.getElementById('reset2dBtn').addEventListener('click', fit2d);
// Curtain ref locked to native 1.png (./reference/original.png)
document.querySelectorAll('#compare2dPresets .btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#compare2dPresets .btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const m = btn.dataset.p2d;
    if (m === 'happy' || m === 'starry') {
      applyStripPreset('default');
      setExpression(m);
      document.getElementById('curtainSlider').value = 0;
      updateCurtain();
    } else {
      applyStripPreset(m);
      document.getElementById('curtainSlider').value = m === 'default' ? 50 : 0;
      updateCurtain();
    }
  });
});
let drag2d = false, d2x = 0, d2y = 0;
compareStage2d.addEventListener('mousedown', e => { drag2d = true; d2x = e.clientX - pan2dX; d2y = e.clientY - pan2dY; });
window.addEventListener('mousemove', e => { if (!drag2d) return; pan2dX = e.clientX - d2x; pan2dY = e.clientY - d2y; update2dTransform(); });
window.addEventListener('mouseup', () => drag2d = false);
compareStage2d.addEventListener('wheel', e => {
  e.preventDefault();
  scale2d = Math.max(0.10, Math.min(3.0, scale2d * (e.deltaY < 0 ? 1.12 : 0.89)));
  update2dTransform();
}, { passive: false });

// ==================== RAW LAYERS VIEW ====================
function renderRawLayers() {
  const grid = document.getElementById('rawGrid');
  const items = [
    { file: './reference/original.png', id: 'original_input', title: `原生输入基准原图 (${RIG.canvasWidth}×${RIG.canvasHeight})`, desc: '唯一像素基准原画（无超分、无调色），所有直接可见散件像素 100% 从此图直切' },
    ...(RIG.rawLayers || []),
  ];
  grid.innerHTML = '';
  items.forEach(item => {
    const card = document.createElement('div');
    card.className = 'raw-card';
    card.innerHTML = `
      <img loading="lazy" src="${item.file}" alt="${item.title}" />
      <div class="raw-info">
        <div class="part-title">${item.title}</div>
        <div class="part-sub" style="margin-top:3px;">${item.id}</div>
        <div class="part-note">${item.desc}</div>
      </div>
    `;
    card.addEventListener('click', () => window.open(item.file, '_blank'));
    grid.appendChild(card);
  });
}

// ==================== LIGHTBOX MODAL ====================
const modal = document.getElementById('lightboxModal');
const modalImg = document.getElementById('modalImg');
const modalStage = document.getElementById('modalStage');

function updateModalTransform() {
  modalImg.style.transform = `translate(${modalPanX}px, ${modalPanY}px) scale(${modalZoom})`;
  document.getElementById('modalZoomLabel').textContent = `${Math.round(modalZoom * 100)}%`;
}
function openLightboxById(pid) {
  let idx = filteredParts.findIndex(p => p.id === pid);
  if (idx < 0) {
    filteredParts = [...RIG.parts];
    idx = filteredParts.findIndex(p => p.id === pid);
  }
  if (idx >= 0) openLightbox(idx);
}
function openLightbox(idx) {
  modalIndex = (idx + filteredParts.length) % filteredParts.length;
  const p = filteredParts[modalIndex];
  modalZoom = 1; modalPanX = 0; modalPanY = 0;
  modalImg.src = p.src;
  document.getElementById('modalTitle').textContent = p.nameZh;
  document.getElementById('modalSub').textContent = `${p.id} · ${p.name}`;
  document.getElementById('modalNote').textContent = p.note || '';
  document.getElementById('modalBadges').innerHTML = `
    <span class="pill-badge">zIndex: ${p.zIndex}</span>
    <span class="pill-badge">${GROUP_LABELS[p.group] || p.group}</span>
    ${p.inpainted ? '<span class="pill-badge emerald">✨ AI 遮挡补全</span>' : ''}
    ${p.clipBy ? `<span class="pill-badge">Stencil 裁剪: ${p.clipBy}</span>` : ''}
  `;
  document.getElementById('modalKV').innerHTML = `
    <span class="k">PNG 尺寸</span><span class="v">${p.bounds.w} × ${p.bounds.h} px</span>
    <span class="k">画布坐标</span><span class="v">(${p.bounds.x}, ${p.bounds.y})</span>
    <span class="k">归一化锚点</span><span class="v">[${p.pivot[0]}, ${p.pivot[1]}]</span>
    <span class="k">建议网格密度</span><span class="v">${p.meshCols} × ${p.meshRows}</span>
    <span class="k">默认可见</span><span class="v">${p.visible ? '是' : '否（表情切换层）'}</span>
  `;
  const dl = document.getElementById('modalDownloadLink');
  dl.href = p.src;
  dl.download = `${p.id}.png`;
  updateModalTransform();
  modal.classList.add('open');
}
function closeLightbox() { modal.classList.remove('open'); }
document.getElementById('modalCloseBtn').addEventListener('click', closeLightbox);
modal.addEventListener('click', e => { if (e.target === modal) closeLightbox(); });
document.getElementById('modalPrevBtn').addEventListener('click', () => openLightbox(modalIndex - 1));
document.getElementById('modalNextBtn').addEventListener('click', () => openLightbox(modalIndex + 1));
document.getElementById('modalZoomIn').addEventListener('click', () => { modalZoom = Math.min(6, modalZoom * 1.25); updateModalTransform(); });
document.getElementById('modalZoomOut').addEventListener('click', () => { modalZoom = Math.max(0.4, modalZoom / 1.25); updateModalTransform(); });
document.getElementById('modalZoomReset').addEventListener('click', () => { modalZoom = 1; modalPanX = 0; modalPanY = 0; updateModalTransform(); });
modalStage.addEventListener('wheel', e => {
  e.preventDefault();
  modalZoom = Math.max(0.4, Math.min(6, modalZoom * (e.deltaY < 0 ? 1.15 : 0.87)));
  updateModalTransform();
}, { passive: false });
let dragM = false, mSX = 0, mSY = 0;
modalStage.addEventListener('mousedown', e => { dragM = true; mSX = e.clientX - modalPanX; mSY = e.clientY - modalPanY; });
window.addEventListener('mousemove', e => { if (!dragM) return; modalPanX = e.clientX - mSX; modalPanY = e.clientY - mSY; updateModalTransform(); });
window.addEventListener('mouseup', () => dragM = false);
window.addEventListener('keydown', e => {
  if (!modal.classList.contains('open')) return;
  if (e.key === 'Escape') closeLightbox();
  if (e.key === 'ArrowLeft') openLightbox(modalIndex - 1);
  if (e.key === 'ArrowRight') openLightbox(modalIndex + 1);
});

// Boot
init3dScene();
init2dCompare();
renderGallery();
renderRawLayers();
</script>
</body>
</html>
"""

def build_viewer(out_dir, html_path=None, title=None):
    out_dir = os.path.abspath(out_dir)
    rig_path = os.path.join(out_dir, 'rig.json')
    out_html = html_path or os.path.join(out_dir, 'index.html')
    with open(rig_path, 'r', encoding='utf-8') as f:
        rig_data = json.load(f)
    page_title = title or rig_data.get('modelName', 'Live2D 商业拆图')
    rig_json_str = json.dumps(rig_data, ensure_ascii=False)
    html_out = (
        HTML_TEMPLATE
        .replace('__RIG_JSON_PLACEHOLDER__', rig_json_str)
        .replace('__PAGE_TITLE__', page_title)
    )
    os.makedirs(os.path.dirname(os.path.abspath(out_html)), exist_ok=True)
    with open(out_html, 'w', encoding='utf-8') as f:
        f.write(html_out)
    print(f'Built 3D viewer: {out_html} ({os.path.getsize(out_html):,} bytes)')
    return out_html


def main():
    ap = argparse.ArgumentParser(description='Generate interactive 3D exploded-layer viewer from rig.json')
    ap.add_argument('--dir', required=True, help='Directory containing rig.json and parts/')
    ap.add_argument('--out', default=None, help='Output HTML path (default: <dir>/index.html)')
    ap.add_argument('--title', default=None, help='Page title (default: rig.json modelName)')
    args = ap.parse_args()
    build_viewer(args.dir, args.out, args.title)


if __name__ == '__main__':
    main()
