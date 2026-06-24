import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // 加载环境变量
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [vue()],

    resolve: {
      alias: {
        '@': path.resolve(__dirname, 'src'),
      },
    },

    server: {
      port: 3000,
      proxy: {
        '/api': {
          target: env.VITE_API_BASE || 'http://localhost:8000',
          changeOrigin: true,
        },
      },
    },

    build: {
      // 生产环境优化
      minify: mode === 'production' ? 'esbuild' : false,
      sourcemap: mode !== 'production',
      cssCodeSplit: true,
      rollupOptions: {
        output: {
          // 手动分包，减小首屏加载体积
          manualChunks: {
            'vendor-vue': ['vue', 'vue-router', 'pinia'],
            'vendor-element': ['element-plus', '@element-plus/icons-vue'],
            'vendor-markdown': ['markdown-it'],
          },
        },
      },
      // 生产环境移除 console/debugger
      esbuild: {
        drop: mode === 'production' ? ['console', 'debugger'] : [],
      },
    },

    css: {
      preprocessorOptions: {
        scss: {
          // 可以在此注入全局 SCSS 变量
          additionalData: '',
        },
      },
    },
  }
})
