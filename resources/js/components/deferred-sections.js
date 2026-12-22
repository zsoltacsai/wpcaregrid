/**
 * During page load the homepage skips layout and paint of the sections below the
 * fold (`html.hp-defer`, set by the layout's head script). The browser still
 * renders each one when it comes near the screen. The first interaction ends the
 * deferral: one section per idle slice, or all at once for a link inside the
 * page, because a jump needs the real heights to land correctly.
 */
const firstInteraction = ['scroll', 'wheel', 'pointerdown', 'touchstart', 'keydown'];

export function mountDeferredSections(documentRef = document, windowRef = window) {
    const root = documentRef.documentElement;
    if (!root.classList.contains('hp-defer')) return;

    const waiting = [...documentRef.querySelectorAll('main > section')];
    const finish = () => root.classList.remove('hp-defer');
    const idle = windowRef.requestIdleCallback
        ? (callback) => windowRef.requestIdleCallback(callback, { timeout: 500 })
        : (callback) => windowRef.setTimeout(callback, 50);
    const next = () => {
        const section = waiting.shift();
        if (!section || !root.classList.contains('hp-defer')) return finish();
        section.classList.add('hp-ready');
        // The next frame lays the section out; only then is the next one queued.
        windowRef.requestAnimationFrame(() => idle(next));
    };
    const start = () => {
        firstInteraction.forEach((type) => windowRef.removeEventListener(type, start));
        idle(next);
    };

    firstInteraction.forEach((type) => windowRef.addEventListener(type, start, { passive: true }));
    documentRef.addEventListener('click', (event) => {
        if (event.target.closest?.('a[href*="#"]')) finish();
    }, { capture: true });
}
