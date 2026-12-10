/* ==========================================================================
   FoodLens — логика карточки продукта.
   Загружает данные через внутренний API, отображает анализ,
   диаграммы, добавление в избранное/дневник, сравнение и альтернативы.
   Все данные выводятся через textContent — защита от XSS.
   ========================================================================== */

(() => {
    const root = document.getElementById('productRoot');
    if (!root) {
        return;
    }
    const barcode = root.dataset.barcode;
    let productData = null;
    let currentCriterion = 'sugar';

    const el = (id) => document.getElementById(id);

    /** Безопасно устанавливает текст элемента. */
    function setText(id, text) {
        const node = el(id);
        if (node) {
            node.textContent = text;
        }
    }

    /** Отображает состояние ошибки. */
    function showError(title, message) {
        el('productSkeleton').hidden = true;
        el('productContent').hidden = true;
        const errorEl = el('productError');
        errorEl.hidden = false;
        setText('productErrorTitle', title);
        setText('productErrorMessage', message);
        FoodLens.renderIcons();
    }

    /** Форматирует значение пищевой ценности. */
    function formatValue(value, unit) {
        if (value == null) {
            return 'Нет данных';
        }
        return `${value} ${unit}`.trim();
    }

    /** Загружает и отображает продукт. */
    async function load() {
        try {
            const data = await FoodLensAPI.getProduct(barcode);
            productData = data;
            render(data);
        } catch (err) {
            const title = err.code === 'not_found' ? 'Продукт не найден' : 'Ошибка загрузки';
            showError(title, err.message || 'Не удалось получить данные о продукте.');
        }
    }

    /** Отрисовывает карточку продукта. */
    function render(data) {
        el('productSkeleton').hidden = true;
        el('productError').hidden = true;
        el('productContent').hidden = false;

        setText('productName', data.name || 'Без названия');
        setText('productBrand', data.brand || 'Бренд не указан');
        setText('productBarcode', data.barcode);
        setText('productQuantity', data.quantity || 'Не указано');

        // Фото
        const img = el('productImage');
        const placeholder = el('productImagePlaceholder');
        if (data.image_url) {
            img.src = data.image_url;
            img.hidden = false;
            placeholder.hidden = true;
            img.addEventListener('error', () => {
                img.hidden = true;
                placeholder.hidden = false;
            });
        } else {
            img.hidden = true;
            placeholder.hidden = false;
        }

        renderScores(data);
        renderNutrients(data);
        renderIngredients(data);
        renderAdditives(data);
        renderAllergens(data);
        renderLabels(data);
        renderAnalysis(data);
        renderFavoritesState(data);

        // Диаграмма БЖУ
        if (window.FoodLensCharts) {
            FoodLensCharts.macroDonut('macroChart', data.nutrients || {});
        }

        FoodLens.renderIcons();
    }

    /** Nutri-Score и NOVA. */
    function renderScores(data) {
        const nsScale = el('nutriscoreScale');
        nsScale.innerHTML = '';
        const grades = ['a', 'b', 'c', 'd', 'e'];
        grades.forEach((grade) => {
            const div = document.createElement('div');
            div.className = `grade grade-${grade}`;
            div.textContent = grade.toUpperCase();
            if (data.nutriscore_grade === grade) {
                div.classList.add('active');
            }
            nsScale.appendChild(div);
        });
        if (!data.nutriscore_grade) {
            el('nutriscoreBlock').classList.add('muted');
        }

        const novaScale = el('novaScale');
        novaScale.innerHTML = '';
        [1, 2, 3, 4].forEach((group) => {
            const div = document.createElement('div');
            div.className = `grade grade-${group}`;
            div.textContent = group;
            if (Number(data.nova_group) === group) {
                div.classList.add('active');
            }
            novaScale.appendChild(div);
        });

        // Пояснение к единице измерения
        const basis = data.basis_unit;
        const noteEl = el('basisNote');
        if (basis) {
            noteEl.textContent = `Пищевая ценность указана на 100 ${basis}.`;
        } else {
            noteEl.textContent = 'Единицу измерения пищевой ценности (100 г или 100 мл) определить достоверно не удалось.';
        }
    }

    /** Таблица пищевой ценности и чайные ложки сахара. */
    function renderNutrients(data) {
        const fields = [
            ['energy_kcal_100g', 'Калорийность', 'ккал'],
            ['proteins_100g', 'Белки', 'г'],
            ['fat_100g', 'Жиры', 'г'],
            ['saturated_fat_100g', 'Насыщенные жиры', 'г'],
            ['carbohydrates_100g', 'Углеводы', 'г'],
            ['sugars_100g', 'Сахар', 'г'],
            ['salt_100g', 'Соль', 'г'],
            ['fiber_100g', 'Клетчатка', 'г'],
        ];
        const table = el('nutrientTable');
        table.innerHTML = '';
        fields.forEach(([key, label, unit]) => {
            const value = (data.nutrients || {})[key];
            const tr = document.createElement('tr');
            const td1 = document.createElement('td');
            td1.textContent = label;
            const td2 = document.createElement('td');
            td2.textContent = formatValue(value, unit);
            tr.appendChild(td1);
            tr.appendChild(td2);
            table.appendChild(tr);
        });

        // Чайные ложки сахара (приблизительно: сахар / 4)
        const sugar = (data.nutrients || {}).sugars_100g;
        const sugarBlock = el('sugarTeaspoons');
        if (sugar != null) {
            const teaspoons = (sugar / 4).toFixed(1);
            setText(
                'sugarTeaspoonsText',
                `Это примерно ${teaspoons} чайных ложек сахара на 100 ${data.basis_unit || 'г'} (приблизительная оценка).`
            );
            sugarBlock.hidden = false;
        } else {
            sugarBlock.hidden = true;
        }
    }

    function renderIngredients(data) {
        setText('productIngredients', data.ingredients_text || 'Нет данных');
    }

    function renderAdditives(data) {
        const container = el('additivesList');
        container.innerHTML = '';
        if (!data.additives || data.additives.length === 0) {
            container.innerHTML = '<p class="muted-note">Пищевые добавки не указаны в данных продукта.</p>';
            return;
        }
        const list = document.createElement('div');
        list.className = 'additive-list';
        data.additives.forEach((additive) => {
            const item = document.createElement('div');
            item.className = 'additive-item';
            const strong = document.createElement('strong');
            strong.textContent = additive.code;
            item.appendChild(strong);
            const small = document.createElement('small');
            small.textContent = additive.description || 'Подробных сведений нет';
            item.appendChild(small);
            list.appendChild(item);
        });
        container.appendChild(list);
        container.appendChild(makeNote(
            'Пищевые добавки не классифицируются как безусловно вредные. Информация носит справочный характер.'
        ));
    }

    function renderAllergens(data) {
        const container = el('allergensBlock');
        container.innerHTML = '';
        const allergens = data.allergens_tags || [];
        const traces = data.traces_tags || [];

        if (allergens.length === 0 && traces.length === 0) {
            container.innerHTML = '<p class="muted-note">Сведения об аллергенах отсутствуют. Проверьте состав на упаковке.</p>';
            return;
        }

        if (allergens.length) {
            container.appendChild(makeTagGroup('Содержит:', allergens, 'danger'));
        }
        if (traces.length) {
            container.appendChild(makeTagGroup('Возможные следы:', traces, 'warning'));
        }
        container.appendChild(makeNote(
            'Отсутствие аллергена в базе не гарантирует его отсутствие в продукте.'
        ));
    }

    /** Преобразует тег вида "en:milk" в понятное русское название. */
    function prettifyTag(tag) {
        const code = tag.replace(/^[a-z]{2}:/, '');
        const map = {
            milk: 'Молоко', eggs: 'Яйца', gluten: 'Глютен', peanuts: 'Арахис',
            nuts: 'Орехи', soybeans: 'Соя', fish: 'Рыба', molluscs: 'Моллюски',
            crustaceans: 'Ракообразные', mustard: 'Горчица', 'sesame-seeds': 'Кунжут',
            celery: 'Сельдерей', lupin: 'Люпин',
            'sulphur-dioxide-and-sulphites': 'Сульфиты',
        };
        return map[code] || code.replace(/-/g, ' ');
    }

    function makeTagGroup(label, tags, cls) {
        const wrap = document.createElement('div');
        const lbl = document.createElement('p');
        lbl.className = 'muted-note';
        lbl.textContent = label;
        wrap.appendChild(lbl);
        const list = document.createElement('div');
        list.className = 'tag-list';
        tags.forEach((tag) => {
            const span = document.createElement('span');
            span.className = `tag ${cls}`;
            span.textContent = prettifyTag(tag);
            list.appendChild(span);
        });
        wrap.appendChild(list);
        wrap.style.marginBottom = '0.75rem';
        return wrap;
    }

    function renderLabels(data) {
        const container = el('labelsBlock');
        container.innerHTML = '';
        const labels = data.labels_tags || [];
        if (labels.length === 0) {
            container.innerHTML = '<p class="muted-note">Отметки и сертификаты не указаны.</p>';
            return;
        }
        const list = document.createElement('div');
        list.className = 'tag-list';
        labels.forEach((tag) => {
            const span = document.createElement('span');
            span.className = 'tag';
            span.textContent = prettifyTag(tag);
            list.appendChild(span);
        });
        container.appendChild(list);
    }

    /** Персональный анализ. */
    function renderAnalysis(data) {
        const section = el('analysisSection');
        const list = el('analysisList');
        list.innerHTML = '';
        const analysis = data.analysis || [];
        if (analysis.length === 0) {
            section.hidden = true;
            return;
        }
        section.hidden = false;

        const icons = { ok: 'check-circle-2', warning: 'alert-triangle', check: 'help-circle', unknown: 'circle-help' };
        analysis.forEach((item) => {
            const div = document.createElement('div');
            div.className = `analysis-item ${item.level}`;
            const icon = document.createElement('i');
            icon.setAttribute('data-lucide', icons[item.level] || 'info');
            div.appendChild(icon);
            const body = document.createElement('div');
            const strong = document.createElement('strong');
            strong.textContent = item.title;
            body.appendChild(strong);
            const p = document.createElement('p');
            p.textContent = item.message + (item.detail ? ` ${item.detail}` : '');
            body.appendChild(p);
            div.appendChild(body);
            list.appendChild(div);
        });
    }

    function makeNote(text) {
        const p = document.createElement('p');
        p.className = 'muted-note';
        p.style.marginTop = '0.75rem';
        p.textContent = text;
        return p;
    }

    // ---------- Избранное ----------
    function renderFavoritesState(data) {
        const btn = el('btnFavorite');
        if (!btn) {
            return;
        }
        // Начальное состояние берётся из ответа API (is_favorite)
        btn.dataset.favorite = data.is_favorite ? 'true' : 'false';
        btn.querySelector('span').textContent = data.is_favorite ? 'В избранном' : 'В избранное';
    }

    function initFavorite() {
        const btn = el('btnFavorite');
        if (!btn) {
            return;
        }
        btn.addEventListener('click', async () => {
            if (!FoodLensAPI.isAuthenticated()) {
                FoodLens.toast('Войдите, чтобы добавлять продукты в избранное.', 'warning');
                return;
            }
            const isFav = btn.dataset.favorite === 'true';
            btn.disabled = true;
            try {
                if (isFav) {
                    await FoodLensAPI.removeFavorite(barcode);
                    btn.dataset.favorite = 'false';
                    btn.querySelector('span').textContent = 'В избранное';
                    FoodLens.toast('Продукт удалён из избранного.');
                } else {
                    await FoodLensAPI.addFavorite(barcode);
                    btn.dataset.favorite = 'true';
                    btn.querySelector('span').textContent = 'В избранном';
                    FoodLens.toast('Продукт добавлен в избранное.');
                }
            } catch (err) {
                FoodLens.toast(err.message || 'Не удалось выполнить действие.', 'error');
            } finally {
                btn.disabled = false;
            }
        });
    }

    // ---------- Дневник ----------
    function initDiary() {
        const btn = el('btnDiary');
        const modal = el('diaryModal');
        const form = el('diaryForm');
        if (!btn || !modal) {
            return;
        }

        btn.addEventListener('click', () => {
            if (!FoodLensAPI.isAuthenticated()) {
                FoodLens.toast('Войдите, чтобы вести дневник питания.', 'warning');
                return;
            }
            // Значение по умолчанию — текущее время
            const now = new Date();
            now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
            el('diaryDate').value = now.toISOString().slice(0, 16);
            modal.hidden = false;
        });

        form.addEventListener('submit', async (event) => {
            event.preventDefault();
            const submitBtn = el('diarySubmit');
            submitBtn.disabled = true;
            try {
                await FoodLensAPI.addDiary({
                    barcode,
                    amount: el('diaryAmount').value,
                    unit: el('diaryUnit').value,
                    eaten_at: el('diaryDate').value,
                    meal_type: el('diaryMeal').value,
                });
                modal.hidden = true;
                FoodLens.toast('Запись добавлена в дневник питания.');
            } catch (err) {
                FoodLens.toast(err.message || 'Не удалось добавить запись.', 'error');
            } finally {
                submitBtn.disabled = false;
            }
        });
    }

    // ---------- Сравнение ----------
    function initCompare() {
        const btn = el('btnCompare');
        if (!btn) {
            return;
        }
        btn.addEventListener('click', () => {
            let stored = [];
            try {
                stored = JSON.parse(localStorage.getItem('foodlens-compare') || '[]');
            } catch (e) { stored = []; }
            if (!stored.includes(barcode) && stored.length < 3) {
                stored.push(barcode);
                localStorage.setItem('foodlens-compare', JSON.stringify(stored));
                FoodLens.toast('Продукт добавлен к сравнению.');
            } else if (stored.includes(barcode)) {
                FoodLens.toast('Продукт уже в списке сравнения.', 'warning');
            } else {
                FoodLens.toast('В сравнении уже 3 продукта.', 'warning');
                return;
            }
            window.location.href = '/comparison/';
        });
    }

    // ---------- Альтернативы ----------
    async function loadAlternatives(criterion) {
        currentCriterion = criterion;
        const section = el('alternativesSection');
        const list = el('alternativesList');
        section.hidden = false;
        list.innerHTML = '<div class="skeleton-line"></div><div class="skeleton-line short"></div>';
        try {
            const data = await FoodLensAPI.getAlternatives(barcode, criterion);
            renderAlternatives(data.alternatives || []);
        } catch (err) {
            list.innerHTML = '';
            const p = document.createElement('p');
            p.className = 'muted-note';
            p.textContent = err.message || 'Не удалось найти альтернативы.';
            list.appendChild(p);
        }
    }

    function renderAlternatives(alternatives) {
        const list = el('alternativesList');
        list.innerHTML = '';
        if (alternatives.length === 0) {
            const p = document.createElement('p');
            p.className = 'muted-note';
            p.textContent = 'Подходящих альтернатив не найдено.';
            list.appendChild(p);
            return;
        }
        alternatives.forEach((alt) => {
            const card = document.createElement('article');
            card.className = 'alt-card';

            if (alt.image_url) {
                const img = document.createElement('img');
                img.src = alt.image_url;
                img.alt = '';
                img.loading = 'lazy';
                card.appendChild(img);
            } else {
                const ph = document.createElement('div');
                ph.className = 'image-placeholder';
                ph.style.height = '120px';
                ph.innerHTML = '<i data-lucide="package"></i>';
                card.appendChild(ph);
            }

            const body = document.createElement('div');
            body.className = 'alt-body';

            const name = document.createElement('strong');
            name.textContent = alt.name || 'Без названия';
            body.appendChild(name);

            const brand = document.createElement('small');
            brand.className = 'muted-note';
            brand.textContent = alt.brand || 'Бренд не указан';
            body.appendChild(brand);

            const value = document.createElement('span');
            value.textContent = `${currentCriterion === 'nutriscore' ? 'Nutri-Score: ' : ''}${alt.value_display}`;
            body.appendChild(value);

            if (alt.diff_pct != null) {
                const diff = document.createElement('span');
                const better = currentCriterion === 'protein' ? alt.diff_abs > 0 : alt.diff_abs < 0;
                diff.className = `alt-diff ${better ? 'better' : 'worse'}`;
                diff.textContent = `Разница: ${alt.diff_abs > 0 ? '+' : ''}${alt.diff_abs} (${alt.diff_pct > 0 ? '+' : ''}${alt.diff_pct}%)`;
                body.appendChild(diff);
            }

            const actions = document.createElement('div');
            actions.className = 'product-card-actions';
            const openLink = document.createElement('a');
            openLink.className = 'btn btn-ghost btn-sm';
            openLink.href = `/product/${encodeURIComponent(alt.code)}/`;
            openLink.textContent = 'Открыть';
            actions.appendChild(openLink);

            const cmpBtn = document.createElement('button');
            cmpBtn.className = 'btn btn-ghost btn-sm';
            cmpBtn.type = 'button';
            cmpBtn.textContent = 'К сравнению';
            cmpBtn.addEventListener('click', () => {
                let stored = [];
                try { stored = JSON.parse(localStorage.getItem('foodlens-compare') || '[]'); } catch (e) { stored = []; }
                if (!stored.includes(barcode) && stored.length < 3) { stored.push(barcode); }
                if (!stored.includes(alt.code) && stored.length < 3) {
                    stored.push(alt.code);
                    localStorage.setItem('foodlens-compare', JSON.stringify(stored));
                    window.location.href = '/comparison/';
                } else {
                    FoodLens.toast('Не удалось добавить к сравнению (достигнут лимит).', 'warning');
                }
            });
            actions.appendChild(cmpBtn);
            body.appendChild(actions);

            card.appendChild(body);
            list.appendChild(card);
        });
        FoodLens.renderIcons();
    }

    function initAlternatives() {
        const btn = el('btnAlternatives');
        if (btn) {
            btn.addEventListener('click', () => loadAlternatives(currentCriterion));
        }
        document.querySelectorAll('#criterionTabs .chip').forEach((chip) => {
            chip.addEventListener('click', () => {
                document.querySelectorAll('#criterionTabs .chip').forEach((c) => c.classList.remove('active'));
                chip.classList.add('active');
                loadAlternatives(chip.dataset.criterion);
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        initFavorite();
        initDiary();
        initCompare();
        initAlternatives();
        load();
    });
})();
