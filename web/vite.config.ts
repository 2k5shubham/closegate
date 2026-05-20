import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';
import tailwindcss from '@tailwindcss/vite';

// Agent service port is configurable so dev environments where 8000 is taken
// can override (e.g. `VITE_AGENT_PORT=8002 npm run dev`). Defaults to 8000 to
// match CLOSEGATE_AGENT_PORT in .env.example.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const agentPort = env.VITE_AGENT_PORT || '8000';
  return {
    plugins: [vue(), tailwindcss()],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: `http://localhost:${agentPort}`,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
        },
      },
    },
  };
});
