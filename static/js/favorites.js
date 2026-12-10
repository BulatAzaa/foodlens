/* ==========================================================================
   FoodLens — избранное: удаление и добавление к сравнению.
   ========================================================================== */

(() => {
    document.addEventListener('DOMContentLoaded', () => {
        const grid = document.getElementById('favoritesGrid');
        if (!grid) {
            return;
        }

        grid.addEventListener('click', async (event) => {
            const removeBtn = event.target.closest('.remove-favorite');
            const compareBtn = event.target.closest('.add-to-compare');

            if (removeBtn) {
                event.preventDefault();
                const card = removeBtn.closest('.product-card');
                const barcode = removeBtn.dataset.barcode;
                removeBtn.disabled = true;
                try {
                    await FoodLensAPI.removeFavorite(barcode);
                    card.remove();
                    FoodLens.toast('Продукт удалён из избранного.');
                    if (!grid.querySelector('.product-card')) {
                        window.location.reload();
                    }
                } catch (err) {
                    removeBtn.disabled = false;
                    FoodLens.toast(err.message || 'Не удалось удалить из избранного.', 'error');
                }
            }

            if (compareBtn) {
                event.preventDefault();
                const barcode = compareBtn.dataset.barcode;
                let stored = [];
                try {
                    stored = JSON.parse(localStorage.getItem('foodlens-compare') || '[]');
                } catch (e) { stored = []; }
                if (stored.includes(barcode)) {
                    FoodLens.toast('Продукт уже в списке сравнения.', 'warning');
                    return;
                }
                if (stored.length >= 3) {
                    FoodLens.toast('В сравнении уже 3 продукта.', 'warning');
                    return;
                }
                stored.push(barcode);
                localStorage.setItem('foodlens-compare', JSON.stringify(stored));
                window.location.href = '/comparison/';
            }
        });
    });
})();
