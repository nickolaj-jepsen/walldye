// @ts-check
import { rmSync } from 'node:fs';
import sitemap from '@astrojs/sitemap';
import { defineConfig } from 'astro/config';

/**
 * Empties `<outDir>/t/` before a build. Astro 7.3's emptyDir skips any top-level entry named ".", "g", "i"
 * or "t" (it passes `new Set(".git")`), so stale templates and slots would otherwise ship with the next build.
 * @returns {import('astro').AstroIntegration}
 */
function cleanTemplates() {
  /** @type {URL | undefined} */
  let outDir;
  return {
    name: 'walldye:clean-templates',
    hooks: {
      'astro:config:done': ({ config }) => {
        outDir = config.outDir;
      },
      'astro:build:start': () => {
        if (outDir) rmSync(new URL('t/', outDir), { recursive: true, force: true });
      },
    },
  };
}

// https://docs.astro.build/en/reference/configuration-reference/
export default defineConfig({
  site: process.env.SITE_URL || 'https://walldye.com',
  build: { format: 'file' },
  trailingSlash: 'never',
  integrations: [cleanTemplates(), sitemap()],
  devToolbar: { enabled: false },
  vite: {
    // The export rasterizer runs in a module Worker that imports resvg-wasm.
    worker: { format: 'es' },
  },
});
