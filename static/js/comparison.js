/* ==========================================================================
   FoodLens — страница сравнения продуктов.
   Хранение списка штрихкодов в localStorage, загрузка через внутренний API.
   ========================================================================== */

(() => {
    let barcodes = [];
    let currentMetric = 'energy_kcal_100g';
    let lastResult = null;

    const STORAGE_KEY = 'foodlens-compare';

    function loadStored() {
        try {
            barcodes = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
        } catch (e) {
            barcodes = [];
        }
        barcodes = barcodes.filter((b, i) => barcodes.indexOf(b) === i).slice(0, 3);
    }

    function saveStored() {
        try {
            localStorage.setItem(STORAGE_KEY, JSON.stringify(barcodes));
        } catch (e) { /* игнорируем */ }
    }

    function renderChips() {
        const container = document.getElementById('compareChips');
        container.innerHTML = '';
        barcodes.forEach((code) => {
            const chip = document.createElement('span');
            chip.className = 'compare-chip';
            const label = document.createElement('span');
            label.textContent = code;
            chip.appendChild(label);
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.innerHTML = '<i data-lucide="x"></i>';
            btn.addEventListener('click', () => {
                barcodes = barcodes.filter((b) => b !== code);
                saveStored();
                renderChips();
                runCompare();
            });
            chip.appendChild(btn);
            container.appendChild(chip);
        });
        FoodLens.renderIcons();
    }

    async function addBarcode(raw) {
        const code = String(raw || '').replace(/\D/g, '');
        const hint = document.getElementById('compareHint');
        if (!code) {
            hint.textContent = 'Введите штрихкод.';
            return;
        }
        if (barcodes.includes(code)) {
            hint.textContent = 'Этот продукт уже добавлен.';
            return;
        }
        if (barcodes.length >= 3) {
            hint.textContent = 'Можно сравнивать не более трёх продуктов.';
            return;
        }
        hint.textContent = 'Проверяем продукт…';
        try {
            await FoodLensAPI.getProduct(code);
            barcodes.push(code);
            saveStored();
            hint.textContent = '';
            renderChips();
            runCompare();
        } catch (err) {
            hint.textContent = err.message || 'Продукт не найден.';
        }
    }

    async function runCompare() {
        const resultEl = document.getElementById('compareResult');
        const emptyEl = document.getElementById('compareEmpty');
        if (barcodes.length < 2) {
            resultEl.hidden = true;
            emptyEl.hidden = false;
            return;
        }
        resultEl.hidden = false;
        emptyEl.hidden = true;
        try {
            const data = await FoodLensAPI.compare(barcodes);
            lastResult = data;
            renderTable(data);
            renderConclusions(data);
            renderMetricTabs(data);
            renderChart(data, currentMetric);
            document.getElementById('mixedUnitsNote').hidden = !data.mixed_units;
        } catch (err) {
            FoodLens.toast(err.message || 'Не удалось сравнить продукты.', 'error');
            resultEl.hidden = true;
            emptyEl.hidden = false;
        }
    }

    function renderTable(data) {
        const table = document.getElementById('compareTable');
        table.innerHTML = '';

        // Заголовок с продуктами
        const thead = document.createElement('thead');
        const headRow = document.createElement('tr');
        const emptyTh = document.createElement('th');
        headRow.appendChild(emptyTh);
        data.products.forEach((product) => {
            const th = document.createElement('th');
            const wrap = document.createElement('div');
            wrap.className = 'col-head';
            if (product.image_url) {
                const img = document.createElement('img');
                img.src = product.image_url;
                img.alt = '';
                wrap.appendChild(img);
            }
            const name = document.createElement('span');
            name.textContent = product.name || 'Без названия';
            wrap.appendChild(name);
            th.appendChild(wrap);
            headRow.appendChild(th);
        });
        thead.appendChild(headRow);
        table.appendChild(thead);

        const tbody = document.createElement('tbody');
        data.metrics.forEach((metric) => {
            const tr = document.createElement('tr');
            const labelTd = document.createElement('td');
            labelTd.textContent = metric.label + (metric.unit ? `, ${metric.unit}` : '');
            tr.appendChild(labelTd);

            const numericValues = metric.values.filter((v) => typeof v === 'number');
            const isLowerBetter = ['sugars_100g', 'salt_100g', 'saturated_fat_100g', 'energy_kcal_100g'].includes(metric.key);
            const isHigherBetter = ['proteins_100g', 'fiber_100g'].includes(metric.key);
            const best = numericValues.length ? (isLowerBetter ? Math.min(...numericValues) : isHigherBetter ? Math.max(...numericValues) : null) : null;

            metric.values.forEach((value) => {
                const td = document.createElement('td');
                if (value == null) {
                    td.textContent = 'Нет данных';
                } else if (typeof value === 'string') {
                    td.textContent = value.toUpperCase();
                } else {
                    td.textContent = `${value} ${metric.unit}`.trim();
                    if (best !== null && value === best) {
                        td.classList.add('best');
                    }
                }
                tr.appendChild(td);
            });
            tbody.appendChild(tr);
        });
        table.appendChild(tbody);
    }

    function renderConclusions(data) {
        const list = document.getElementById('compareConclusions');
        list.innerHTML = '';
        (data.conclusion || []).forEach((text) => {
            const li = document.createElement('li');
            li.textContent = text;
            list.appendChild(li);
        });
    }

    function renderMetricTabs(data) {
        const container = document.getElementById('compareMetricTabs');
        container.innerHTML = '';
        const numeric = data.metrics.filter((m) => m.values.some((v) => typeof v === 'number'));
        numeric.forEach((metric) => {
            const chip = document.createElement('button');
            chip.className = 'chip';
            chip.type = 'button';
            chip.textContent = metric.label;
            if (metric.key === currentMetric) {
                chip.classList.add('active');
            }
            chip.addEventListener('click', () => {
                currentMetric = metric.key;
                document.querySelectorAll('#compareMetricTabs .chip').forEach((c) => c.classList.remove('active'));
                chip.classList.add('active');
                renderChart(data, metric.key);
            });
            container.appendChild(chip);
        });
    }

    function renderChart(data, metricKey) {
        const metric = data.metrics.find((m) => m.key === metricKey);
        if (!metric || !window.FoodLensCharts) {
            return;
        }
        const labels = data.products.map((p, i) => p.name ? p.name.slice(0, 24) : `Продукт ${i + 1}`);
        const values = metric.values.map((v) => (typeof v === 'number' ? v : 0));
        FoodLensCharts.compareBar('compareChart', labels, values, metric.label, metric.unit);
    }

    async function loadFromSource(url, key) {
        try {
            const response = await fetch(url);
            const html = await response.text();
            const doc = new DOMParser().parseFromString(html, 'text/html');
            const items = doc.querySelectorAll('[data-barcode]');
            const codes = Array.from(items).map((i) => i.dataset.barcode);
            for (const code of codes) {
                if (barcodes.length >= 3) {
                    break;
                }
                if (!barcodes.includes(code)) {
                    barcodes.push(code);
                }
            }
            saveStored();
            renderChips();
            runCompare();
            if (codes.length === 0) {
                FoodLens.toast('Нет продуктов для добавления.', 'warning');
            }
        } catch (err) {
            FoodLens.toast('Не удалось загрузить список.', 'error');
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        loadStored();
        renderChips();

        const form = document.getElementById('compareAddForm');
        const input = document.getElementById('compareBarcode');
        form.addEventListener('submit', (event) => {
            event.preventDefault();
            addBarcode(input.value);
            input.value = '';
        });

        const historyBtn = document.getElementById('loadHistory');
        const favBtn = document.getElementById('loadFavorites');
        if (historyBtn) {
            historyBtn.addEventListener('click', () => loadFromSource('/history/', 'history'));
        }
        if (favBtn) {
            favBtn.addEventListener('click', () => loadFromSource('/favorites/', 'favorites'));
        }

        if (barcodes.length >= 2) {
            runCompare();
        }
    });
})();
