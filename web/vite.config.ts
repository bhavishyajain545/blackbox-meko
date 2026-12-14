import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// `--mode static` builds a read-only copy that reads recorded traces from
// ./snapshot instead of the API, so it can be hosted as plain files.
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  base: mode === 'static' ? './' : '/',
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
}))
