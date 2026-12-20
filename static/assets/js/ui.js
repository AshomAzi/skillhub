
const activateDashboardSection = (sectionName) => {
    const panel = document.querySelector(`[data-dashboard-panel="${sectionName}"]`);
    if (!panel) return false;

    document.querySelectorAll('[data-dashboard-panel]').forEach((section) => {
        section.classList.toggle('active', section === panel);
    });
    document.querySelectorAll('[data-dashboard-section]').forEach((button) => {
        const active = button.dataset.dashboardSection === sectionName;
        button.classList.toggle('active', active);
        if (button.matches('a')) {
            if (active) button.setAttribute('aria-current', 'page');
            else button.removeAttribute('aria-current');
        }
    });
    return true;
};

if (window.location.hash && document.querySelector('.dashboard-page')) {
    activateDashboardSection(window.location.hash.slice(1));
}

document.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;

    const passwordToggle = target.closest('[data-password-toggle]');
    if (passwordToggle) {
        const input = document.getElementById(passwordToggle.dataset.passwordToggle);
        if (input instanceof HTMLInputElement) {
            const showPassword = input.type === 'password';
            input.type = showPassword ? 'text' : 'password';
            passwordToggle.setAttribute('aria-pressed', String(showPassword));
            passwordToggle.setAttribute(
                'aria-label',
                `${showPassword ? 'Hide' : 'Show'} ${input.id.includes('confirm') ? 'confirm password' : 'password'}`
            );
        }
        return;
    }

    const dialogTrigger = target.closest('[data-dialog-target]');
    if (dialogTrigger) {
        const selector = dialogTrigger.dataset.dialogTarget;
        const dialog = selector ? document.querySelector(selector) : null;
        if (dialog instanceof HTMLDialogElement) {
            event.preventDefault();
            document.querySelectorAll('dialog[open]').forEach((openDialog) => {
                if (openDialog !== dialog) openDialog.close();
            });
            if (!dialog.open) dialog.showModal();
        }
        return;
    }

    const closeButton = target.closest('[data-close-dialog], [data-close-service-request], [data-close-client-orders], [data-close-report], [data-close-provider-profile], [data-close-reset], [data-close-decline]');
    if (closeButton) {
        closeButton.closest('dialog')?.close();
        return;
    }

    const themeToggle = target.closest('.theme-toggle');
    if (themeToggle) {
        const isDark = document.documentElement.dataset.theme !== 'dark';
        document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
        document.querySelectorAll('.theme-toggle').forEach((button) => {
            button.setAttribute('aria-pressed', String(isDark));
            button.setAttribute('aria-label', `Switch to ${isDark ? 'light' : 'dark'} theme`);
            button.title = `Switch to ${isDark ? 'light' : 'dark'} theme`;
        });
        return;
    }

    const menuToggle = target.closest('.hamburger-btn');
    if (menuToggle) {
        const menu = document.getElementById(menuToggle.getAttribute('aria-controls'));
        if (menu) {
            const isOpen = menuToggle.getAttribute('aria-expanded') !== 'true';
            menuToggle.classList.toggle('active', isOpen);
            menuToggle.setAttribute('aria-expanded', String(isOpen));
            menuToggle.setAttribute('aria-label', `${isOpen ? 'Close' : 'Open'} navigation menu`);
            menu.classList.toggle('mobile-active', isOpen);
        }
        return;
    }

    const profileToggle = target.closest('.profile-menu-trigger');
    if (profileToggle) {
        const menu = document.getElementById(profileToggle.getAttribute('aria-controls'));
        if (menu) {
            const isOpen = menu.hidden;
            menu.hidden = !isOpen;
            profileToggle.setAttribute('aria-expanded', String(isOpen));
        }
        return;
    }

    const sectionTrigger = target.closest('[data-dashboard-section]');
    if (sectionTrigger) {
        const sectionName = sectionTrigger.dataset.dashboardSection;
        if (activateDashboardSection(sectionName)) {
            event.preventDefault();
            window.history.replaceState(null, '', `#${sectionName}`);
            document.querySelector('.dashboard-sidebar')?.classList.remove('mobile-open');
            document.body.classList.remove('dashboard-sidebar-open');
            const sidebarToggle = document.querySelector('.dashboard-sidebar-toggle');
            sidebarToggle?.setAttribute('aria-expanded', 'false');
            const backdrop = document.querySelector('.dashboard-sidebar-backdrop');
            if (backdrop) backdrop.hidden = true;
        }
        return;
    }

    const sidebarToggle = target.closest('.dashboard-sidebar-toggle');
    if (sidebarToggle) {
        const isOpen = sidebarToggle.getAttribute('aria-expanded') !== 'true';
        sidebarToggle.setAttribute('aria-expanded', String(isOpen));
        document.querySelector('.dashboard-sidebar')?.classList.toggle('mobile-open', isOpen);
        document.body.classList.toggle('dashboard-sidebar-open', isOpen);
        const backdrop = document.querySelector('.dashboard-sidebar-backdrop');
        if (backdrop) backdrop.hidden = !isOpen;
        return;
    }

    if (target.closest('.dashboard-sidebar-backdrop')) {
        document.querySelector('.dashboard-sidebar')?.classList.remove('mobile-open');
        document.body.classList.remove('dashboard-sidebar-open');
        document.querySelector('.dashboard-sidebar-toggle')?.setAttribute('aria-expanded', 'false');
        const backdrop = document.querySelector('.dashboard-sidebar-backdrop');
        if (backdrop) backdrop.hidden = true;
        return;
    }

    const popularSearch = target.closest('[data-search-term]');
    if (popularSearch) {
        const searchInput = document.querySelector('#search-query');
        if (searchInput instanceof HTMLInputElement) {
            searchInput.value = popularSearch.dataset.searchTerm || '';
            searchInput.form?.requestSubmit();
        }
        return;
    }

});

document.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;

    document.querySelectorAll('.profile-menu').forEach((profileMenu) => {
        if (!profileMenu.contains(target)) {
            const menu = profileMenu.querySelector('.profile-menu-list');
            const trigger = profileMenu.querySelector('.profile-menu-trigger');
            if (menu && trigger) {
                menu.hidden = true;
                trigger.setAttribute('aria-expanded', 'false');
            }
        }
    });

    document.querySelectorAll('.nav-links.mobile-active').forEach((menu) => {
        if (!menu.parentElement?.contains(target)) {
            menu.classList.remove('mobile-active');
            const toggle = menu.parentElement?.querySelector('.hamburger-btn');
            toggle?.classList.remove('active');
            toggle?.setAttribute('aria-expanded', 'false');
            toggle?.setAttribute('aria-label', 'Open navigation menu');
        }
    });
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
        document.querySelectorAll('.profile-menu-list:not([hidden])').forEach((menu) => {
            menu.hidden = true;
            menu.closest('.profile-menu')
                ?.querySelector('.profile-menu-trigger')
                ?.setAttribute('aria-expanded', 'false');
        });
    }
});

document.addEventListener('submit', (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.dataset.confirm) return;
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
});

document.querySelectorAll('dialog').forEach((dialog) => {
    dialog.addEventListener('click', (event) => {
        if (event.target === dialog) dialog.close();
    });
});
