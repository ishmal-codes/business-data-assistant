/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
      },
      colors: {
        sidebar: '#18181B',
        sidebarCard: '#27272A',
        accentOrange: '#F97316',
        softOrange: '#FB923C',
        slateDark: '#475569',
        slateLight: '#94A3B8',
      },
    },
  },
  plugins: [],
}
