# Pillar A & Pillar B — Container Resilience & 3-Axis Unmatched Spacing Engine

Load this reference during **Phase 2** to systematically detect fragile containers (**Pillar A**) and unmatched spacing across sibling edges, breakpoint transitions, and hierarchy scales (**Pillar B**).

---

## 1. Pillar A: Container Resilience Diagnostics

### A1. Hardcoded Width & Minimum-Width Overflow
- **Anti-Pattern Signatures:**
  - Tailwind: `w-[480px]`, `w-96` (`384px` > `320px` micro mobile!), `min-w-[360px]`
  - CSS: `width: 500px;`, `min-width: 400px;`
  - Flutter: `SizedBox(width: 420, ...)`, `Container(width: 450, ...)`
- **Why It Breaks:** Exceeds `320px` / `375px` mobile viewports or `280px–360px` split-pane containers, forcing horizontal clipping or page-level scrollbars.
- **Intrinsic Fix Pattern:**
  - Replace rigid width with fluid fill + max ceiling: `w-full max-w-[480px]` (`width: 100%; max-width: 30rem;`).
  - Replace rigid `min-w-[360px]` inside grids/flex tracks with safe clamped floors: `min-w-[min(100%,360px)]` or grid `minmax(min(100%, 22rem), 1fr)`.

### A2. Missing Flex & Grid Shrink Guards (`min-w-0` / `shrink-0`)
- **Anti-Pattern Signatures:**
  - Flex child holding headings, emails, URLs, `truncate` text, `<pre>`, or nested horizontal scrollers without `min-w-0` (`min-width: 0`). Because Flexbox and CSS Grid default items to `min-width: auto`, long or wide children refuse to shrink below their intrinsic content width and blow out the parent container.
  - Adjacent avatars, status dots, chevrons, or leading icons inside a flex row missing `shrink-0` (`flex-shrink: 0`), squishing circles into ovals at `320px`.
  - Nested vertical scroll areas (`overflow-y-auto`) inside flex columns missing `min-h-0` (`min-height: 0`), breaking internal scrolling.
- **Intrinsic Fix Pattern:**
  - Add `min-w-0 flex-1` to flexible content wrappers and `shrink-0` to fixed-aspect icons/badges/avatars.
  - In Flutter `Row` widgets, wrap variable text/content in `Expanded` or `Flexible` so `RenderFlex` never overflows.

### A3. `@media` Viewport-Query Trap Inside Narrow Parent Containers
- **Anti-Pattern Signatures:**
  - Reusable cards, stat strips, or filter bars using `md:grid-cols-2 lg:grid-cols-3` (`@media (min-width: 1024px)`) while mounted beside a `280px` sidebar, inside a `380px` drawer, or inside a 50/50 split pane.
- **Why It Breaks:** `window.innerWidth` is `1280px` (`>= lg`), so the component renders 3 columns inside a `360px` container (`~105px` per column!).
- **Intrinsic Fix Pattern:**
  - Tactical fix (Part A): Switch child grids to intrinsic auto-fit (`grid-cols-[repeat(auto-fit,minmax(min(100%,15rem),1fr))]`) or wrap parent region with `@container` (`container-type: inline-size`) and use `@md:grid-cols-2 @xl:grid-cols-3`.

### A4. Unisolated Wide Tables, Code Blocks & Media Embeds
- **Anti-Pattern Signatures:**
  - Raw `<table>`, `<pre><code>`, `<iframe>`, or fixed-dimension `<svg>`/`<canvas>` directly inside a layout column without scroll/aspect containment.
- **Intrinsic Fix Pattern:**
  - Wrap tables/code blocks in `<div class="w-full max-w-full overflow-x-auto">` (ensuring ancestor Flex/Grid tracks also carry `min-w-0`).
  - Constrain media with `max-w-full h-auto` or explicit `aspect-video w-full object-cover`.

### A5. Unbounded Ultra-Wide Stretch (`2560px+`)
- **Anti-Pattern Signatures:**
  - Page sections or topbars with `w-full px-6` and no `max-w-*` inner container, stretching title-left / button-right rows `2,500px` apart and prose paragraphs past `120ch`.
- **Intrinsic Fix Pattern:**
  - Constrain content shells (`mx-auto w-full max-w-7xl`) and cap reading columns (`max-w-prose` / `max-w-3xl`).

---

## 2. Pillar B: 3-Axis Unmatched Spacing Engine

Audit spacing deliberately across three distinct axes so subtle visual misalignment and breakpoint jarring are caught alongside overt overflows.

### Axis 1 — Sibling & Container Gutter Misalignment

