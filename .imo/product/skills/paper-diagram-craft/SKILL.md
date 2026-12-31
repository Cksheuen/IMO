---
name: paper-diagram-craft
description: >-
  Publication-grade interactive HTML and standalone SVG diagram craft for
  papers, architecture docs, design reviews, and reports. Use when creating
  CVPR 2025, Nature, NeurIPS, or Warm Morandi style architecture figures,
  topology comparisons, before/after interactive demos, or crisp vector SVGs
  (论文画图、学术风架构图、交互式 HTML 图表、SVG 示意图).
---

# Paper & Technical Diagram Craft

Build publication-grade, low-noise visual diagrams that explain architecture,
flows, or ablations at a glance—avoiding raw dark-box Mermaid dumps and rainbow
cards. Host-agnostic: works for papers, local HTML viewers, slides, static
sites, docs, or embedded iframes.

## Mode Selection

| Scenario | Format | Core Rule |
| --- | --- | --- |
| **Architecture / before-after / interactive toggles / ablations** | **Single-file HTML** | Pure HTML+CSS+SVG+vanilla JS (`<= 500 KB`), zero CDN, responsive width |
| **Editable vector figure / paper PDF / slide / whiteboard** | **Standalone SVG** | Portable primitives only, explicit legend, XML-escape `<`/`>` in `<text>` |
| **Linear pipeline (`<= 4` boxes)** | **2 short sentences** | Never draw filler diagrams for a straight line |

## Four Built-In Palettes (Default: Style A)

| Style | Aesthetic | Best For |
| --- | --- | --- |
| **A · CVPR 2025** (default) | White `#fff`, `1.25px` `#1f2329` ink, dashed boxes + corner ribbons, periwinkle/apricot/sage/rose pastels | System architectures, dual-branch before/after topologies |
| **B · Nature** | Borderless soft cards, `1px` rules, `a/b/c` tags, teal × coral | Curves, ablations, quantitative comparisons |
| **C · NeurIPS** | Pale lavender `#faf9fe`, indigo × mint | 3-tier stacks, breakdown bars |
| **D · Warm Morandi** | Warm paper `#faf7f1`, espresso ink, sage × terracotta | Design reviews, storyboards |

Full CSS tokens, HTML/SVG skeletons, and PDF/PNG export recipes: [references/palettes-and-templates.md](references/palettes-and-templates.md).

## Hard Craft & Visual Check Gate

1. **Zero external deps**: inline CSS/SVG/JS, system CJK/Latin font stacks, no CDN or large Base64 blobs.
2. **Fluid & print-ready**: `width: 100%; max-width: 100%; box-sizing: border-box;` (no clipping `height`/`overflow: hidden`); add `@media print` for PDF.
3. **Visual check**: screenshot default + toggled states in a headless browser at target width (`820px` doc / `1200px` wide) and confirm zero overlap, clipping, or broken wrapping.
