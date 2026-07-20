import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  envDir: '..',
  envPrefix: ['VITE_'],
  server: {
    port: 5173
  }
})
