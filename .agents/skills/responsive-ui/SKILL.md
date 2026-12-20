---
name: responsive-ui
description: >-
  Adversarial responsive UI stress-testing, container resilience, and 3-axis spacing consistency skill.
  Use when the user asks to run responsive-ui, stress-test responsiveness, find broken or rigid containers,
  audit unmatched spacing or misaligned gutters across breakpoints, test mobile/tablet/cliff-edge viewports,
  mount a responsive stress toggle, configure responsive-ui preferences, or get responsive layouting suggestions.
---

# `responsive-ui` — Adversarial Responsive & Spacing Stress-Test Skill

Stress-test UI geometry, parent container resilience, 3-axis spacing consistency, breakpoint cliffs, and device modalities interactively.

## Core Operating Rules

1. **Zero Mock-Data Mutation:** Never alter mock data schemas or inject synthetic strings/counts (that belongs to `break-ui`). Focus 100% on containers, spacing rhythm, viewports, and input modalities.
2. **Report First, Fix on Command:** Never rewrite component layouts unprompted unless the user explicitly asks to `"audit and fix all"` upfront.
3. **Safe `"fix all"` Boundary:** `"fix all"` applies **Part A tactical bug fixes (`#1..#N`) only**—never apply Part B structural re-layouts (`L1..LN`) unless `"apply L1"` or `"fix all + layout suggestions"` is explicitly requested.
4. **Intrinsic-First & Stack-Native Fixes:** Prefer intrinsic rules (`min-w-0`, `shrink-0`, `flex-wrap`, `gap-*`, `clamp()`, `minmax(min(100%, X), 1fr)`, `@container`, `100dvh`) strictly matching the project's existing styling system and spacing scale.

---

## Phase 0: Stateful Pre-Flight Permission & Config Gate

