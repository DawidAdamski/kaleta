import { join } from 'node:path';
import { quasar, transformAssetUrls } from '@quasar/vite-plugin';
import vue from '@vitejs/plugin-vue';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  // kaleta.spa serves /spa/assets; the pages themselves keep their own paths.
  base: '/spa/',
  plugins: [vue({ template: { transformAssetUrls } }), quasar()],
  build: {
    // Inside the Python package, so that the app and its wheel find it (kaleta.spa.BUILD_DIR).
    outDir: join(import.meta.dirname, '../src/kaleta/web_dist'),
    emptyOutDir: true,
    // The policy of an SPA page allows no data: fonts, styles or scripts.
    assetsInlineLimit: 0,
    license: { fileName: 'licenses.md' },
  },
  test: {
    environment: 'happy-dom',
    include: ['tests/**/*.test.ts'],
    setupFiles: ['tests/setup.ts'],
    restoreMocks: true,
    unstubGlobals: true,
    // Quasar's Node build renders on a server; these tests need the browser's.
    server: { deps: { inline: ['quasar'] } },
  },
});
