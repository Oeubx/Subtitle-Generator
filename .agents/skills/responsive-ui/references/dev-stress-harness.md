# Phase 3 (Mode 1) — In-App Dev Responsive Stress Harness Templates

Load this reference when mounting the interactive **Dev Responsive Stress Toolbar (`ResponsiveStressHarness`)** during **Phase 3**.

## Safety & Teardown Rules

1. **Development-Only Gate:** Every harness MUST short-circuit to a zero-overhead passthrough (`return <>{children}</>` / `if (!kDebugMode) return child;`) in production builds.
2. **Zero External Dependencies:** Never run `npm install` or `flutter pub add` to mount the harness. Keep it in a single temporary dev helper file (e.g., `src/__dev__/ResponsiveStressHarness.tsx` or `lib/__dev__/debug_responsive_harness.dart`).
3. **Clean Teardown (`"cleanup"` / `"remove harness"`):** Delete the temporary file, unwrap the target route/component, remove the import, and verify `git status` / `git diff` has zero leftover debug artifacts.

---

## 1. React / Next.js Template (`ResponsiveStressHarness.tsx`)

Drop into `src/__dev__/ResponsiveStressHarness.tsx` (add `'use client';` at top for Next.js App Router) and wrap the target component or page content:

```tsx
'use client';
import React, { useEffect, useRef, useState } from 'react';

type Preset = {
  label: string;
  width: number | null;
  height: number | null;
  remScale?: number;
};

const PRESETS: Preset[] = [
  { label: 'Natural', width: null, height: null, remScale: 1 },
  { label: '320 Micro', width: 320, height: 568, remScale: 1 },
  { label: '639 Cliff', width: 639, height: 800, remScale: 1 },
  { label: '767 Cliff', width: 767, height: 800, remScale: 1 },
  { label: '1023 Cliff', width: 1023, height: 800, remScale: 1 },
  { label: '300px Container', width: 300, height: null, remScale: 1 },
  { label: '667x375 Landscape', width: 667, height: 375, remScale: 1 },
  { label: '200% Rem', width: null, height: null, remScale: 2 },
];

function getBreakpointLabel(w: number): string {
  if (w < 640) return 'base (<640)';
  if (w < 768) return 'sm (640-767)';
  if (w < 1024) return 'md (768-1023)';
  if (w < 1280) return 'lg (1024-1279)';
  if (w < 1536) return 'xl (1280-1535)';
  return '2xl (1536+)';
}

export function ResponsiveStressHarness({ children }: { children: React.ReactNode }) {
  // Next.js / Webpack / CRA replace process.env.NODE_ENV at build time.
  // (In pure Vite projects without @types/node, swap to: if (!import.meta.env.DEV))
  if (process.env.NODE_ENV !== 'development') {
    return <>{children}</>;
  }
  return <ResponsiveStressHarnessInner>{children}</ResponsiveStressHarnessInner>;
}

function ResponsiveStressHarnessInner({ children }: { children: React.ReactNode }) {
  const frameRef = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState<number | null>(null);
  const [height, setHeight] = useState<number | null>(null);
  const [remScale, setRemScale] = useState<number>(1);
  const [overflowXRay, setOverflowXRay] = useState<boolean>(false);
  const [gutterXRay, setGutterXRay] = useState<boolean>(false);
  const [measuredWidth, setMeasuredWidth] = useState<number>(0);
  const [overflowCount, setOverflowCount] = useState<number>(0);

  useEffect(() => {
    const prevFontSize = document.documentElement.style.fontSize;
    document.documentElement.style.fontSize = remScale === 1 ? prevFontSize : `${remScale * 100}%`;
    return () => {
      document.documentElement.style.fontSize = prevFontSize;
    };
  }, [remScale]);

  useEffect(() => {
    const root = frameRef.current;
    if (!root) return;

    const updateMetrics = () => {
      const rootRect = root.getBoundingClientRect();
      setMeasuredWidth(Math.round(rootRect.width));

      let count = 0;
      const nodes = root.querySelectorAll<HTMLElement>('*');
      nodes.forEach((el) => {
        el.style.removeProperty('outline');
        delete el.dataset.ruiOverflow;
        if (!overflowXRay) return;

        const r = el.getBoundingClientRect();
        const delta = Math.round(Math.max(el.scrollWidth - el.clientWidth, r.right - rootRect.right));
        if (delta > 1 && r.width > 0 && r.height > 0) {
          count += 1;
          el.style.outline = '2px solid #ef4444';
          el.dataset.ruiOverflow = `+${delta}px`;
        }
      });
      setOverflowCount(count);
    };

    updateMetrics();
    const ro = new ResizeObserver(updateMetrics);
    ro.observe(root);
    return () => ro.disconnect();
  }, [width, height, remScale, overflowXRay]);

  const startDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const initialW = frameRef.current ? frameRef.current.getBoundingClientRect().width : 768;

    const onMove = (moveEvent: MouseEvent) => {
      const next = Math.max(260, Math.round(initialW + (moveEvent.clientX - startX) * 2));
      setWidth(next);
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  return (
    <div style={{ minHeight: '100dvh', background: '#0f172a', paddingBottom: '3.5rem' }}>
      <div
        ref={frameRef}
        style={{
          position: 'relative',
          margin: '0 auto',
          width: width ? `${width}px` : '100%',
          height: height ? `${height}px` : 'auto',
          maxWidth: '100%',
          overflowY: height ? 'auto' : 'visible',
          overflowX: 'auto',
          background: '#ffffff',
          containerType: width ? 'inline-size' : undefined,
          boxShadow: width ? '0 0 0 1px #334155, 0 20px 50px rgba(0,0,0,0.45)' : undefined,
        }}
      >
        {children}

        {gutterXRay && (
          <div
            aria-hidden="true"
            style={{
              pointerEvents: 'none',
              position: 'absolute',
              inset: 0,
              zIndex: 9998,
              backgroundImage:
                'linear-gradient(to right, rgba(59,130,246,0.18) 0, rgba(59,130,246,0.18) 16px, transparent 16px, transparent 24px, rgba(16,185,129,0.18) 24px, rgba(16,185,129,0.18) 25px, transparent 25px)',
            }}
          />
        )}

        <div
          onMouseDown={startDrag}
          title="Drag to scrub container width (1px increments)"
          style={{
            position: 'absolute',
            top: 0,
            right: 0,
            bottom: 0,
            width: '10px',
            cursor: 'ew-resize',
            background: width ? 'rgba(99,102,241,0.35)' : 'transparent',
            zIndex: 9999,
          }}
        />
      </div>

      <div
        style={{
          position: 'fixed',
          left: 12,
          right: 12,
          bottom: 10,
          zIndex: 10000,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          gap: '6px',
          padding: '8px 12px',
          borderRadius: '10px',
          background: 'rgba(15, 23, 42, 0.95)',
          border: '1px solid #334155',
          color: '#f8fafc',
          fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
          fontSize: '12px',
        }}
      >
        <strong style={{ color: '#38bdf8', marginRight: 4 }}>responsive-ui</strong>
        <span style={{ padding: '2px 6px', borderRadius: 4, background: '#1e293b' }}>
          {measuredWidth}px · {getBreakpointLabel(measuredWidth)}
        </span>

        {PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            onClick={() => {
              setWidth(p.width);
              setHeight(p.height);
              setRemScale(p.remScale ?? 1);
            }}
            style={{
              padding: '3px 8px',
              borderRadius: 6,
              border: '1px solid #475569',
              background: width === p.width && height === p.height && remScale === (p.remScale ?? 1) ? '#2563eb' : '#1e293b',
              color: '#f8fafc',
              cursor: 'pointer',
              fontSize: '11px',
            }}
          >
            {p.label}
          </button>
        ))}

        <button
          type="button"
          onClick={() => setOverflowXRay((v) => !v)}
          style={{
            padding: '3px 8px',
            borderRadius: 6,
            border: '1px solid #ef4444',
            background: overflowXRay ? '#dc2626' : '#1e293b',
            color: '#fff',
            cursor: 'pointer',
            fontSize: '11px',
          }}
        >
          Overflow X-Ray {overflowXRay ? `ON (${overflowCount})` : 'OFF'}
        </button>

        <button
          type="button"
          onClick={() => setGutterXRay((v) => !v)}
          style={{
            padding: '3px 8px',
            borderRadius: 6,
            border: '1px solid #3b82f6',
            background: gutterXRay ? '#2563eb' : '#1e293b',
            color: '#fff',
            cursor: 'pointer',
            fontSize: '11px',
          }}
        >
          Gutter X-Ray {gutterXRay ? 'ON' : 'OFF'}
        </button>
      </div>
    </div>
  );
}
```

