/* ==========================================================================
   FoodLens — логика главной страницы.
   Ручной поиск по штрихкоду и загрузка фотографии штрихкода.
   ========================================================================== */

(() => {
    /** Валидация контрольной цифры EAN/UPC. */
    function checkDigitEan(code) {
        const body = code.slice(0, -1);
        let sum = 0;
        for (let i = 0; i < body.length; i++) {
            const digit = parseInt(body[body.length - 1 - i], 10);
            sum += digit * (i % 2 === 0 ? 3 : 1);
        }
        return (10 - (sum % 10)) % 10;
    }

    function upceToUpca(upce) {
        const ns = upce[0];
        const body = upce.slice(1, 7);
        const check = upce[7];
        const last = body[5];
        let manufacturer, product;
        if ('012'.includes(last)) {
            manufacturer = body.slice(0, 2) + last + '00';
            product = '00' + body.slice(2, 5);
        } else if (last === '3') {
            manufacturer = body.slice(0, 3) + '00';
            product = '000' + body.slice(3, 5);
        } else if (last === '4') {
            manufacturer = body.slice(0, 4) + '0';
            product = '0000' + body[4];
        } else {
            manufacturer = body.slice(0, 5);
            product = '0000' + last;
        }
        return ns + manufacturer + product + check;
    }

    function validateBarcode(raw) {
        const code = String(raw || '').replace(/\D/g, '');
        if (!code) {
            return { ok: false, message: 'Введите штрихкод.' };
        }
        if (code.length === 13 || code.length === 12) {
            if (checkDigitEan(code) !== parseInt(code.slice(-1), 10)) {
                return { ok: false, message: 'Неверная контрольная цифра штрихкода.' };
            }
            return { ok: true, code };
        }
        if (code.length === 8) {
            if (checkDigitEan(code) === parseInt(code.slice(-1), 10)) {
                return { ok: true, code };
            }
            if ('01'.includes(code[0])) {
                const upca = upceToUpca(code);
                if (checkDigitEan(upca) === parseInt(upca.slice(-1), 10)) {
                    return { ok: true, code };
                }
            }
            return { ok: false, message: 'Неверная контрольная цифра штрихкода.' };
        }
        return { ok: false, message: 'Поддерживаются EAN-13, EAN-8, UPC-A, UPC-E.' };
    }

    async function resolveBarcode(code, method, hintEl) {
        const validation = validateBarcode(code);
        if (!validation.ok) {
            hintEl.textContent = validation.message;
            FoodLens.toast(validation.message, 'error');
            return;
        }
        hintEl.textContent = 'Проверяем продукт…';
        try {
            await FoodLensAPI.getProduct(validation.code, method);
            window.location.href = `/product/${encodeURIComponent(validation.code)}/?method=${method}`;
        } catch (err) {
            hintEl.textContent = err.message || 'Продукт не найден.';
            FoodLens.toast(err.message || 'Продукт не найден.', 'error');
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        const form = document.getElementById('manualSearchForm');
        const input = document.getElementById('manualBarcode');
        const hint = document.getElementById('manualHint');

        if (form) {
            form.addEventListener('submit', (event) => {
                event.preventDefault();
                resolveBarcode(input.value, 'manual', hint);
            });
        }

        // Загрузка фото с главной: распознаём штрихкод прямо в браузере
        const photoInput = document.getElementById('heroPhotoInput');
        if (photoInput) {
            photoInput.addEventListener('change', () => {
                const file = photoInput.files && photoInput.files[0];
                if (!file) {
                    return;
                }
                if (!file.type.startsWith('image/')) {
                    FoodLens.toast('Выберите файл изображения.', 'error');
                    return;
                }
                if (file.size > 5 * 1024 * 1024) {
                    FoodLens.toast('Файл слишком большой (максимум 5 МБ).', 'error');
                    return;
                }
                if (!window.Html5Qrcode) {
                    hint.textContent = 'Библиотека распознавания не загружена.';
                    return;
                }
                // Контейнер вне экрана для разбора изображения
                let temp = document.getElementById('hero-reader-temp');
                if (!temp) {
                    temp = document.createElement('div');
                    temp.id = 'hero-reader-temp';
                    temp.style.position = 'fixed';
                    temp.style.left = '-10000px';
                    temp.style.top = '0';
                    document.body.appendChild(temp);
                }
                hint.textContent = 'Распознаём штрихкод на фотографии…';
                const scanner = new Html5Qrcode('hero-reader-temp', { verbose: false });
                scanner
                    .scanFile(file, false)
                    .then((decodedText) => {
                        scanner.clear().catch(() => {});
                        resolveBarcode(decodedText, 'photo', hint);
                    })
                    .catch(() => {
                        scanner.clear().catch(() => {});
                        hint.textContent = 'Не удалось распознать штрихкод. Попробуйте другое изображение.';
                        FoodLens.toast('Штрихкод не распознан на фотографии.', 'error');
                    });
            });
        }
    });
})();
