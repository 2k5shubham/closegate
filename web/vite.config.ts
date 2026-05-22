import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';
import tailwindcss from '@tailwindcss/vite';

// Agent service location is configurable so dev environments where 8000
// is taken can override (e.g. `VITE_AGENT_PORT=8002 npm run dev`), and so
// docker-compose can point the web container at the agent container by
// service name (e.g. `VITE_AGENT_HOST=agent VITE_AGENT_PORT=8000`).
// Defaults match CLOSEGATE_AGENT_PORT in .env.example.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const agentHost = env.VITE_AGENT_HOST || 'localhost';
  const agentPort = env.VITE_AGENT_PORT || '8000';
  const agentTarget = `http://${agentHost}:${agentPort}`;
  const proxy = {
    '/api': {
      target: agentTarget,
      changeOrigin: true,
      rewrite: (path: string) => path.replace(/^\/api/, ''),
    },
  };
  return {
    plugins: [vue(), tailwindcss()],
    server: {
      port: 5173,
      proxy,
    },
    // `vite preview` serves the built dist/ in production. We re-use the
    // same proxy config so /api/* still routes to the agent service in
    // docker-compose / fly.io deploys.
    preview: {
      port: 5173,
      proxy,
    },
  };
});
