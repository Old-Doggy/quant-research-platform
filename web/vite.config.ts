import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
export default defineConfig({plugins:[react()],resolve:{alias:{'plotly.js/dist/plotly':'plotly.js-dist-min'}},server:{proxy:{'/api':process.env.WEB_API_ORIGIN ?? 'http://127.0.0.1:8600'}}})
