/* ==========================================================================
   FoodLens — дневник питания.
   График калорийности за неделю, изменение количества и удаление записей.
   ========================================================================== */

(() => {
    document.addEventListener('DOMContentLoaded', () => {
        // График калорийности за 7 дней
        const weeklyCanvas = document.getElementById('weeklyChart');
        if (weeklyCanvas && window.FoodLensCharts) {
            let labels = [];
            let values = [];
            try {
                labels = JSON.parse(weeklyCanvas.dataset.labels.replace(/'/g, '"'));
                values = JSON.parse(weeklyCanvas.dataset.values.replace(/'/g, '"'));
            } catch (e) {
                labels = [];
                values = [];
            }
            if (labels.length && values.length) {
                FoodLensCharts.weeklyLine('weeklyChart', labels, values);
            }
        }

        const groups = document.getElementById('mealGroups');
        if (!groups) {
            return;
        }

        // Обновление количества
        groups.addEventListener('click', async (event) => {
            const updateBtn = event.target.closest('.update-entry');
            const removeBtn = event.target.closest('.remove-entry');

            if (updateBtn) {
                const entry = updateBtn.closest('.diary-entry');
                const id = updateBtn.dataset.id;
                const amountInput = entry.querySelector('.amount-input');
                updateBtn.disabled = true;
                try {
                    await FoodLensAPI.updateDiary({ id, amount: amountInput.value });
                    FoodLens.toast('Количество обновлено, итоги пересчитаны.');
                    window.location.reload();
                } catch (err) {
                    updateBtn.disabled = false;
                    FoodLens.toast(err.message || 'Не удалось обновить запись.', 'error');
                }
            }

            if (removeBtn) {
                const entry = removeBtn.closest('.diary-entry');
                const id = removeBtn.dataset.id;
                removeBtn.disabled = true;
                try {
                    await FoodLensAPI.removeDiary(id);
                    entry.remove();
                    FoodLens.toast('Запись удалена.');
                    window.location.reload();
                } catch (err) {
                    removeBtn.disabled = false;
                    FoodLens.toast(err.message || 'Не удалось удалить запись.', 'error');
                }
            }
        });
    });
})();
