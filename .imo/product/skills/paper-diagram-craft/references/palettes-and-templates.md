# Publication Palettes & Self-Contained HTML / SVG Templates

## 1. Four CSS Token Palettes

### Style A · CVPR 2025 Research Style (Default; sampled from arXiv:2504.12104 Fig. 2)

```css
:root {
  --bg: #ffffff;
  --ink: #1f2329;       /* 1.25px fine ink lines & solid/dashed enclosures */
  --sub: #4b5563;
  --muted: #6b7280;
  /* Periwinkle: unchanged / frozen baseline / locked path */
  --peri-bg: #d8e0f4;
  --peri-bar: #c8d4ec;
  --peri-ink: #182c54;
  /* Apricot & Cream: newly introduced / active redesigned module */
  --apri-bg: #fce4d4;
  --cream-bg: #fcf0c8;
  --apri-ink: #9a3e0e;
  /* Sage: clean output / verified improvement */
  --sage-bg: #ecf4e4;
  --sage-mid: #c8e4b0;
  --sage-ink: #275329;
  /* Soft Rose: legacy bottleneck / anomaly / redundant overhead */
  --rose-bg: #f8d8dc;
  --rose-mid: #f4b4bc;
  --rose-ink: #9e2a3b;
  --sans: "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --mono: "SFMono-Regular", "Noto Sans Mono CJK SC", ui-monospace, Menlo, Consolas, monospace;
}
```

Composition signature:
- Outer frame `.paper`: `border: 1.2px solid #d1d5db; border-radius: 10px; background: #fff;`
- Dashed module enclosure `.enc`: `border: 1.3px dashed #1f2329; border-radius: 10px;` + top-right corner badge `.ribbon` (`border-left: 1.2px solid #1f2329; border-bottom: 1.2px solid #1f2329; border-radius: 0 9px 0 8px;`)
- Dual-branch topology: upper branch (periwinkle, frozen/baseline path) + lower branch (apricot/cream, toggleable redesigned path) + unified color swatch legend at the bottom.

### Style B · Nature Scientific Journal Style

```css
:root {
  --bg: #ffffff;
  --surf: #f4f7f7;
  --ink: #1f2d33;
  --sub: #54666e;
  --rule: #d5e0e2;
  --teal: #17727d;
  --teal-mid: #4ca3ad;
  --teal-bg: #e6f4f5;
  --coral: #d45b41;
  --coral-bg: #fdf0ec;
  --coral-bd: #f2c5b9;
  --ochre: #b57c1f;
  --ochre-bg: #fdf6e6;
}
```

Composition signature: soft borderless cards, `1px` thin journal rules, lowercase `a / b / c` panel tags in top-left corners, line/area curves for progressive gains and ablations.

### Style C · NeurIPS Modern Layered Architecture Style

```css
:root {
  --bg: #faf9fe;
  --card: #ffffff;
  --ink: #1e1b38;
  --sub: #575375;
  --ind: #4a3f9f;
  --ind-bg: #efedfc;
  --ind-bd: #cbc5f2;
  --mint: #167c70;
  --mint-bg: #e5f5f2;
  --mint-bd: #b3dfd7;
  --amb: #b07312;
  --amb-bg: #fef5e3;
  --amb-bd: #f2d59b;
  --rose: #b8425e;
  --rose-bg: #fcebf0;
  --rose-bd: #f0bfd0;
}
```

Composition signature: pale lavender canvas, distinct 3-tier architecture bands, horizontal composition/breakdown bars.

### Style D · Warm Morandi Storyboard Style

```css
:root {
  --paper: #faf7f1;
  --card: #ffffff;
  --ink: #2a241e;
  --sub: #63594f;
  --line: #ded6c8;
  --sage: #3d6340;
  --sage-bg: #e4eee0;
  --sage-bd: #b7cfb0;
  --terra: #b04a33;
  --terra-bg: #f8e5de;
  --terra-bd: #e5b7a8;
  --slate: #3d5a73;
  --slate-bg: #e3ebf1;
  --slate-bd: #bacbda;
  --sand-bg: #f6ecd7;
}
```

Composition signature: warm paper ground, espresso fine lines, filled step-number circles for design reviews, walkthroughs, and multi-stage storyboards.

---

## 2. Minimal Self-Contained HTML Diagram Skeleton

```html
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="One-line description of this diagram">
  <title>Diagram Title</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 100%;
      max-width: 100%;
      background: #ffffff;
      color: #1f2329;
      font-family: "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    /* Avoid fixed height or overflow:hidden on html/body so embedded/auto-height hosts expand cleanly */
    .paper {
      width: 100%;
      max-width: 1080px;
      margin: 0 auto;
      padding: 18px 20px;
      border: 1.2px solid #d1d5db;
      border-radius: 10px;
      background: #ffffff;
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 12px 18px;
      margin-top: 14px;
      padding-top: 10px;
      border-top: 1px dashed #d1d5db;
      font-size: 12px;
      color: #4b5563;
    }
    .swatch {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .swatch i {
      display: inline-block;
      width: 11px;
      height: 11px;
      border-radius: 3px;
      border: 1.1px solid #1f2329;
    }
    @media print {
      body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .controls { display: none !important; }
      .paper { border: none; max-width: 100%; padding: 0; }
    }
  </style>
</head>
<body>
  <div class="paper">
    <!-- Header + optional interactive scenario switches (.controls) -->
    <!-- Inline SVG or CSS Grid architecture diagram -->
    <div class="legend">
      <span class="swatch"><i style="background:#d8e0f4"></i>Baseline / Unchanged</span>
      <span class="swatch"><i style="background:#fce4d4"></i>New / Modified</span>
      <span class="swatch"><i style="background:#ecf4e4"></i>Optimized Output</span>
      <span class="swatch"><i style="background:#f8d8dc"></i>Legacy Bottleneck</span>
    </div>
  </div>
  <script>/* Pure vanilla JS for interactive toggles; zero external CDN calls */</script>
</body>
</html>
```

## 3. Standalone Crisp SVG Rules

- Include a top-right or bottom status legend whenever showing diffs (e.g., `● Added` `#2563EB`, `● Modified` `#D97706`, `● Unchanged` `#64748B`, or Style A semantic swatches).
- Stick to universally portable SVG elements: `<rect>`, `<circle>`, `<polygon>`, `<line>`, `<polyline>`, `<path>`, `<text>`, and `<linearGradient>` (`objectBoundingBox`).
- Avoid `<clipPath>`, `<mask>`, `<pattern>`, and heavy `<filter>` blur chains when the SVG must import cleanly into vector editors, PDF toolchains, or collaborative whiteboards.
- Always XML-escape `<`, `>`, and `&` inside `<text>` (`&lt;`, `&gt;`, `&amp;`) so strict XML/SVG parsers never drop labels.

## 4. Exporting for Papers, Slides, and Docs

- **High-DPI PNG / Visual Check**: render with headless Chromium / Playwright at `deviceScaleFactor: 2` (e.g., `820px` width for docs, `1200px` for slides/papers) and visually inspect both default and toggled states.
- **Vector PDF (LaTeX / Papers)**: use `@media print` with `print-color-adjust: exact`, hide `.controls`, and print to PDF or extract the inline `<svg>` directly (`xmlns="http://www.w3.org/2000/svg"` + explicit `viewBox`).
- **Embedded Iframe Hosts**: keep `html, body` auto-height with `width: 100%` and total file size `<= 500 KB`; add host-specific `<meta>` tags only in a host-specific wrapper or adapter skill.
