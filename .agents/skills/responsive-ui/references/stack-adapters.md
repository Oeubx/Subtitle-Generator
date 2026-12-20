# Stack Adapters (`target_stack_scope` Idioms)

During **Phase 2** and **Phase 5**, read **only** the section below matching the resolved `target_stack_scope` (plus the manifest auto-detection table when `selected === "auto-detect"`).

---

## 0. `auto-detect` — Workspace Manifest Mapping Rules

| Workspace Signal / Manifest | Resolved Stack Scope |
| :--- | :--- |
| `pubspec.yaml` containing `flutter:` | `flutter` |
| `package.json` containing `react-native` or `expo` (`app.json`) | `react-native` |
| `package.json` containing `react` / `next` + (`tailwindcss` or `@tailwindcss/*` or `@theme` in CSS) | `web-tailwind-react` |
| `package.json` containing `vue` / `nuxt` / `svelte` / `@sveltejs/kit` | `web-vue-svelte` |
| `.html`, `.css`, `.scss`, `.module.css` without Tailwind or Vue/Svelte/React | `web-vanilla-css` |
| Mixed monorepo or unrecognized web stack | `web-all` |

---

## 1. `web-tailwind-react` — React / Next.js + Tailwind CSS (v3 & v4)

### Audit Traps to Flag
- `space-x-*` on `flex-col sm:flex-row` stacks (causes `0px` vertical gap + left indent when stacked on mobile).
- `h-screen` (`100vh`) on root shells, sidebars, or drawers instead of `min-h-dvh` / `h-dvh`.
- Flex children using `truncate` or `line-clamp-*` whose parent flex wrapper lacks `min-w-0`.
- Reusable components inside `<aside>` / sidebar layouts using `lg:grid-cols-3` instead of `@container` (`@lg:grid-cols-3` or intrinsic `grid-cols-[repeat(auto-fit,minmax(min(100%,16rem),1fr))]`).
- Icon-only `<button>` elements using `p-1` / `h-7 w-7` (`28px` < `44px` mobile touch threshold) or `opacity-0 group-hover:opacity-100` without `max-md:opacity-100` / `[@media(hover:none)]:opacity-100`.

### Preferred Fix Idioms
- **Fluid bounded width:** `w-full max-w-md min-w-0`
- **Two-axis responsive stack:** `flex flex-col sm:flex-row items-stretch sm:items-center gap-3`
- **Container query region:** `@container` (or `@container/panel`) on parent wrapper + `@md:grid-cols-2 @xl:grid-cols-3`
- **Dynamic viewport & safe area:** `min-h-dvh pb-[max(1rem,env(safe-area-inset-bottom))]`
- **Accessible touch target:** `inline-flex min-h-11 min-w-11 items-center justify-center` (or `size-11` in Tailwind v3.4+/v4)

---

## 2. `web-vue-svelte` — Vue / Nuxt / Svelte / SvelteKit

### Audit Traps to Flag
- Scoped component root nodes assuming full viewport width (`@media (min-width: 1024px)`) while slotted into dashboard `<slot />` side panes.
- Dynamic class bindings toggling horizontal padding unevenly across conditional `v-if` / `{#if}` banners and main content blocks (**Axis 1** gutter mismatch).
- Client-only `window.innerWidth` resize listeners causing SSR hydration layout shifts in Nuxt / SvelteKit where pure CSS `@container`, Flexbox `flex-wrap`, or CSS Grid `auto-fit` solves the layout deterministically without JS.

### Preferred Fix Idioms
- **Scoped CSS container queries:** Declare `container-type: inline-size;` on layout slot wrappers in `<style scoped>` (Vue) or component `<style>` (Svelte) so slotted children can query `@container (min-width: 36rem)`.
- **Consistent layout primitives:** Centralize horizontal gutters (`padding-inline: clamp(1rem, 3vw, 2rem)`) in shared Nuxt layouts (`layouts/default.vue`) or SvelteKit `+layout.svelte` shells rather than repeating per-page magic padding.

---

## 3. `web-vanilla-css` — HTML / CSS Modules / Sass / Modern CSS

### Audit Traps to Flag
- Fixed `width` / `height` declarations (`width: 540px; height: 42px;`) without `max-width: 100%` or `min-height`.
- Float/legacy directional margins (`margin-left: 16px` on wrapped flex items) instead of `gap`.
- Physical box properties (`padding-left`, `margin-right`) breaking RTL or uneven asymmetric card gutters where logical properties (`padding-inline`, `padding-block`, `inset-inline`) prevent bugs.

