/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          50: '#f0f5fa',
          100: '#dbe7f3',
          200: '#b8cfe6',
          600: '#1e4b7a',
          700: '#163a61',
          800: '#0f2942',
          900: '#0a1c2e',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        serif: ['Times New Roman', 'Georgia', 'serif'],
      },
    },
  },
  plugins: [],
}
