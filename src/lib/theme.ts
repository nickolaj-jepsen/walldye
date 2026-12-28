/**
 * Theme model: three seeds (bg, fg, accent) name a theme, as in walldye/_theme.py. The wallpapers' own colors are
 * blends of them (recolor.ts), and the site takes its colors from them through Fireproof's themeFrom() (siteTheme).
 * Pure functions, no DOM.
 *
 * Colors are `#RRGGBB` strings; every function returns uppercase hex like the Python side.
 */

import { themeFrom } from '@fireproofed/design/theme-from';

declare const canonical: unique symbol;
/** An uppercase `#RRGGBB` color; only normalizeSeed() and rgbToHex() make one. */
export type Hex = string & { readonly [canonical]: true };
export type Seed = 'bg' | 'fg' | 'accent';
/** Seeds as normalizeSeeds() and parseToken() return them, so nothing downstream normalizes again. */
export type Seeds = Record<Seed, Hex>;
/** Seeds as typed or stored: any form normalizeSeed() accepts. */
export type RawSeeds = Record<Seed, string>;
export type Regime = 'dark' | 'light';

export const SEEDS: readonly Seed[] = ['bg', 'fg', 'accent'];
/** A seed as an unanchored regex source, fit for an HTML `pattern`: 3 or 6 hex digits, optional `#`, any case. */
export const SEED_PATTERN = '#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})';
const SEED_RE = new RegExp(`^${SEED_PATTERN}$`);

/** `c` (3 or 6 hex digits, optional `#`, any case, surrounding whitespace ignored) as uppercase #RRGGBB, or null. */
export function normalizeSeed(c: string): Hex | null {
  const m = SEED_RE.exec(c.trim());
  if (!m) return null;
  const h = m[1];
  return `#${(h.length === 6 ? h : h.replace(/./g, '$&$&')).toUpperCase()}` as Hex;
}

/** `seeds` with each seed normalized; throws naming the first invalid one. */
export function normalizeSeeds(seeds: RawSeeds): Seeds {
  const out = {} as Seeds;
  for (const k of SEEDS) {
    const v = normalizeSeed(seeds[k]);
    if (v === null) throw new Error(`bad ${k} color ${JSON.stringify(seeds[k])}`);
    out[k] = v;
  }
  return out;
}

/** Every preset as `bg-fg-accent`, the site's token form, in walldye.tools.themes.PRESETS order. */
const PRESET_SEEDS: Readonly<Record<string, string>> = {
  fireproof: '1C1B1A-DAD8CE-CF6A4C',
  'flexoki-light': 'FFFCF0-100F0F-BC5215',
  'ayu-dark': '0B0E14-BFBDB6-E6B450',
  'ayu-light': 'FCFCFC-5C6166-FA8D3E',
  'catppuccin-mocha': '1E1E2E-CDD6F4-CBA6F7',
  'catppuccin-latte': 'EFF1F5-4C4F69-8839EF',
  dracula: '282A36-F8F8F2-FF79C6',
  'everforest-dark': '2D353B-D3C6AA-E69875',
  'everforest-light': 'FDF6E3-5C6A72-F57D26',
  'gruvbox-dark': '282828-EBDBB2-FE8019',
  'gruvbox-light': 'FBF1C7-3C3836-AF3A03',
  nord: '2E3440-ECEFF4-88C0D0',
  'rose-pine': '191724-E0DEF4-EB6F92',
  'rose-pine-dawn': 'FAF4ED-575279-B4637A',
  'solarized-dark': '002B36-93A1A1-CB4B16',
  'solarized-light': 'FDF6E3-586E75-CB4B16',
  'tokyo-night': '1A1B26-C0CAF5-7AA2F7',
  'tokyo-night-day': 'E1E2E7-3760BF-9854F1',
};

/** Preset seeds in walldye.tools.themes.PRESETS order (the picker's order; the first match names a theme). */
export const PRESETS: Readonly<Record<string, Readonly<Seeds>>> = Object.fromEntries(
  Object.entries(PRESET_SEEDS).map(([name, token]) => {
    const [bg, fg, accent] = token.split('-');
    return [name, normalizeSeeds({ bg, fg, accent })];
  }),
);
export const DEFAULT_THEME = 'fireproof';

