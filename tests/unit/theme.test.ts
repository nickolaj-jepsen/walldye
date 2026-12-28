import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import fireproofTheme from '@fireproofed/design/theme.json';
import { describe, expect, it } from 'vitest';
import {
  contrast,
  distance,
  isLight,
  normalizeSeed,
  normalizeSeeds,
  PRESETS,
  parseToken,
  presetOf,
  regimeOf,
  roundHalfEven,
  type Seeds,
  siteTheme,
  tokenOf,
} from '../../src/lib/theme';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const FIXTURES = `${ROOT}src/lib/__fixtures__/`;

/** Deterministic PRNG (mulberry32) so the random triples are the same on every run. */
function rng(seed: number): () => number {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function randomSeeds(count: number, seed = 20260927): Seeds[] {
  const next = rng(seed);
  const hex = () =>
    `#${Math.floor(next() * 0x1000000)
      .toString(16)
      .padStart(6, '0')
      .toUpperCase()}`;
  return Array.from({ length: count }, () =>
    normalizeSeeds({ bg: hex(), fg: hex(), accent: hex() }),
  );
}

describe('number helpers', () => {
  it('rounds half to even like Python', () => {
    expect([0.5, 1.5, 2.5, 66.5, -0.5, -1.5, 2.4999, 2.5001].map(roundHalfEven)).toEqual([
      0, 2, 2, 66, 0, -2, 2, 3,
    ]);
  });

  it('measures OKLab distance: 0 for equal colors, 1 from black to white, symmetric', () => {
    expect(distance('#CF6A4C', '#cf6a4c')).toBe(0);
    expect(distance('#000000', '#FFFFFF')).toBeCloseTo(1, 6);
    expect(distance('#191724', '#EBBCBA')).toBeCloseTo(distance('#EBBCBA', '#191724'), 12);
    // Close enough for the picker's warning.
    expect(distance('#EBBCBA', '#E0DEF4')).toBeLessThan(0.1);
  });

  it('treats equal luminance as dark', () => {
    expect(isLight('#808080', '#808080')).toBe(false);
    expect(isLight('#787878', '#777777')).toBe(true);
    expect(isLight('#777777', '#787878')).toBe(false);
  });
});

describe('theme tokens (e)', () => {
  const fixture = JSON.parse(readFileSync(`${FIXTURES}theme-tokens.json`, 'utf8')) as {
    valid: { spec: string | null; seeds: Seeds; token: string; cli_only: boolean }[];
    invalid: string[];
  };

  it.each(fixture.valid)('valid $spec', ({ spec, seeds, token, cli_only }) => {
    if (cli_only) {
      expect(parseToken(spec)).toBeNull();
    } else {
      expect(parseToken(spec)).toEqual(seeds);
    }
    expect(tokenOf(seeds)).toBe(token);
  });

  it.each(fixture.invalid)('invalid %s', (spec) => {
    expect(parseToken(spec)).toBeNull();
  });

  it('canonicalizes to the preset name or lowercase hex', () => {
    expect(tokenOf(normalizeSeeds({ bg: '1c1b1a', fg: '#DAD8CE', accent: 'cf6a4c' }))).toBe(
      'fireproof',
    );
    expect(tokenOf(normalizeSeeds({ bg: '#fff', fg: '#000', accent: '#F80' }))).toBe(
      'ffffff-000000-ff8800',
    );
    expect(presetOf(normalizeSeeds({ bg: '#2e3440', fg: '#eceff4', accent: '#88c0d0' }))).toBe(
      'nord',
    );
    expect(
      presetOf(normalizeSeeds({ bg: '#2e3441', fg: '#eceff4', accent: '#88c0d0' })),
    ).toBeNull();
    expect(normalizeSeed(' #aBc ')).toBe('#AABBCC');
    expect(normalizeSeed('#abcd')).toBeNull();
    expect(() => normalizeSeeds({ bg: 'nope', fg: '#000', accent: '#000' })).toThrow(/bg/);
  });

  it('never resolves a name inherited from Object.prototype', () => {
    expect(parseToken('constructor')).toBeNull();
    expect(parseToken('__proto__')).toBeNull();
  });
});

describe('siteTheme', () => {
  it('keeps the raw seeds and says which of the two themes it is', () => {
    const { theme, vars } = siteTheme(PRESETS['solarized-light']);
    expect(theme).toBe('light');
    expect(vars['--seed-bg']).toBe('#FDF6E3');
    expect(vars['--seed-fg']).toBe('#586E75');
    expect(vars['--seed-accent']).toBe('#CB4B16');
  });

  it('is Fireproof itself in fireproof', () => {
    const { theme, vars } = siteTheme(PRESETS.fireproof);
    expect(theme).toBe('dark');
    for (const [role, value] of Object.entries(fireproofTheme.dark.roles))
      expect(vars[`--fp-${role.replace(/[A-Z\d]/g, (c) => `-${c.toLowerCase()}`)}`]).toBe(
        `#${value}`,
      );
  });

  it('agrees with the wallpapers on what a light theme is', () => {
    for (const seeds of [...Object.values(PRESETS), ...randomSeeds(500)])
      expect(siteTheme(seeds).theme).toBe(regimeOf(seeds));
  });

  it('keeps text, links and controls readable in every theme', () => {
    const failures: string[] = [];
    for (const seeds of [...Object.values(PRESETS), ...randomSeeds(500)]) {
      const { vars } = siteTheme(seeds);
      for (const [role, min] of [
        ['text', 4.5],
        ['text-soft', 4.5],
        ['text-quiet', 4.5],
        ['accent-ink', 4.5],
        ['rule-control', 3],
        ['focus', 3],
      ] as const) {
        const got = vars[`--fp-${role}`];
        if (contrast(got, vars['--fp-bg']) < min) failures.push(`${tokenOf(seeds)} ${role} ${got}`);
      }
    }
    expect(failures).toEqual([]);
  });
});
