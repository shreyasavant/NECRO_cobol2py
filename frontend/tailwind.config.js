/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        mono: ['"JetBrains Mono"', '"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      colors: {
        bg: '#0d0f0e',
        panel: '#131715',
        panel2: '#1a1f1c',
        line: '#2a322d',
        amber: { DEFAULT: '#ffb000', dim: '#d9a033' },
        phos: { DEFAULT: '#33ff66', dim: '#5fd583' },
        ghost: '#ff5a3c',
        violet: { ghost: '#b48cff' },
        ink: { DEFAULT: '#d6ddd8', dim: '#9aa69f' },
      },
      boxShadow: {
        amber: '0 0 12px rgba(255,176,0,.25)',
        phos: '0 0 12px rgba(51,255,102,.2)',
      },
    },
  },
  plugins: [],
}
