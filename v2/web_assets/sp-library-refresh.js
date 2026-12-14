/* Streaming Platform: local administrator library action. No external dependencies. */
(() => {
    'use strict';
    if (location.origin !== 'http://127.0.0.1:8096' && location.origin !== 'http://localhost:8096') return;
    let button, status, checkedClient, checkedToken, authorized = false, busy = false;
    function localClient() {
        const api = window.ApiClient;
        if (!api || typeof api.accessToken !== 'function' || typeof api.getCurrentUser !== 'function') return null;
        try {
            return new URL(api.serverAddress(), location.origin).origin === location.origin && api.accessToken() ? api : null;
        } catch { return null; }
    }
    function onHome() {
        return /^#\/home(?:\.html)?(?:[/?].*)?$/.test(location.hash);
    }
    function render() {
        const visible = authorized && onHome() && !!localClient();
        button.hidden = !visible;
        status.hidden = !visible || !status.textContent;
        button.disabled = busy;
    }
    async function check() {
        const api = localClient();
        const token = api ? api.accessToken() : null;
        if (api !== checkedClient || token !== checkedToken) {
            checkedClient = api; checkedToken = token; authorized = false;
            status.textContent = '';
            render();
            if (api) {
                try {
                    const user = await api.getCurrentUser();
                    if (api === localClient() && token === api.accessToken()) {
                        authorized = user?.Policy?.IsAdministrator === true;
                    }
                } catch { authorized = false; checkedClient = null; }
            }
        }
        render();
    }
    async function refresh() {
        if (busy || !authorized || !onHome()) return;
        const api = localClient();
        if (!api || api !== checkedClient || api.accessToken() !== checkedToken) return;
        busy = true;
        status.textContent = 'Richiesta di scansione...';
        render();
        try {
            const user = await api.getCurrentUser();
            if (user?.Policy?.IsAdministrator !== true || api !== localClient() || api.accessToken() !== checkedToken) {
                throw new Error('Accesso amministratore richiesto');
            }
            const response = await fetch('/Library/Refresh', {
                method: 'POST', credentials: 'same-origin', redirect: 'error',
                headers: { Authorization: 'MediaBrowser Client="Streaming Platform", Device="Web", DeviceId="sp-web-refresh", Version="2.0", Token="' + encodeURIComponent(api.accessToken()) + '"' }
            });
            if (!response.ok) throw new Error('HTTP ' + response.status);
            status.textContent = 'Scansione avviata. Ricarica la pagina al termine.';
        } catch {
            status.textContent = 'Impossibile avviare la scansione. Riprova.';
        } finally {
            busy = false;
            render();
        }
    }
    function init() {
        if (document.getElementById('sp-library-refresh')) return;
        button = document.createElement('button');
        button.id = 'sp-library-refresh';
        button.type = 'button';
        button.textContent = '↻ Aggiorna libreria';
        button.hidden = true;
        button.addEventListener('click', refresh);
        status = document.createElement('div');
        status.id = 'sp-library-refresh-status';
        status.setAttribute('role', 'status');
        status.hidden = true;
        document.body.append(button, status);
        window.addEventListener('hashchange', check);
        setInterval(check, 1000);
        check();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
    else init();
})();
