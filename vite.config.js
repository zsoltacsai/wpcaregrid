import { defineConfig } from 'vite';
import laravel from 'laravel-vite-plugin';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
    plugins: [
        laravel({
            input: [
                'resources/css/console.css',
                'resources/css/marketing.css',
                'resources/css/home.css',
                'resources/js/app.js',
                'resources/js/marketing.js',
            ],
            // Referenced from Blade through Vite::asset(): homepage photos and the preloaded font.
            assets: ['resources/images/home/*.{webp,jpg}', 'resources/fonts/inter-latin-hu-var.woff2'],
            refresh: true,
        }),
        tailwindcss(),
    ],
    server: {
        watch: {
            ignored: ['**/storage/framework/views/**'],
        },
    },
});
