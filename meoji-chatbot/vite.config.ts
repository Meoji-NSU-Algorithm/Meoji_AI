import { defineConfig } from 'vitest/config';
export default defineConfig({test:{include:['src/**/*.test.{ts,tsx}']},server:{host:'127.0.0.1',port:5173,strictPort:true,proxy:{'/api':{target:process.env.MEOJI_API_PROXY || 'http://127.0.0.1:5000',changeOrigin:false}}}});

