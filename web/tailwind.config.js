/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'], mono: ['JetBrains Mono', 'ui-monospace', 'monospace'], plex: ['IBM Plex Mono', 'ui-monospace', 'monospace'] },
      colors: {
        ink: { 950: '#06142a', 900: '#0b1f3a', 800: '#15305a' },
        navy: { 950: '#06142a', 900: '#0b1f3a', 800: '#15305a', 700: '#1f4380' },
        gold: { 300: '#e6c65c', 400: '#c9a227', 500: '#a8861c' },
      },
    },
  },
  plugins: [],
}