Before inspecting UI components or mounting a dev harness, resolve configuration in priority order:
1. **Workspace Override:** `<project-root>/.agents/responsive-ui.config.json`
2. **Installed Skill Fallback:** `./config.json` (in this skill's directory)

Detect the workspace stack hint (`<detected-stack>`) from manifests (`package.json`, `tailwind.config.*` / `@tailwindcss/*`, `nuxt.config.*` / `svelte.config.*`, `pubspec.yaml`, `app.json` / `react-native`).

### Case A — `last_updated === "DEFAULT"` (Mandatory First-Run Hard Stop)

**STOP before auditing or modifying any UI file** and output this prompt:

```markdown
### `responsive-ui` — First-Run Configuration & Permission

Before running `responsive-ui`, please confirm or customize your preferences (currently at `DEFAULT`):

1. **Target Stack Scope** *(detected in workspace: `<detected-stack>`)*:
   - `[1]` `web-tailwind-react` — React / Next.js + Tailwind CSS
   - `[2]` `web-vue-svelte` — Vue / Nuxt / Svelte / SvelteKit (+ Tailwind or scoped CSS)
   - `[3]` `web-vanilla-css` — HTML / CSS Modules / Sass / Modern CSS
   - `[4]` `web-all` — General Web UI *(current default)*
   - `[5]` `flutter` — Flutter (`LayoutBuilder`, `MediaQuery`, adaptive widgets)
   - `[6]` `react-native` — React Native / Expo (`useWindowDimensions`, Flexbox, SafeArea)
   - `[7]` `auto-detect` — Automatically match workspace manifests
2. **Layouting Suggestions after Findings**: **`ON`** *(default)* — Toggle `ON` or `OFF`?
   *(When `ON`, appends optional structural layout improvements `L1..LN` after container & spacing bug findings.)*

Reply with your choice (e.g., `"1, ON"`, `"keep defaults"`, or `"5, OFF"`), and I will save your preferences with today's timestamp and start the audit.
```

Once the user replies:
- Save the full config object to `<project-root>/.agents/responsive-ui.config.json` (write to `./config.json` **only** if the user explicitly requests machine-global defaults or no project workspace exists).
- Replace `"DEFAULT"` with the exact current local date and time in `YYYY-MM-DD HH:mm:ss ±HH:mm` format (even if the user chose `"keep defaults"`), then proceed to Phase 1.

### Case B — `last_updated !== "DEFAULT"` (Configured Workspace)

1. **Explicit Reconfiguration Request:**
   - `"responsive-ui config"` -> Re-open the Phase 0 picker and refresh `last_updated`.
   - `"turn off layout suggestions"` / `"enable layout suggestions"` / `"switch stack to <stack>"` -> Update `<project-root>/.agents/responsive-ui.config.json` with a fresh `last_updated` timestamp.
   - `"reset responsive-ui config"` -> Reset `target_stack_scope.selected` to `"web-all"`, `layout_suggestions` to `true`, and `last_updated` back to `"DEFAULT"`.
2. **Stack Conflict Check:** If `target_stack_scope.selected` is not `"auto-detect"` and workspace manifests clearly conflict (e.g., `pubspec.yaml` in a Flutter repo while config is `"web-tailwind-react"`), pause for a 1-step stack-switch confirmation and refresh `last_updated` if switched.
3. **Standard Execution:** Do **not** block. Print a 1-line active summary and continue immediately to Phase 1:
   > `responsive-ui active | Stack: <resolved-stack> | Layout Suggestions: <ON|OFF> | Last updated: <last_updated>`

---

## Phase 1: Design Token, Breakpoint & Container Mapping

Inventory the target component, route, or layout shell before flagging defects:
1. **Extract Responsive Tokens:** Project breakpoints (`sm`–`2xl`, `@theme`, `@media` thresholds, or Flutter/RN breakpoint constants) and spacing token increments (`4px`/`0.25rem` scale, `--space-*`, or design-system spacing constants).
2. **Map Structural Surfaces:** Outer page/section containers (`max-w-*`, centering margins, horizontal gutters), multi-column Flex/Grid tracks, cards, sidebars, drawers, split panes, modals, sticky bars, tables, media embeds, and action toolbars.

---

## Phase 2: Adversarial 3-Pillar Audit

Load the required progressive-disclosure references before scoring defects:
- Read [./references/containers-and-spacing.md](./references/containers-and-spacing.md) for **Pillar A** and **Pillar B** heuristics.
- Read [./references/stress-matrix.md](./references/stress-matrix.md) for **Pillar C** viewport, cliff-edge, and modality thresholds.
- Read **only** the section matching the active `target_stack_scope` in [./references/stack-adapters.md](./references/stack-adapters.md).

Audit every mapped surface across three pillars:
1. **Pillar A — Container Resilience:** Fixed pixel widths (`w-[480px]`, `width: 500px`) lacking `w-full max-w-*`; Flex/Grid items missing `min-w-0` or icons missing `shrink-0`; `@media` rules failing inside narrow `280px–420px` parent containers (sidebars/drawers/split panes) where `@container` is required; unbounded `2560px+` stretch (`> 75ch` prose or detached actions).
2. **Pillar B — 3-Axis Unmatched Spacing Engine:**
   - *Axis 1 (Sibling Gutter Alignment):* Stacked sections with mismatched horizontal padding (`px-6` header over `px-3 md:px-6` grid) or unintended asymmetric card/modal padding.
   - *Axis 2 (Breakpoint Transitions):* Non-monotonic jumps (`p-6 sm:p-3 lg:p-8`), missing base mobile gutters (`md:px-8` with `0` base), and axis-locked `space-x-*` / `ml-*` utilities failing when `flex-col sm:flex-row` stacks vertically instead of `gap-*`.
   - *Axis 3 (Scale & Hierarchy):* Off-grid magic values (`13px`, `19px`, `22px`) and hierarchy inversions where inner `gap` exceeds parent card `padding` (`p-3 gap-8`).
3. **Pillar C — Adversarial Stress Matrix:** `320×568` micro reflow, `375×667` compact mobile, `bp ± 1px` cliffs (`639/640`, `767/768`, `1023/1024`, `1279/1280`), `280px`/`360px` container squeeze inside `1440px` desktop, `667×375` landscape (`100vh` vs `100dvh`), `2560×1440` ultra-wide, `pointer: coarse` / `hover: none` (`< 44×44px` tap targets, hover-only actions, `env(safe-area-inset-*)`), and `200%` (`32px`) root `rem` zoom.

---

## Phase 3: Hybrid Stress-Testing Mechanism

- **Mode 1 — In-App Dev Stress Toolbar (`ResponsiveStressHarness`):** When requested or working in an interactive dev environment, load [./references/dev-stress-harness.md](./references/dev-stress-harness.md) and mount the zero-dependency, dev-gated wrapper providing preset cliff/container pills, live drag-resize readout, **Overflow X-Ray** (`+<delta>px` red outline), and **Gutter & Spacing X-Ray** rails.
- **Mode 2 — Automated Browser Viewport Sweep:** When a local dev server and browser automation/subagent are available, sweep `[320, 375, 639, 640, 767, 768, 1023, 1024, 1279, 1440, 2560]` plus `667×375` landscape using the DOM probe in [./references/stress-matrix.md](./references/stress-matrix.md) and merge live measurements into Phase 4.

---

## Phase 4: Structured Two-Part Report

### Part A — Responsive Findings (`#1..#N`) *(Always Displayed)*

Render a numbered Markdown table covering concrete Container, Spacing (`Axis 1`/`2`/`3`), Cliff-Edge, and Modality defects:

| # | Category | Condition / Width | Container / Element | What Breaks | Root Cause | Severity | Proposed Fix |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Container | `320px – 479px` | `ExampleCard` | Horizontal overflow (`+96px`) | Fixed `w-[416px]` | Critical | `w-full max-w-[416px] min-w-0` |

### Part B — Layouting Suggestions (`L1..LN`) *(Conditional on `layout_suggestions`)*

- **When `layout_suggestions === true`:** Load [./references/layout-suggestions-catalog.md](./references/layout-suggestions-catalog.md) and append a separate table numbered `L1..LN` (`ID | Target Surface | Current Layout Approach | Suggested Layout Architecture | Why It Improves Responsiveness`).
- **When `layout_suggestions === false`:** Do **not** load `./references/layout-suggestions-catalog.md`. Omit Part B completely and print only:
  *`Layouting Suggestions: OFF (say "enable layout suggestions" to include architectural layout proposals L1..LN).`*

---

## Phase 5: Safe Opt-In Fix Protocol & Harness Cleanup

Conclude every audit report with this command legend and wait for developer direction:

| User Command | Agent Action |
| :--- | :--- |
| `"fix 1, 3"` | Apply only tactical fixes `#1` and `#3` from Part A. |
| `"fix containers"` / `"fix spacing"` | Apply all Part A fixes matching the `Container` or `Spacing` category. |
| `"fix critical"` | Apply all `Critical` findings from Part A. |
| `"fix all"` | Apply **all Part A tactical fixes (`#1..#N`) only** — never apply structural `L1..LN` re-layouts uninvited. |
| `"apply L1"` / `"apply L1, L2"` | Implement the selected architectural Layouting Suggestion(s) from Part B. |
| `"fix all + layout suggestions"` | Apply both Part A (`#1..#N`) and Part B (`L1..LN`). |
| `"cleanup"` / `"remove harness"` | Delete temporary `ResponsiveStressHarness`, restore clean imports, and verify zero leftover debug artifacts. |
