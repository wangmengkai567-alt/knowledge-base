/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  corePlugins: {
    preflight: false,
  },
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#1b1b4d',
          100: '#232066',
          200: '#302a80',
          300: '#4a3ab0',
          400: '#7c6bff',
          500: '#6655ff',
          600: '#5b48e8',
          700: '#4a38c4',
          800: '#3a2c9a',
          900: '#2a2073',
        },
        accent: {
          400: '#22d3ee',
          500: '#00c8ff',
          600: '#0090c4',
        },
        ink: {
          900: '#f1f5ff',
          800: '#dce5ff',
          700: '#c3d0f2',
          600: '#aab9df',
          500: '#94a3b8',
          400: '#7d8cad',
          300: '#5f6e92',
          200: '#3b4a72',
          100: '#27355e',
          50: '#1a274f',
        },
        canvas: '#050b24',
      },
      fontFamily: {
        sans: [
          'Inter',
          'system-ui',
          '-apple-system',
          'Segoe UI',
          'Roboto',
          'PingFang SC',
          'Microsoft YaHei',
          'sans-serif',
        ],
        mono: ['JetBrains Mono', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(15,23,42,0.04), 0 8px 24px rgba(15,23,42,0.05)',
        'card-hover': '0 8px 28px rgba(15,23,42,0.10), 0 0 0 1px rgba(99,102,241,0.18)',
        rail: '2px 0 16px rgba(15,23,42,0.04)',
        glow: '0 8px 24px rgba(79,70,229,0.28)',
      },
      borderRadius: {
        xl: '0.875rem',
        '2xl': '1.125rem',
      },
      transitionDuration: {
        fast: '150ms',
        normal: '220ms',
        slow: '420ms',
      },
      keyframes: {
        shimmer: {
          '0%': { backgroundPosition: '-400px 0' },
          '100%': { backgroundPosition: '400px 0' },
        },
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'pulse-dot': {
          '0%, 80%, 100%': { opacity: '0.28', transform: 'scale(0.85)' },
          '40%': { opacity: '1', transform: 'scale(1)' },
        },
        'status-spin': {
          to: { transform: 'rotate(360deg)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-5px)' },
        },
      },
      animation: {
        shimmer: 'shimmer 1.4s linear infinite',
        'fade-up': 'fade-up 0.4s cubic-bezier(0.16, 1, 0.3, 1) both',
        'pulse-dot': 'pulse-dot 1.1s ease-in-out infinite',
        float: 'float 4.5s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
