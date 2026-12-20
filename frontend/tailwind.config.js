/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#050b16',
          900: '#071022',
          800: '#0c1933',
          700: '#13264a',
        },
      },
    },
  },
  plugins: [],
};
