# Pillar C — Adversarial Responsive Stress Matrix

Load this reference during **Phase 2 (3-Pillar Audit)** and **Phase 3 (Mode 2 Automated Browser Sweep)** to evaluate target components against deterministic viewport cliffs, parent container squeezes, dynamic viewport heights, touch ergonomics, and accessibility text scaling.

---

## 1. Master Viewport & Modality Stress Table

| Stress Case | Dimensions / Environment | Primary Failure Modes Targeted | Severity Baseline |
| :--- | :--- | :--- | :--- |
| **Micro Mobile (WCAG 1.4.10 Reflow)** | `320px × 568px` | Document horizontal scroll (`scrollWidth > innerWidth`), clipped primary CTAs, crushed `<input>` fields (`< 120px` usable width), overflowing breadcrumbs/pills. | **Critical** |
| **Compact Mobile** | `375px × 667px` | 2-button action rows colliding, modal footer buttons wrapping unevenly or overflowing, cramped multi-column summary cards. | **Major** |
| **Breakpoint Cliff Edges (`bp ± 1px`)** | `639/640`, `767/768`, `1023/1024`, `1279/1280`, `1535/1536` *(or project custom breakpoints `± 1px`)* | "Dead zones" right before column transitions: 3–4 cards crushed at `1024px` (`lg`), or over-stretched single-column cards at `767px` (`md - 1px`). | **Major** |
| **Parent Container Squeeze** | `280px` & `360px` container inside a `1440px` desktop viewport | Exposes `@media (min-width: 1024px)` multi-column assumptions when rendered beside an open sidebar, inside a slide-over drawer, or inside a split inspector pane. | **Critical** |
| **Short Mobile Landscape & `dvh`** | `667px × 375px` (`100vh` vs `100dvh` / `100svh`) | `h-screen` / `100vh` bottom bars clipped behind mobile browser chrome; non-scrollable centered modals taller than `375px`; sticky headers/footers consuming `> 35%` of vertical height. | **Critical** |
| **Ultra-Wide Desktop** | `2560px × 1440px` | Missing `max-w-*` shell causing prose lines `> 75ch`, detached far-right action buttons across full-bleed toolbars, and distorted hero media (`aspect-*` / `object-cover` missing). | **Minor – Major** |
| **Coarse Touch & No-Hover** | `pointer: coarse`, `hover: none` | Unreachable hover-gated edit/delete menus (`opacity-0 group-hover:opacity-100`), interactive tap targets `< 44×44px` (WCAG 2.5.5) or `< 24×24px` / `< 8px` gap (WCAG 2.5.8), missing `env(safe-area-inset-*)` on notched devices. | **Critical** |
| **Root Font / Accessibility Zoom** | Root `font-size: 200%` (`32px` base `1rem`) | Fixed pixel heights (`h-9`, `h-10`, `height: 40px`) on buttons, navbars, badges, or cards clipping wrapped 2-line labels when `rem` doubles. | **Major** |

---

## 2. Quantitative Audit Thresholds

1. **Zero Unintended Document Overflow:**
   - At every width from `320px` through `2560px`, `document.documentElement.scrollWidth` must equal `window.innerWidth` (`0px` excess). Intentional horizontal scrollers (wide tables, code blocks, filter chip rails) must isolate overflow locally (`overflow-x-auto max-w-full`) so the page root never scrolls horizontally.
2. **Breakpoint Cliff Resilience (`bp - 1px` & `bp + 1px`):**
   - Check each breakpoint defined in Phase 1 (default Tailwind: `640`, `768`, `1024`, `1280`, `1536`).
   - At `bp + 1px` (e.g., `1024px` where a 3-column grid activates plus a `260px` sidebar), calculate effective track width: `(1024 - 260 - 48_padding - 32_gaps) / 3 = 228px`. Flag tracks narrower than a card's minimum readable content width (`~240px–260px`).
3. **Vertical Viewport Safety (`667×375` Landscape):**
   - Combined height of `position: sticky` / `position: fixed` top + bottom chrome must not exceed `35%` (`~130px`) at `375px` viewport height; collapse or unpin secondary toolbars on short viewports (`@media (max-height: 480px)`).
   - Full-height shells must use `min-h-dvh` (`min-height: 100dvh` with `100vh` fallback) rather than rigid `h-screen` (`height: 100vh`) + `overflow-hidden` unless building an explicit fixed-pane canvas with internal `min-h-0 overflow-y-auto` scroll regions.
4. **Touch Target & Safe-Area Compliance:**
   - Primary mobile controls: `>= 44px × 44px` (`min-h-11 min-w-11` or `hitSlop` in React Native / `ConstrainedBox` in Flutter).
   - Dense inline controls: never `< 24px × 24px`, with `>= 8px` separation between adjacent destructive/action targets.
   - Edge-pinned bottom bars/drawers: include `pb-[max(1rem,env(safe-area-inset-bottom))]` (or `SafeArea` in Flutter / `SafeAreaView` in React Native).
5. **Line Length & Ultra-Wide Ergonomics:**
   - Body copy blocks must stay bounded (`max-w-prose` / `60ch–75ch`).
   - Application shells at `2560px` should either constrain content (`max-w-7xl` / `max-w-screen-2xl mx-auto`) or intentionally allocate extra space to multi-pane workspaces rather than stretching a 2-column form across `2500px`.

---

## 3. Mode 2 — Automated Browser Sweep DOM Probe

When running **Phase 3 Mode 2** via browser automation against a live dev server, sweep `[320, 375, 639, 640, 767, 768, 1023, 1024, 1279, 1440, 2560]` (at `800px` height) plus `667×375` landscape, executing this zero-dependency inspection probe at each size:

```js
(() => {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const docOverflowPx = Math.max(0, document.documentElement.scrollWidth - vw);

  const overflowingNodes = [];
  for (const el of document.querySelectorAll('body *')) {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;

    if (rect.right > vw + 1 || rect.left < -1) {
      overflowingNodes.push({
        tag: el.tagName.toLowerCase(),
        id: el.id || null,
        className: typeof el.className === 'string' ? el.className.slice(0, 80) : '',
        excessRightPx: Math.round(rect.right - vw),
        leftPx: Math.round(rect.left),
      });
    }
  }

  // Measure left/right gutter alignment of top-level landmarks & sections
  const sectionEdges = Array.from(
    document.querySelectorAll('header, nav, main > section, main > div, footer')
  )
    .map((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0
        ? {
            tag: el.tagName.toLowerCase(),
            className: typeof el.className === 'string' ? el.className.slice(0, 60) : '',
            left: Math.round(r.left),
            rightGap: Math.round(vw - r.right),
          }
        : null;
    })
    .filter(Boolean);

  // Flag undersized interactive targets at mobile/tablet widths (< 1024px)
  const smallTargets = [];
  if (vw < 1024) {
    for (const ctrl of document.querySelectorAll('button, a[href], input, select, [role="button"]')) {
      const r = ctrl.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && (r.width < 44 || r.height < 44)) {
        smallTargets.push({
          tag: ctrl.tagName.toLowerCase(),
          text: (ctrl.textContent || ctrl.getAttribute('aria-label') || '').trim().slice(0, 32),
          width: Math.round(r.width),
          height: Math.round(r.height),
        });
      }
    }
  }

  return {
    viewport: `${vw}x${vh}`,
    docOverflowPx,
    overflowCount: overflowingNodes.length,
    overflowSample: overflowingNodes.slice(0, 10),
    sectionEdges,
    smallTargetCount: smallTargets.length,
    smallTargetsSample: smallTargets.slice(0, 10),
  };
})();
```
