/** Read a one-time credential locally; fragments never enter the HTTP URL. */
export function readPrivateAuthFragment(hash) {
    const values = new URLSearchParams(hash.replace(/^#/, ''));
    if (values.getAll('token').length !== 1 || values.getAll('email').length !== 1) return null;
    const token = values.get('token');
    const email = values.get('email');
    if (!/^[a-f0-9]{64}$/.test(token) || !email || email.length > 254 || /[\r\n\u0000]/.test(email)) return null;
    return { token, email };
}

export function mountPrivateAuthFragment(documentObject = document, windowObject = window) {
    const form = documentObject.querySelector('form[data-private-auth-fragment]');
    if (!form) return;
    const values = readPrivateAuthFragment(windowObject.location.hash);
    windowObject.history.replaceState(null, '', windowObject.location.pathname + windowObject.location.search);
    const token = form.querySelector('input[name="token"]');
    const email = form.querySelector('input[name="email"]');
    if (token) token.value = '';
    if (!values || !token || !email) {
        for (const submit of form.querySelectorAll('button[type="submit"]')) submit.disabled = true;
        return;
    }
    token.value = values.token;
    email.value = values.email;
    email.readOnly = true;
}
