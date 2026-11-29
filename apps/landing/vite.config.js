import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import fs from 'node:fs';
import path from 'node:path';

/*
  لندینگ صفحهٔ ریشهٔ دامنه است. نه manifest دارد نه service worker تا
  مرورگر برای همان صفحهٔ معرفی «نصب» پیشنهاد ندهد. داراییها (فونت و
  آیکون) از shared-assets/ ریشهٔ ریپو میآیند تا با بکاند و PDF/shared
  یک منبع داشته باشند.
*/
function sharedAssets() {
  return {
    name: 'humsyar-landing-shared-assets',
    apply: 'build',
    closeBundle() {
      const root = process.cwd();
      const to = path.resolve(root, 'dist');
      if (!fs.existsSync(to)) return;
      const shared = path.resolve(root, '..', '..', 'shared-assets');
      for (const dir of ['fonts', 'icons']) {
        const from = path.join(shared, dir);
        if (fs.existsSync(from)) {
          fs.cpSync(from, path.join(to, dir), { recursive: true, force: true });
        }
      }
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    base: '/',
    plugins: [react(), sharedAssets()],
    publicDir: false,
    server: {
      host: true,
      port: 5174,
      proxy: {
        '/api': {
          target: env.VITE_DEV_API_PROXY || 'http://localhost:8000',
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: env.VITE_OUT_DIR || 'dist',
      emptyOutDir: true,
      sourcemap: false,
      // پوشهٔ دارایی لندینگ نام اختصاصی دارد تا با /assets/ سایر اپها
      // روی ریشهٔ دامنه اشتباه گرفته نشود.
      assetsDir: 'landing-assets',
    },
  };
});
