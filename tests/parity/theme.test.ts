import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { isLight, PRESETS, type Seeds } from '../../src/lib/theme';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));

/** What the site needs of each entry; the tokens in it are Python's alone. */
interface Entry {
  seeds: Seeds;
  light: boolean;
}

describe('themes.json from regen.py', () => {
  const fixture = JSON.parse(readFileSync(`${ROOT}tests/fixtures/themes.json`, 'utf8')) as {
    presets: Record<string, Entry>;
    random: Record<'dark' | 'light', Entry[]>;
    edges: Entry[];
  };

  it('has the presets of the site, in its order', () => {
    expect(Object.keys(PRESETS)).toEqual(Object.keys(fixture.presets));
    for (const [name, { seeds }] of Object.entries(fixture.presets))
      expect(PRESETS[name]).toEqual(seeds);
  });

  it('agrees on which themes are light', () => {
    const { presets, random, edges } = fixture;
    expect(random.dark.length).toBeGreaterThanOrEqual(20);
    expect(random.light.length).toBeGreaterThanOrEqual(20);
    for (const { seeds, light } of [
      ...Object.values(presets),
      ...random.dark,
      ...random.light,
      ...edges,
    ])
      expect(isLight(seeds.bg, seeds.fg)).toBe(light);
  });
});
