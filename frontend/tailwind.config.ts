import type { Config } from 'tailwindcss';

const config: Config = {
    content: [
        "./index.html",
        "./App.tsx",
        "./components/**/*.{js,ts,jsx,tsx}",
        "./pages/**/*.{js,ts,jsx,tsx}",
        "./lib/**/*.{js,ts,jsx,tsx}",
    ],
    darkMode: 'class',
    theme: {
        extend: {
            fontFamily: {
                sans: ['Inter', 'sans-serif'],
                mono: ['JetBrains Mono', 'monospace'],
            },
            colors: {
                background: '#0F1117', // Not pure black, deep slate
                surface: '#161B22',
                border: '#30363D',
                primary: '#2F81F7',
                'primary-hover': '#58A6FF',
                text: '#C9D1D9',
                'text-muted': '#8B949E',
            }
        },
    },
    plugins: [],
};

export default config;
