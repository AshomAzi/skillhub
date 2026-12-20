(() => {
    const storageKey = 'skillhub-theme';
    const themeColorMeta = document.querySelector('meta[name="theme-color"]');

    const applyTheme = (theme) => {
        const isDark = theme === 'dark';
        const normalizedTheme = isDark ? 'dark' : 'light';
        const nextMode = isDark ? 'light' : 'dark';

        document.documentElement.dataset.theme = normalizedTheme;
        document.querySelectorAll('.theme-toggle').forEach((button) => {
            button.setAttribute('aria-pressed', String(isDark));
            button.setAttribute('aria-label', `Switch to ${nextMode} theme`);
            button.title = `Switch to ${nextMode} theme`;
        });

        if (themeColorMeta) {
            themeColorMeta.setAttribute('content', isDark ? '#101813' : '#ebf1e4');
        }
    };

    applyTheme(window.localStorage.getItem(storageKey));
    document.addEventListener('DOMContentLoaded', () => {
        applyTheme(document.documentElement.dataset.theme);
    });

    document.addEventListener('click', (event) => {
        if (!(event.target instanceof Element)) return;
        if (!event.target.closest('.theme-toggle')) return;

        const nextTheme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        applyTheme(nextTheme);
        window.localStorage.setItem(storageKey, nextTheme);
    });
})();
