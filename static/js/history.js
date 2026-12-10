/* ==========================================================================
   FoodLens — история сканирований: удаление записей и очистка.
   ========================================================================== */

(() => {
    document.addEventListener('DOMContentLoaded', () => {
        const list = document.getElementById('scanList');

        if (list) {
            list.addEventListener('click', async (event) => {
                const btn = event.target.closest('.remove-scan');
                if (!btn) {
                    return;
                }
                event.preventDefault();
                const item = btn.closest('.scan-item');
                const id = btn.dataset.id;
                btn.disabled = true;
                try {
                    await FoodLensAPI.removeHistory(id);
                    item.remove();
                    FoodLens.toast('Запись удалена из истории.');
                    if (!list.querySelector('.scan-item')) {
                        window.location.reload();
                    }
                } catch (err) {
                    btn.disabled = false;
                    FoodLens.toast(err.message || 'Не удалось удалить запись.', 'error');
                }
            });
        }

        const clearBtn = document.getElementById('clearHistoryBtn');
        if (clearBtn) {
            clearBtn.addEventListener('click', async () => {
                if (!window.confirm('Удалить всю историю сканирований? Это действие необратимо.')) {
                    return;
                }
                clearBtn.disabled = true;
                try {
                    await FoodLensAPI.clearHistory();
                    FoodLens.toast('История очищена.');
                    window.location.reload();
                } catch (err) {
                    clearBtn.disabled = false;
                    FoodLens.toast(err.message || 'Не удалось очистить историю.', 'error');
                }
            });
        }
    });
})();
