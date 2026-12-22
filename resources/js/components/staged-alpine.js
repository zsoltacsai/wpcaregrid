/**
 * Starts Alpine. On the homepage it starts in small tasks, so page load has no
 * single long one: first the header, then each widget in <main> (prices, FAQ)
 * when it comes near the screen or the visitor reaches for it. Until then the
 * widget shows its server-rendered state. Other pages start as usual.
 */
const reaching = ['pointerdown', 'click', 'keydown', 'focusin', 'change'];

export function startAlpine(Alpine, documentRef = document, windowRef = window) {
    if (!documentRef.body.classList.contains('marketing-home') || !windowRef.IntersectionObserver) {
        Alpine.start();
        return;
    }

    const waiting = new Set([...documentRef.querySelectorAll('main [x-data]')]
        .filter((element) => !element.parentElement.closest('[x-data]')));
    // The flag Alpine's own x-ignore sets: start() skips the element and everything in it.
    waiting.forEach((element) => { element._x_ignore = true; });

    const near = new windowRef.IntersectionObserver((entries) => {
        for (const { isIntersecting, target } of entries) if (isIntersecting) activate(target);
    }, { rootMargin: '600px 0px' });
    const reached = (event) => waiting.forEach((element) => {
        if (element.contains(event.target)) activate(element);
    });
    const activate = (element) => {
        if (!waiting.delete(element)) return;
        near.unobserve(element);
        delete element._x_ignore;
        Alpine.initTree(element);
        if (waiting.size === 0) {
            reaching.forEach((type) => documentRef.removeEventListener(type, reached, { capture: true }));
        }
    };

    windowRef.setTimeout(() => {
        Alpine.start();
        reaching.forEach((type) => documentRef.addEventListener(type, reached, { capture: true }));
        waiting.forEach((element) => near.observe(element));
    });
}
