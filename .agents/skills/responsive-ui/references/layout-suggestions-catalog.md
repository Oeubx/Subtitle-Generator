# Part B — Layouting Suggestions Architectural Catalog (`L1..LN`)

> **Progressive-Disclosure Rule:** Load this file **ONLY when `layout_suggestions === true`** in the resolved Phase 0 configuration. Never load or output items from this catalog when `layout_suggestions === false`, and never execute `L1..LN` automatically during `"fix all"` (require `"apply L1"` or `"fix all + layout suggestions"`).

Use these composable architectural patterns to formulate high-leverage **Part B (`L1..LN`)** recommendations tailored to the target codebase's framework and styling system.

---

## L-Pattern 1: Intrinsic `RAM` Auto-Fit Grid (Eliminating Breakpoint Cliffs)

- **When to Suggest:** Card grids, KPI stat tiles, or media galleries currently step through brittle viewport media queries (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4`) that squeeze cards at `1024px` when a sidebar is open or over-stretch them at `767px`.
- **Architecture (`Repeat, Auto-fit, Minmax` with `min(100%, X)` safety floor):**
  - **Modern CSS:**
    ```css
    .cards-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
      gap: clamp(1rem, 2vw, 1.5rem);
    }
    ```
  - **Tailwind CSS:** `grid grid-cols-[repeat(auto-fit,minmax(min(100%,16rem),1fr))] gap-4 sm:gap-6`
  - **Flutter:** `GridView.builder` / `SliverGrid` with `SliverGridDelegateWithMaxCrossAxisExtent(maxCrossAxisExtent: 320, mainAxisSpacing: 16, crossAxisSpacing: 16)`
- **Why It Improves Responsiveness:** Zero media queries required; automatically drops to 1 column below `16rem` (`256px`) without overflowing at `320px` and reflows seamlessly when sibling sidebars/drawers resize.

---

## L-Pattern 2: `@container` Query Shell for Sidebar & Split-Pane Workspaces

- **When to Suggest:** Application shells have collapsible navigation sidebars, resizable inspector panels, or slide-over drawers, causing inner components styled with `@media` breakpoints to misjudge their available width.
- **Architecture:**
  - Declare the main workspace slot and secondary panes as inline-size query containers:
    - **CSS:** `container-type: inline-size; container-name: main-pane;`
    - **Tailwind v3.4+ / v4:** `@container/main min-w-0 flex-1` on the main region; `@md/main:grid-cols-2 @2xl/main:grid-cols-3` on child layouts.
    - **Flutter:** Wrap reusable panel widgets in `LayoutBuilder` and branch on `constraints.maxWidth` rather than `MediaQuery.sizeOf(context).width`.
- **Why It Improves Responsiveness:** Decouples component layout completely from window size—the exact same component works identically inside a `360px` drawer, a `720px` split pane, or a `1440px` full page.

---

## L-Pattern 3: Shared `<PageContainer>` Gutter & Max-Width Primitive

- **When to Suggest:** Multiple stacked route sections (`Header`, `TabsBar`, `AlertBanner`, `MainGrid`, `Footer`) each re-declare ad-hoc `px-*` and `max-w-*` classes, leading to recurring **Axis 1** gutter misalignments.
- **Architecture:**
  - Extract a single canonical `<PageContainer>` (or `.page-container` CSS utility / Flutter `ResponsiveCenter` widget) enforcing unified horizontal rhythm (`mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8`).
  - Full-bleed background bands wrap `<PageContainer>` inside the `<section>` rather than inventing custom padding per band.
- **Why It Improves Responsiveness:** Guarantees mathematical left/right rail alignment across every route and breakpoint from `320px` to `2560px`.

---

## L-Pattern 4: Responsive Data Table Split (Sticky Primary Column vs. Mobile Summary Cards)

- **When to Suggest:** Wide 6–10 column `<table>` views either crush cells unreadably on `< 768px` or force blind horizontal scrolling where row identity (Name / Invoice ID) scrolls off-screen.
- **Architecture (Choose Best Fit for Domain):**
  1. **Analytical / Comparison Tables:** Sticky primary identifier column (`sticky left-0 z-10 bg-inherit`) + horizontal scroll container (`w-full overflow-x-auto`) with subtle scroll-edge shadow indicators.
  2. **Transactional / Action Lists:** Dual representation or CSS Grid responsive rows—tabular layout `>= md`, structured 2-row summary cards `< md` (Primary ID + Status badge on top row, key metrics + `>= 44px` action trigger on bottom row).
- **Why It Improves Responsiveness:** Preserves scannability and action reachability at `320px` without truncating financial figures or status labels.

---

## L-Pattern 5: Responsive Overlay Adaptation (Desktop Dialog -> Mobile Bottom Sheet)

- **When to Suggest:** Centered desktop modals with multi-field forms or action menus feel cramped at `320px–480px`, collide with virtual keyboards, or clip in `667×375` landscape.
- **Architecture:**
  - `>= sm` (`640px+`): Centered dialog (`max-w-lg max-h-[85dvh] flex flex-col`) with scrollable body (`min-h-0 flex-1 overflow-y-auto`).
  - `< sm`: Bottom-anchored sheet (`w-full max-h-[90dvh] rounded-t-2xl pb-[max(1rem,env(safe-area-inset-bottom))]`) placing primary thumb actions comfortably in the lower reach zone.
- **Why It Improves Responsiveness:** Respects mobile thumb ergonomics, dynamic viewport height (`dvh`), notched device safe areas, and on-screen keyboard reflow.

---

## L-Pattern 6: Fluid Spacing & Typography Scale via `clamp()`

- **When to Suggest:** Hero sections, marketing headers, or dashboard shells step abruptly across 4+ breakpoint classes (`text-2xl sm:text-3xl md:text-4xl lg:text-5xl`, `py-8 sm:py-12 md:py-16 lg:py-24`).
- **Architecture:**
  - Replace staircase breakpoint utilities with smooth fluid tokens bounded by accessible `rem` floors/ceilings:
    - Section vertical rhythm: `padding-block: clamp(2rem, 5vw, 5rem);`
    - Display heading: `font-size: clamp(1.75rem, 1.2rem + 2.2vw, 3.25rem);` (always retaining a `rem` component so `200%` browser text zoom still scales!).
- **Why It Improves Responsiveness:** Eliminates sudden layout jumps at `bp ± 1px` while preserving WCAG text-zoom accessibility.

---

## L-Pattern 7: Priority Action Toolbar & Wrapping Filter Bar

- **When to Suggest:** Page headers pack a title, search box, 4 filter dropdowns, and 2 CTA buttons into a rigid single row that collides between `640px` and `1023px`.
- **Architecture:**
  - Split header into a `flex flex-wrap items-center justify-between gap-3` shell with `min-w-0` title group (`flex-1 basis-60`) and natural-wrapping control group, collapsing secondary actions into an overflow `"More"` menu (`>= 44×44px` trigger) below `@md` / `md`.
- **Why It Improves Responsiveness:** Prevents mid-tablet toolbar collisions without prematurely forcing a stacked mobile layout at `900px`.
