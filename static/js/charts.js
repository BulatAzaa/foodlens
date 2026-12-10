/* ==========================================================================
   FoodLens — построение графиков Chart.js.
   Экспортирует FoodLensCharts для использования на разных страницах.
   Не строит диаграммы из вымышленных значений: при отсутствии данных
   выводится сообщение.
   ========================================================================== */

const FoodLensCharts = (() => {
    const charts = {};

    /** Цвет текста в зависимости от темы. */
    function themeTextColor() {
        return document.documentElement.getAttribute('data-theme') === 'dark' ? '#E5EAF2' : '#111827';
    }

    function destroy(id) {
        if (charts[id]) {
            charts[id].destroy();
            delete charts[id];
        }
    }

    /** Кольцевая диаграмма распределения белков, жиров и углеводов. */
    function macroDonut(canvasId, nutrients) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) {
            return;
        }
        const protein = nutrients.proteins_100g;
        const fat = nutrients.fat_100g;
        const carbs = nutrients.carbohydrates_100g;

        if (protein == null && fat == null && carbs == null) {
            showEmpty(canvas, 'Недостаточно данных для диаграммы БЖУ.');
            return;
        }

        destroy(canvasId);
        charts[canvasId] = new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels: ['Белки', 'Жиры', 'Углеводы'],
                datasets: [{
                    data: [protein || 0, fat || 0, carbs || 0],
                    backgroundColor: ['#10B981', '#F59E0B', '#3B82F6'],
                    borderWidth: 0,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'bottom', labels: { color: themeTextColor() } },
                },
                cutout: '62%',
            },
        });
    }

    /** Столбчатая диаграмма для сравнения продуктов. */
    function compareBar(canvasId, labels, values, label, unit) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) {
            return;
        }
        destroy(canvasId);
        charts[canvasId] = new Chart(canvas, {
            type: 'bar',
            data: {
                labels,
                datasets: [{
                    label: `${label}${unit ? ', ' + unit : ''}`,
                    data: values,
                    backgroundColor: ['#10B981', '#3B82F6', '#F59E0B'],
                    borderRadius: 8,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    y: { beginAtZero: true, ticks: { color: themeTextColor() }, grid: { color: 'rgba(148,163,184,0.2)' } },
                    x: { ticks: { color: themeTextColor() }, grid: { display: false } },
                },
            },
        });
    }

    /** Линейный график калорийности за неделю. */
    function weeklyLine(canvasId, labels, values) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) {
            return;
        }
        destroy(canvasId);
        charts[canvasId] = new Chart(canvas, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    label: 'Калории, ккал',
                    data: values,
                    borderColor: '#10B981',
                    backgroundColor: 'rgba(16,185,129,0.15)',
                    fill: true,
                    tension: 0.35,
                    pointBackgroundColor: '#10B981',
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    y: { beginAtZero: true, ticks: { color: themeTextColor() }, grid: { color: 'rgba(148,163,184,0.2)' } },
                    x: { ticks: { color: themeTextColor() }, grid: { display: false } },
                },
            },
        });
    }

    /** Показывает текстовое сообщение вместо диаграммы. */
    function showEmpty(canvas, message) {
        const wrap = canvas.parentElement;
        if (!wrap) {
            return;
        }
        wrap.innerHTML = `<p class="muted-note" style="text-align:center;padding:2rem 0;">${message}</p>`;
    }

    return { macroDonut, compareBar, weeklyLine, destroy, themeTextColor };
})();

window.FoodLensCharts = FoodLensCharts;
