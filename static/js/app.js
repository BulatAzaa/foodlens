/* ==========================================================================
   FoodLens — общая клиентская логика интерфейса.
   Иконки, тема, боковое меню, уведомления, модальные окна.
   ========================================================================== */

const FoodLens = (() => {
    /** Читает CSRF-токен из мета-тега или cookie. */
    function getCsrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        if (meta && meta.content && meta.content !== 'NOTPROVIDED') {
            return meta.content;
        }
        const match = document.cookie.match(/csrftoken=([^;]+)/);
        return match ? match[1] : '';
    }

    /** Обновляет иконки Lucide после изменения DOM. */
    function renderIcons() {
        if (window.lucide && typeof window.lucide.createIcons === 'function') {
            window.lucide.createIcons();
        }
    }

    /** Показывает всплывающее уведомление. */
    function toast(message, type = 'success') {
        const container = document.getElementById('toastContainer');
        if (!container) {
            return;
        }
        const el = document.createElement('div');
        el.className = `toast ${type}`;
        const iconName = type === 'error' ? 'alert-circle' : type === 'warning' ? 'alert-triangle' : 'check-circle-2';
        el.innerHTML = `<i data-lucide="${iconName}"></i><span></span>`;
        el.querySelector('span').textContent = message; // безопасный вывод текста
        container.appendChild(el);
        renderIcons();
        setTimeout(() => {
            el.style.opacity = '0';
            el.style.transition = 'opacity 0.3s';
            setTimeout(() => el.remove(), 300);
        }, 4000);
    }

    /** Применяет тему (светлая/тёмная) и сохраняет выбор. */
    function applyTheme(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        try {
            localStorage.setItem('foodlens-theme', theme);
        } catch (e) { /* localStorage может быть недоступен */ }
        window.dispatchEvent(new CustomEvent('foodlens:themechange', { detail: theme }));
    }

    /** Переключает тему. Для авторизованных сохраняет выбор на сервере. */
    function toggleTheme() {
        const current = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
        const next = current === 'dark' ? 'light' : 'dark';
        applyTheme(next);
        if (window.FoodLensAPI && FoodLensAPI.isAuthenticated()) {
            FoodLensAPI.updatePreferences({ theme: next }).catch(() => {});
        }
    }

    /** Инициализация после загрузки DOM. */
    function init() {
        renderIcons();

        // Тема из localStorage, если серверная не задана или отличается
        try {
            const stored = localStorage.getItem('foodlens-theme');
            const serverTheme = document.documentElement.getAttribute('data-theme') || 'light';
            if (stored && stored !== serverTheme && !document.body.dataset.themeLocked) {
                document.documentElement.setAttribute('data-theme', stored);
            }
        } catch (e) { /* игнорируем */ }

        const themeToggle = document.getElementById('themeToggle');
        if (themeToggle) {
            themeToggle.addEventListener('click', toggleTheme);
        }

        // Мобильное меню
        const menuToggle = document.getElementById('menuToggle');
        const sidebar = document.getElementById('sidebar');
        if (menuToggle && sidebar) {
            menuToggle.addEventListener('click', () => sidebar.classList.toggle('open'));
            document.addEventListener('click', (event) => {
                if (window.innerWidth <= 900 && sidebar.classList.contains('open')) {
                    if (!sidebar.contains(event.target) && event.target !== menuToggle) {
                        sidebar.classList.remove('open');
                    }
                }
            });
        }

        // Меню «Ещё» на смартфоне
        const moreToggle = document.getElementById('moreToggle');
        const moreSheet = document.getElementById('moreSheet');
        if (moreToggle && moreSheet) {
            moreToggle.addEventListener('click', () => moreSheet.classList.add('open'));
            moreSheet.addEventListener('click', (event) => {
                if (event.target === moreSheet) {
                    moreSheet.classList.remove('open');
                }
            });
        }

        // Выпадающее меню пользователя
        const userChip = document.getElementById('userChip');
        const userDropdown = document.getElementById('userDropdown');
        if (userChip && userDropdown) {
            userChip.addEventListener('click', (event) => {
                event.stopPropagation();
                userDropdown.classList.toggle('open');
            });
            document.addEventListener('click', () => userDropdown.classList.remove('open'));
        }

        // Закрытие сообщений
        document.querySelectorAll('.message-close').forEach((btn) => {
            btn.addEventListener('click', () => btn.closest('.message').remove());
        });

        // Модальные окна
        document.querySelectorAll('[data-close]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const overlay = btn.closest('.modal-overlay');
                if (overlay) {
                    overlay.hidden = true;
                }
            });
        });
        document.querySelectorAll('.modal-overlay').forEach((overlay) => {
            overlay.addEventListener('click', (event) => {
                if (event.target === overlay) {
                    overlay.hidden = true;
                }
            });
        });
    }

    return { init, toast, renderIcons, applyTheme, getCsrfToken };
})();

document.addEventListener('DOMContentLoaded', FoodLens.init);
window.FoodLens = FoodLens;
