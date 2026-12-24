/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Trustworthy civic palette (indigo/teal)
        brand: {
          50: '#eef4ff',
          100: '#dbe6ff',
          200: '#bdd0ff',
          300: '#90b0ff',
          400: '#5c85fb',
          500: '#365ef3',
          600: '#213fe0',
          700: '#1b31c2',
          800: '#1c2d9d',
          900: '#1d2b7c',
          950: '#151c4a',
        },
        accent: {
          50: '#ecfdf7',
          100: '#d1faec',
          200: '#a6f2da',
          300: '#6ce4c3',
          400: '#30cda6',
          500: '#0fb48e',
          600: '#049174',
          700: '#05745f',
          800: '#085c4d',
          900: '#084c41',
          950: '#032b26',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        soft: '0 10px 40px -12px rgba(33, 63, 224, 0.25)',
        card: '0 2px 10px -3px rgba(16, 24, 40, 0.12), 0 1px 3px -1px rgba(16, 24, 40, 0.08)',
      },
      keyframes: {
        pulsering: {
          '0%': { transform: 'scale(0.85)', opacity: '0.7' },
          '70%': { transform: 'scale(1.6)', opacity: '0' },
          '100%': { transform: 'scale(1.6)', opacity: '0' },
        },
        fadeup: {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        bouncedot: {
          '0%, 80%, 100%': { transform: 'scale(0.6)', opacity: '0.4' },
          '40%': { transform: 'scale(1)', opacity: '1' },
        },
        bars: {
          '0%, 100%': { transform: 'scaleY(0.3)' },
          '50%': { transform: 'scaleY(1)' },
        },
      },
      animation: {
        pulsering: 'pulsering 1.8s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        fadeup: 'fadeup 0.35s ease-out both',
        bouncedot: 'bouncedot 1.4s ease-in-out infinite',
        bars: 'bars 1s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