1. **Vertical Sibling Horizontal Gutter Step:**
   - *Symptom:* Stacked sibling containers meant to share a clean left/right vertical alignment rail use inconsistent horizontal padding at one or more breakpoints.
   - *Classic Example:*
     - `PageHeader`: `px-6` (`24px` at all widths)
     - `FilterToolbar`: `px-4 sm:px-6` (`16px` on mobile)
     - `CardsGrid`: `px-2 md:px-6` (`8px` below `768px`)
     - *Result:* At `375px`, the left margin zig-zags `24px -> 16px -> 8px` down the page.
   - *Fix:* Harmonize stacked sibling gutters to a single responsive progression (`px-4 sm:px-6 lg:px-8`) or lift padding into one shared parent container.
2. **Unintended Symmetric Card / Modal Padding Asymmetry:**
   - *Symptom:* A card header uses `px-6 pt-5` while its body uses `px-4 pb-6`, or left/right padding differs (`pl-6 pr-3`) without an intentional trailing icon button optical offset.
   - *Fix:* Align header, body, and footer horizontal insets (`px-4 sm:px-6`) across the entire card/dialog vertical stack.

### Axis 2 — Erratic Breakpoint Transitions & Stacking Gap Failures

1. **Axis-Locked Spacing on Responsive Flex Direction Stacks (`space-x-*` / `ml-*` Trap):**
   - *Symptom:* `flex flex-col sm:flex-row space-x-4` or `ml-3` on the second button.
   - *Result:* Below `640px` (`flex-col`), buttons have **`0px` vertical gap** (touching each other) while button #2 is shifted **`16px` to the right** (`margin-left: 1rem`)!
   - *Fix:* Replace `space-x-*` / directional sibling margins with two-axis Flexbox/Grid `gap-*` (`flex flex-col sm:flex-row gap-3 sm:gap-4`).
2. **Forgotten Mobile Base Gutters:**
   - *Symptom:* `md:px-8 lg:px-12` or `sm:p-6` with **no base mobile utility** (`0px` padding below `sm`/`md`), gluing text and borders directly against the `320px`/`375px` viewport edge.
   - *Fix:* Always declare mobile-first base padding (`px-4 md:px-8 lg:px-12`, `p-4 sm:p-6`).
3. **Non-Monotonic Spacing Jumps:**
   - *Symptom:* Padding or gap shrinks then grows across ascending breakpoints (`p-6 sm:p-3 lg:p-8`, `gap-8 md:gap-2 lg:gap-6`) without a structural density change to justify it.
   - *Fix:* Enforce a smooth monotonic progression (`p-4 sm:p-6 lg:p-8` or `clamp(1rem, 2.5vw, 2rem)`).

### Axis 3 — Off-Scale Magic Values & Spacing Hierarchy Inversions

1. **Off-Scale Magic Pixel Values:**
   - *Symptom:* Arbitrary one-off values (`padding: 13px 19px`, `margin-top: 22px`, `gap-[17px]`) that violate the project's `4px` / `8px` (`0.25rem`) token rhythm extracted in Phase 1.
   - *Fix:* Snap to the nearest design-system token (`12px` / `16px` / `20px` / `24px`) unless compensating for an explicit border thickness (`calc(1rem - 1px)`).
2. **Proximity / Hierarchy Inversion (Inner Gap > Outer Padding):**
   - *Symptom:* Inside a bounded card or panel, the internal gap between related child items exceeds the card's own outer padding or the gap between separate sibling cards (for example, `p-3 gap-8` inside a card sitting in a `gap-4` grid).
   - *Why It Breaks:* Violates Gestalt Law of Proximity—elements inside a card appear further apart from each other than from neighboring cards.
   - *Fix:* Keep `inner_element_gap <= card_padding` across every breakpoint (e.g., `p-4 gap-3 sm:p-6 sm:gap-4`).

---

## 3. Severity Assignment Guide for Part A (`#1..#N`)

| Severity | Criteria |
| :--- | :--- |
| **Critical** | Clipped or unreachable content/controls, horizontal document scrollbar (`> 0px`), unreachable hover-only actions on touch devices, tap targets `< 24px` or overlapping, broken modal scroll clipping CTAs in landscape. |
| **Major** | Visible Axis 1 sibling gutter misalignment (`>= 8px` step), `space-x-*` stacked indent/zero-gap collision, crushed cliff-edge columns (`bp ± 1px`), fixed-height text clipping at `200%` `rem`, tap targets `24px–43px` on primary mobile actions. |
| **Minor** | Off-scale magic pixel spacing (`13px`, `19px`), mild Axis 3 hierarchy inversion without clipping, ultra-wide `2560px` prose stretch (`> 80ch`) without functional breakage. |