---

## 2. Vue 3 / Svelte / Vanilla HTML Drop-In Overlay (`responsive-stress-harness.html`)

For **Vue 3 / Nuxt**, **Svelte / SvelteKit**, or **Vanilla HTML/CSS** projects, inject this zero-dependency script in development mode (`if (import.meta.env.DEV)` or before `</body>` locally). It mounts a non-intrusive floating toolbar that resizes `document.body` (with `container-type: inline-size`) and runs live Overflow + Gutter X-Ray scans:

```html
<script>
(() => {
  if (window.__RESPONSIVE_UI_HARNESS__) return;
  window.__RESPONSIVE_UI_HARNESS__ = true;

  const presets = [
    { label: 'Natural', w: null, rem: 1 },
    { label: '320 Micro', w: 320, rem: 1 },
    { label: '639 Cliff', w: 639, rem: 1 },
    { label: '767 Cliff', w: 767, rem: 1 },
    { label: '1023 Cliff', w: 1023, rem: 1 },
    { label: '300px Container', w: 300, rem: 1 },
    { label: '200% Rem', w: null, rem: 2 }
  ];

  let xrayOverflow = false;
  let xrayGutter = false;

  const bar = document.createElement('div');
  bar.id = '__rui-toolbar';
  bar.style.cssText =
    'position:fixed;left:12px;right:12px;bottom:10px;z-index:2147483647;display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:8px 12px;border-radius:10px;background:rgba(15,23,42,0.95);border:1px solid #334155;color:#f8fafc;font:12px ui-monospace,monospace;';

  const readout = document.createElement('span');
  readout.style.cssText = 'padding:2px 6px;border-radius:4px;background:#1e293b;color:#38bdf8;';
  bar.appendChild(readout);

  const rail = document.createElement('div');
  rail.id = '__rui-gutter-rail';
  rail.style.cssText =
    'display:none;pointer-events:none;position:fixed;inset:0;z-index:2147483646;border-left:16px solid rgba(59,130,246,0.18);border-right:16px solid rgba(59,130,246,0.18);';
  document.body.appendChild(rail);

  function scan() {
    const boundRight = document.body.getBoundingClientRect().right;
    const w = Math.round(document.body.getBoundingClientRect().width);
    let count = 0;
    document.querySelectorAll('body *').forEach((el) => {
      if (bar.contains(el) || el === bar || el === rail) return;
      el.style.removeProperty('outline');
      if (!xrayOverflow) return;
      const r = el.getBoundingClientRect();
      const delta = Math.round(Math.max(el.scrollWidth - el.clientWidth, r.right - boundRight));
      if (delta > 1 && r.width > 0 && r.height > 0) {
        count += 1;
        el.style.outline = '2px solid #ef4444';
      }
    });
    readout.textContent = 'responsive-ui | ' + w + 'px' + (xrayOverflow ? ' | overflows: ' + count : '');
  }

  presets.forEach((p) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = p.label;
    btn.style.cssText =
      'padding:3px 8px;border-radius:6px;border:1px solid #475569;background:#1e293b;color:#f8fafc;cursor:pointer;font-size:11px;';
    btn.onclick = () => {
      document.body.style.maxWidth = p.w ? p.w + 'px' : '';
      document.body.style.margin = p.w ? '0 auto' : '';
      document.body.style.containerType = p.w ? 'inline-size' : '';
      document.documentElement.style.fontSize = p.rem === 1 ? '' : p.rem * 100 + '%';
      scan();
    };
    bar.appendChild(btn);
  });

  const ovBtn = document.createElement('button');
  ovBtn.type = 'button';
  ovBtn.textContent = 'Overflow X-Ray';
  ovBtn.style.cssText =
    'padding:3px 8px;border-radius:6px;border:1px solid #ef4444;background:#1e293b;color:#fff;cursor:pointer;font-size:11px;';
  ovBtn.onclick = () => {
    xrayOverflow = !xrayOverflow;
    ovBtn.style.background = xrayOverflow ? '#dc2626' : '#1e293b';
    scan();
  };
  bar.appendChild(ovBtn);

  const gtBtn = document.createElement('button');
  gtBtn.type = 'button';
  gtBtn.textContent = 'Gutter X-Ray';
  gtBtn.style.cssText =
    'padding:3px 8px;border-radius:6px;border:1px solid #3b82f6;background:#1e293b;color:#fff;cursor:pointer;font-size:11px;';
  gtBtn.onclick = () => {
    xrayGutter = !xrayGutter;
    gtBtn.style.background = xrayGutter ? '#2563eb' : '#1e293b';
    rail.style.display = xrayGutter ? 'block' : 'none';
  };
  bar.appendChild(gtBtn);

  document.body.appendChild(bar);
  window.addEventListener('resize', scan);
  scan();
})();
</script>
```