### Preferred Fix Idioms
- **Fluid container shell:** `width: min(100% - 2rem, 80rem); margin-inline: auto;`
- **Intrinsic grid:** `display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: clamp(1rem, 2vw, 1.5rem);`
- **Container queries:** `container: card-zone / inline-size;` + `@container card-zone (min-width: 420px) { ... }`
- **Coarse pointer & no-hover fallback:** `@media (hover: none), (pointer: coarse) { .row-actions { opacity: 1; min-height: 44px; } }`
- **Viewport height resilience:** `min-height: 100vh; min-height: 100dvh;`

---

## 4. `web-all` — Cross-Framework General Web UI

Apply the combined browser rules across HTML/CSS and utility frameworks:
1. Match whatever styling layer each touched file already uses (Tailwind utilities stay Tailwind; CSS Modules stay CSS Modules; styled-components/Emotion stay CSS-in-JS).
2. Enforce `box-sizing: border-box`, `min-width: 0` on flex/grid children, `flex-shrink: 0` on fixed icons/media, `gap` over directional sibling margins, `100dvh` over `100vh`, `@container` inside multi-pane shells, `>= 44×44px` coarse-pointer targets, and `rem`-safe heights that survive `200%` root font scaling.

---

## 5. `flutter` — Flutter Adaptive & Responsive Widgets

### Audit Traps to Flag
- **RenderFlex Overflow Traps:** `Row` children containing `Text`, `TextField`, or chips without `Expanded` / `Flexible`, or `Column` inside small landscape viewports (`667×375` / keyboard open) without `SingleChildScrollView` / `CustomScrollView`.
- **Viewport vs. Parent Constraint Trap:** Widget branches on `MediaQuery.sizeOf(context).width >= 1024` while placed inside a `NavigationRail` + Master-Detail `320px` secondary pane instead of reading local `LayoutBuilder` `constraints.maxWidth`.
- **Axis 1/2/3 Spacing Mismatches:** Sibling slivers or column sections mixing `EdgeInsets.symmetric(horizontal: 24)` and `EdgeInsets.symmetric(horizontal: 12)`, or hardcoded `SizedBox(height: 19)` off-grid spacers.
- **Text Scaling & Safe Area:** Fixed `SizedBox(height: 40, child: ElevatedButton(...))` clipping labels when `MediaQuery.textScalerOf(context)` scales to `2.0x`, or bottom action bars missing `SafeArea`.

### Preferred Fix Idioms
- Use `LayoutBuilder` (local `constraints.maxWidth`) for component-level responsiveness and `MediaQuery.sizeOf(context)` only for top-level window navigation chrome (`BottomNavigationBar` -> `NavigationRail` -> `NavigationDrawer`).
- Replace overflowing horizontal chip/button `Row` widgets with `Wrap(spacing: 8, runSpacing: 8, ...)` or `Flexible` children.
- Use `ConstrainedBox(constraints: const BoxConstraints(maxWidth: 1200, minHeight: 48))` instead of rigid `width` / `height`.
- Use `SliverGridDelegateWithMaxCrossAxisExtent` for intrinsic multi-column card grids.

---

## 6. `react-native` — React Native / Expo Adaptive Layouts

### Audit Traps to Flag
- Snapshot `Dimensions.get('window')` evaluated once at module load time (fails on foldable unfold, iPad Split View / Stage Manager resize, and portrait-to-landscape rotation) instead of reactive `useWindowDimensions()`.
- `flexDirection: 'row'` containers with text labels lacking `flexShrink: 1` (causing text to push trailing buttons off the right edge on `320pt` / `375pt` screens).
- Missing `SafeAreaView` / `useSafeAreaInsets()` from `react-native-safe-area-context` on top headers and bottom CTA bars, or forms missing `KeyboardAvoidingView` + `ScrollView` in short landscape.
- Unmatched `paddingHorizontal` across stacked screen sections (**Axis 1**) or small icon `Pressable` controls lacking `minWidth: 44, minHeight: 44` or `hitSlop={10}`.

### Preferred Fix Idioms
- Derive adaptive breakpoints reactively inside components via `const { width, height } = useWindowDimensions();`.
- Pair `flex: 1, flexShrink: 1` (or `minWidth: 0`) on text wrappers inside `flexDirection: 'row'` rows with `flexWrap: 'wrap'` and native Flexbox `gap` (`rowGap` / `columnGap`).
- Cap tablet/desktop web container stretch with `width: '100%', maxWidth: 1024, alignSelf: 'center'`.
- Guarantee touch reachability with `hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}` or `minHeight: 44, minWidth: 44`.