/** Python's round(): nearest integer, ties to even. */
export function roundHalfEven(x: number): number {
  const f = Math.floor(x);
  const d = x - f;
  if (d > 0.5) return f + 1;
  if (d < 0.5) return f;
  return f % 2 === 0 ? f : f + 1;
}

/** [r, g, b] of a 3- or 6-digit hex color, leading `#`s optional. */
export function hexToRgb(c: string): [number, number, number] {
  let h = c.replace(/^#+/, '');
  if (h.length === 3) h = h.replace(/./g, '$&$&');
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

/** Uppercase #RRGGBB; channels are rounded half to even, then clamped to 0..255. */
export function rgbToHex(r: number, g: number, b: number): Hex {
  let out = '#';
  for (const v of [r, g, b]) {
    const channel = Math.max(0, Math.min(255, roundHalfEven(v)));
    out += channel.toString(16).padStart(2, '0');
  }
  return out.toUpperCase() as Hex;
}

function lin(v: number): number {
  v /= 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

/** WCAG relative luminance of a hex color, 0..1. */
export function luminance(c: string): number {
  const [r, g, b] = hexToRgb(c);
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

/** WCAG contrast ratio of two colors, 1..21. */
export function contrast(a: string, b: string): number {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/** OKLab [L, a, b] of a hex color (Björn Ottosson's matrices). */
function oklab(c: string): [number, number, number] {
  const [r, g, b] = hexToRgb(c).map(lin);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

/** How different two colors look: Euclidean distance in OKLab, 0 for equal colors, 1 for black to white. */
export function distance(a: string, b: string): number {
  const [la, aa, ba] = oklab(a);
  const [lb, ab, bb] = oklab(b);
  return Math.hypot(la - lb, aa - ab, ba - bb);
}

/** True for the light regime: bg strictly brighter than fg (equal luminance is dark). */
export function isLight(bg: string, fg: string): boolean {
  return luminance(bg) > luminance(fg);
}

function sameSeeds(a: Seeds, b: Seeds): boolean {
  return a.bg === b.bg && a.fg === b.fg && a.accent === b.accent;
}

/** Whether `seeds` are fireproof's, the colors every template is drawn in. */
export function isFireproof(seeds: Seeds): boolean {
  return sameSeeds(seeds, PRESETS.fireproof);
}

/**
 * Seeds (uppercase #RRGGBB) for a site theme token, or null when `spec` is not one.
 *
 * The site grammar is a preset name (exact case) or `bg-fg-accent`, each seed 3 or 6 hex digits
 * with an optional `#`, any case; whitespace around the token and around each seed is ignored.
 * The CLI-only forms (`bg,fg,accent`, `bg=..,fg=..,accent=..`, empty for the default) are rejected.
 */
export function parseToken(spec: string | null | undefined): Seeds | null {
  if (typeof spec !== 'string') return null;
  const s = spec.trim();
  if (Object.hasOwn(PRESETS, s)) return { ...PRESETS[s] };
  const parts = s.split('-');
  if (parts.length !== 3) return null;
  const [bg, fg, accent] = parts.map(normalizeSeed);
  return bg && fg && accent ? { bg, fg, accent } : null;
}

/** The preset whose seeds equal `seeds`, or null. */
export function presetOf(seeds: Seeds): string | null {
  for (const name in PRESETS) if (sameSeeds(seeds, PRESETS[name])) return name;
  return null;
}

/** Canonical token for `seeds`: the preset name when they equal a preset's, else lowercase `bg-fg-accent` without `#`. */
export function tokenOf(seeds: Seeds): string {
  return presetOf(seeds) ?? SEEDS.map((k) => seeds[k].slice(1).toLowerCase()).join('-');
}

export function regimeOf(seeds: Seeds): Regime {
  return isLight(seeds.bg, seeds.fg) ? 'light' : 'dark';
}

/**
 * Every color property the site's CSS reads, for `seeds`: the raw seeds, for wallpapers, plate grounds and
 * swatches, and Fireproof's color roles, which stay readable whatever the seeds are. `contrast: 'more'` is for a
 * visitor whose system asks for it.
 */
export function siteTheme(
  seeds: Seeds,
  contrast?: 'more',
): { theme: Regime; vars: Record<string, string> } {
  const { bg, fg, accent } = seeds;
  const { theme, vars } = themeFrom({ bg, text: fg, accent }, { contrast });
  return { theme, vars: { '--seed-bg': bg, '--seed-fg': fg, '--seed-accent': accent, ...vars } };
}