---

## 3. Flutter Template (`lib/__dev__/debug_responsive_harness.dart`)

Wrap any target `Scaffold` or widget in debug builds to test `320px` micro mobile, `599px` / `839px` Material 3 adaptive cliff edges, `300px` split-pane containers, `667×375` landscape, and `200%` accessibility `TextScaler`:

```dart
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

class DebugResponsiveHarness extends StatefulWidget {
  final Widget child;
  const DebugResponsiveHarness({super.key, required this.child});

  @override
  State<DebugResponsiveHarness> createState() => _DebugResponsiveHarnessState();
}

class _DebugResponsiveHarnessState extends State<DebugResponsiveHarness> {
  double? _forcedWidth;
  double? _forcedHeight;
  double _textScale = 1.0;
  bool _showGutterRails = false;

  void _applyPreset({double? w, double? h, double scale = 1.0}) {
    setState(() {
      _forcedWidth = w;
      _forcedHeight = h;
      _textScale = scale;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (!kDebugMode) return widget.child;

    final mq = MediaQuery.of(context);
    final effectiveWidth = _forcedWidth ?? mq.size.width;
    final effectiveHeight = _forcedHeight ?? mq.size.height;

    return Scaffold(
      backgroundColor: const Color(0xFF0F172A),
      body: Column(
        children: [
          Expanded(
            child: Center(
              child: SizedBox(
                width: effectiveWidth,
                height: effectiveHeight,
                child: MediaQuery(
                  data: mq.copyWith(
                    size: Size(effectiveWidth, effectiveHeight),
                    textScaler: TextScaler.linear(_textScale),
                  ),
                  child: Stack(
                    children: [
                      widget.child,
                      if (_showGutterRails)
                        Positioned.fill(
                          child: IgnorePointer(
                            child: DecoratedBox(
                              decoration: const BoxDecoration(
                                border: Border.symmetric(
                                  vertical: BorderSide(
                                    color: Color(0x443B82F6),
                                    width: 16,
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ),
          ),
          Material(
            color: const Color(0xFF1E293B),
            child: SafeArea(
              top: false,
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                child: Row(
                  children: [
                    Text(
                      'responsive-ui ${effectiveWidth.round()}x${effectiveHeight.round()} ',
                      style: const TextStyle(color: Color(0xFF38BDF8), fontSize: 12),
                    ),
                    _chip('Natural', () => _applyPreset()),
                    _chip('320 Micro', () => _applyPreset(w: 320, h: 568)),
                    _chip('599 Cliff', () => _applyPreset(w: 599, h: 800)),
                    _chip('839 Cliff', () => _applyPreset(w: 839, h: 800)),
                    _chip('300 Pane', () => _applyPreset(w: 300)),
                    _chip('667x375', () => _applyPreset(w: 667, h: 375)),
                    _chip('200% Text', () => _applyPreset(w: _forcedWidth, h: _forcedHeight, scale: 2.0)),
                    _chip(
                      _showGutterRails ? 'Gutter ON' : 'Gutter OFF',
                      () => setState(() => _showGutterRails = !_showGutterRails),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _chip(String label, VoidCallback onTap) {
    return Padding(
      padding: const EdgeInsets.only(left: 6),
      child: ActionChip(
        label: Text(label, style: const TextStyle(fontSize: 11)),
        onPressed: onTap,
      ),
    );
  }
}
```
