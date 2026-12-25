/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Single brand accent — Indigo. Used for primary CTAs, active state,
        // links, focus rings and the mic. (#4F46E5 at 600, #4338CA at 700.)
        brand: {
          50: '#eef2ff',
          100: '#e0e7ff',
          200: '#c7d2fe',
          300: '#a5b4fc',
          400: '#818cf8',
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
          800: '#3730a3',
          900: '#312e81',
          950: '#1e1b4b',
        },
        // Alias of the brand accent so any legacy `accent-*` class stays on-brand.
        accent: {
          50: '#eef2ff',
          100: '#e0e7ff',
          200: '#c7d2fe',
          300: '#a5b4fc',
          400: '#818cf8',
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
          800: '#3730a3',
          900: '#312e81',
          950: '#1e1b4b',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      borderRadius: {
        '4xl': '1.75rem',
      },
      boxShadow: {
        // Brand-tinted lift for primary actions and the mic.
        soft: '0 14px 40px -14px rgba(79, 70, 229, 0.45)',
        glow: '0 0 0 1px rgba(79,70,229,0.12), 0 18px 48px -18px rgba(79,70,229,0.55)',
        // Resting / hover elevation for cards — soft, layered, neutral.
        card: '0 1px 2px -1px rgba(16, 24, 40, 0.06), 0 2px 8px -3px rgba(16, 24, 40, 0.08)',
        'card-hover':
          '0 2px 4px -2px rgba(16, 24, 40, 0.08), 0 12px 32px -12px rgba(16, 24, 40, 0.16)',
        focus: '0 0 0 4px rgba(99, 102, 241, 0.18)',
      },
      keyframes: {
        pulsering: {
          '0%': { transform: 'scale(0.85)', opacity: '0.6' },
          '70%': { transform: 'scale(1.7)', opacity: '0' },
          '100%': { transform: 'scale(1.7)', opacity: '0' },
        },
        fadeup: {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        fadein: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        scalein: {
          '0%': { opacity: '0', transform: 'scale(0.96)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        bouncedot: {
          '0%, 80%, 100%': { transform: 'scale(0.6)', opacity: '0.4' },
          '40%': { transform: 'scale(1)', opacity: '1' },
        },
        bars: {
          '0%, 100%': { transform: 'scaleY(0.28)' },
          '50%': { transform: 'scaleY(1)' },
        },
        popin: {
          '0%': { opacity: '0', transform: 'translateY(-4px) scale(0.98)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
        },
        breathe: {
          '0%, 100%': { transform: 'scale(1)', opacity: '0.9' },
          '50%': { transform: 'scale(1.06)', opacity: '1' },
        },
        shimmer: {
          '100%': { transform: 'translateX(100%)' },
        },
      },
      animation: {
        pulsering: 'pulsering 1.9s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        fadeup: 'fadeup 0.4s cubic-bezier(0.22, 1, 0.36, 1) both',
        fadein: 'fadein 0.3s ease-out both',
        scalein: 'scalein 0.26s cubic-bezier(0.22, 1, 0.36, 1) both',
        bouncedot: 'bouncedot 1.4s ease-in-out infinite',
        bars: 'bars 1s ease-in-out infinite',
        popin: 'popin 0.14s ease-out both',
        breathe: 'breathe 2.6s ease-in-out infinite',
        shimmer: 'shimmer 1.6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
