/**
 * Homepage scroll motion: section headings arrive word by word, cards fade in.
 * Everything is visible in the HTML; only parts still below the fold are hidden
 * here, so nothing flickers and nothing stays hidden if this script never runs.
 * With reduced motion it does nothing.
 */
export function mountHomeMotion(documentRef = document, windowRef = window) {
    if (!documentRef.body.classList.contains('marketing-home')
        || !windowRef.IntersectionObserver
        || windowRef.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        return;
    }

    const reveal = new windowRef.IntersectionObserver((entries) => {
        for (const { isIntersecting, target } of entries) {
            if (!isIntersecting) continue;
            reveal.unobserve(target);
            target.classList.add('is-visible');
            if (target.classList.contains('hp-hidden')) {
                target.classList.add('hp-shown');
                target.classList.remove('hp-hidden');
                // Afterwards the element keeps only its own hover transition.
                windowRef.setTimeout(() => target.classList.remove('hp-shown'), 700);
            }
        }
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });

    // A section is prepared only when it comes near the screen, so page load does no work for it.
    const approach = new windowRef.IntersectionObserver((entries) => {
        for (const { isIntersecting, target } of entries) {
            if (!isIntersecting) continue;
            approach.unobserve(target);
            prepareSection(target, reveal, windowRef);
        }
    }, { rootMargin: '0px 0px 400px 0px' });

    documentRef.querySelectorAll('main > section').forEach((section) => approach.observe(section));
}

function prepareSection(section, reveal, windowRef) {
    // Read every position first, then write, to avoid repeated layout.
    const below = (selector) => [...section.querySelectorAll(selector)]
        .filter((element) => element.getBoundingClientRect().top > windowRef.innerHeight);
    const headings = below('h2, h3').filter((heading) => heading.children.length === 0);
    const blocks = below('[data-reveal]');

    for (const heading of headings) {
        const words = heading.textContent.trim().split(/\s+/);
        heading.replaceChildren(...words.flatMap((word, index) => {
            const span = section.ownerDocument.createElement('span');
            span.className = 'hp-heading-word';
            span.style.setProperty('--i', index);
            span.textContent = word;

            return index === 0 ? [span] : [' ', span];
        }));
        reveal.observe(heading);
    }

    for (const block of blocks) {
        block.classList.add('hp-hidden');
        reveal.observe(block);
    }

    section.querySelectorAll('.hp-flow').forEach((flow) => reveal.observe(flow));
}
