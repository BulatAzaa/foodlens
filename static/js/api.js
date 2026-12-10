/* ==========================================================================
   FoodLens — обёртка над внутренним API Django (Fetch API).
   Все обращения к Open Food Facts происходят на сервере; браузер
   общается только с собственными эндпоинтами FoodLens.
   ========================================================================== */

const FoodLensAPI = (() => {
    /** Базовый запрос с CSRF-защитой и единой обработкой ошибок. */
    async function request(url, options = {}) {
        const opts = Object.assign({ method: 'GET', headers: {} }, options);

        if (opts.method && opts.method.toUpperCase() !== 'GET') {
            opts.headers['X-CSRFToken'] = FoodLens.getCsrfToken();
            if (opts.body && !opts.headers['Content-Type']) {
                opts.headers['Content-Type'] = 'application/json';
            }
        }

        let response;
        try {
            response = await fetch(url, opts);
        } catch (err) {
            // Сеть недоступна
            throw { code: 'network', message: 'Нет подключения к серверу. Проверьте интернет.' };
        }

        let payload = null;
        try {
            payload = await response.json();
        } catch (err) {
            throw { code: 'bad_json', message: 'Сервер вернул некорректный ответ.' };
        }

        if (!response.ok || payload.ok === false) {
            const error = (payload && payload.error) || {};
            throw {
                code: error.code || 'http_' + response.status,
                message: error.message || 'Произошла ошибка при выполнении запроса.',
                status: response.status,
            };
        }

        return payload.data;
    }

    return {
        isAuthenticated() {
            return document.body.dataset.authenticated === 'true';
        },

        getProduct(barcode, method) {
            const query = method ? `?method=${encodeURIComponent(method)}` : '';
            return request(`/api/product/${encodeURIComponent(barcode)}/${query}`);
        },

        getAlternatives(barcode, criterion) {
            return request(
                `/api/product/${encodeURIComponent(barcode)}/alternatives/?criterion=${encodeURIComponent(criterion)}`
            );
        },

        compare(barcodes) {
            return request('/api/compare/', {
                method: 'POST',
                body: JSON.stringify({ barcodes }),
            });
        },

        addFavorite(barcode) {
            return request('/api/favorites/add/', {
                method: 'POST',
                body: JSON.stringify({ barcode }),
            });
        },

        removeFavorite(barcode) {
            return request('/api/favorites/remove/', {
                method: 'POST',
                body: JSON.stringify({ barcode }),
            });
        },

        addHistory(barcode, method) {
            return request('/api/history/add/', {
                method: 'POST',
                body: JSON.stringify({ barcode, method }),
            });
        },

        removeHistory(id) {
            return request('/api/history/remove/', {
                method: 'POST',
                body: JSON.stringify({ id }),
            });
        },

        clearHistory() {
            return request('/api/history/remove/', {
                method: 'POST',
                body: JSON.stringify({ all: true }),
            });
        },

        addDiary(payload) {
            return request('/api/diary/add/', {
                method: 'POST',
                body: JSON.stringify(payload),
            });
        },

        updateDiary(payload) {
            return request('/api/diary/update/', {
                method: 'POST',
                body: JSON.stringify(payload),
            });
        },

        removeDiary(id) {
            return request('/api/diary/remove/', {
                method: 'POST',
                body: JSON.stringify({ id }),
            });
        },

        updatePreferences(payload) {
            return request('/api/preferences/update/', {
                method: 'POST',
                body: JSON.stringify(payload),
            });
        },
    };
})();

window.FoodLensAPI = FoodLensAPI;
