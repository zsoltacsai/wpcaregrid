/**
 * Homepage day/night switch. The inline script in layouts/marketing sets
 * data-theme before the first paint with the same rule: the visitor's saved
 * choice, else the system setting. The choice stays in this browser.
 */
export const themeStorageKey = 'wp-caregrid.theme';

const themeColors = { day: '#17212b', night: '#0a1119' };

export function mountThemeToggle(documentRef = document, windowRef = window) {
    // One button in the desktop bar, one in the mobile bar.
    const buttons = [...documentRef.querySelectorAll('[data-theme-toggle]')];
    if (buttons.length === 0) return;

    const root = documentRef.documentElement;
    const apply = (theme) => {
        root.dataset.theme = theme;
        buttons.forEach((button) => button.setAttribute('aria-pressed', String(theme === 'night')));
        documentRef.querySelector('meta[name="theme-color"]')?.setAttribute('content', themeColors[theme]);
    };
    const saved = () => {
        try {
            return windowRef.localStorage.getItem(themeStorageKey);
        } catch {
            return null;
        }
    };

    apply(root.dataset.theme === 'night' ? 'night' : 'day');

    const toggle = () => {
        const theme = root.dataset.theme === 'night' ? 'day' : 'night';
        apply(theme);
        try {
            windowRef.localStorage.setItem(themeStorageKey, theme);
        } catch {
            // Storage can be blocked; the switch still works for this page view.
        }
    };
    buttons.forEach((button) => button.addEventListener('click', toggle));

    // Follow the system while the visitor has made no choice of their own.
    windowRef.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (event) => {
        if (!['day', 'night'].includes(saved())) apply(event.matches ? 'night' : 'day');
    });
}
