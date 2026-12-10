/* ==========================================================================
   FoodLens — сканер штрихкодов.
   Три способа: камера (html5-qrcode), фотография, ручной ввод.
   Форматы: EAN-13, EAN-8, UPC-A, UPC-E. Штрихкод хранится строкой.
   ========================================================================== */

(() => {
    const MAX_IMAGE_BYTES = 5 * 1024 * 1024; // 5 МБ
    let html5QrCode = null;
    let isScanning = false;
    let lastScanned = null;
    let lastScannedAt = 0;

    /** Проверяет контрольную цифру EAN-13 / EAN-8 / UPC-A. */
    function checkDigitEan(code) {
        const body = code.slice(0, -1);
        let sum = 0;
        for (let i = 0; i < body.length; i++) {
            const digit = parseInt(body[body.length - 1 - i], 10);
            sum += digit * (i % 2 === 0 ? 3 : 1);
        }
        return (10 - (sum % 10)) % 10;
    }

    /** Разворачивает UPC-E в UPC-A для проверки контрольной цифры. */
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

    /** Валидирует штрихкод на клиенте (сервер проверяет повторно). */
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

    /** Переходит к карточке продукта после успешного получения данных. */
    function openProduct(code, method) {
        window.location.href = `/product/${encodeURIComponent(code)}/?method=${method}`;
    }

    /** Проверяет продукт на сервере и открывает карточку. */
    async function resolveBarcode(code, method, hintEl, loadingEl) {
        const validation = validateBarcode(code);
        if (!validation.ok) {
            if (hintEl) {
                hintEl.textContent = validation.message;
            }
            FoodLens.toast(validation.message, 'error');
            return;
        }

        // Защита от повторного срабатывания сканера в течение 3 секунд
        const now = Date.now();
        if (lastScanned === validation.code && now - lastScannedAt < 3000) {
            return;
        }
        lastScanned = validation.code;
        lastScannedAt = now;

        if (loadingEl) {
            loadingEl.hidden = false;
        }
        try {
            await FoodLensAPI.getProduct(validation.code, method);
            openProduct(validation.code, method);
        } catch (err) {
            if (loadingEl) {
                loadingEl.hidden = true;
            }
            lastScanned = null;
            const message = err.message || 'Не удалось получить данные о продукте.';
            if (hintEl) {
                hintEl.textContent = message;
            }
            FoodLens.toast(message, 'error');
        }
    }

    /** Инициализация вкладок. */
    function initTabs() {
        const tabs = document.querySelectorAll('.tab-btn');
        const panels = document.querySelectorAll('.tab-panel');
        tabs.forEach((tab) => {
            tab.addEventListener('click', () => {
                tabs.forEach((t) => t.classList.remove('active'));
                panels.forEach((p) => p.classList.remove('active'));
                tab.classList.add('active');
                const panel = document.querySelector(`[data-panel="${tab.dataset.tab}"]`);
                if (panel) {
                    panel.classList.add('active');
                }
                if (tab.dataset.tab !== 'camera') {
                    stopCamera();
                }
            });
        });
    }

    /** Загружает список доступных камер. */
    async function loadCameras() {
        const select = document.getElementById('cameraSelect');
        if (!select || !window.Html5Qrcode) {
            return;
        }
        try {
            const cameras = await Html5Qrcode.getCameras();
            select.innerHTML = '';
            if (!cameras || cameras.length === 0) {
                const opt = document.createElement('option');
                opt.textContent = 'Камеры не найдены';
                select.appendChild(opt);
                return;
            }
            cameras.forEach((camera, index) => {
                const opt = document.createElement('option');
                opt.value = camera.id;
                opt.textContent = camera.label || `Камера ${index + 1}`;
                // Предпочитаем заднюю камеру смартфона
                if (/back|rear|environment/i.test(camera.label || '')) {
                    opt.selected = true;
                }
                select.appendChild(opt);
            });
        } catch (err) {
            const opt = document.createElement('option');
            opt.textContent = 'Нет доступа к списку камер';
            select.appendChild(opt);
        }
    }

    /** Запускает сканирование камерой. */
    async function startCamera() {
        const statusEl = document.getElementById('cameraStatus');
        const overlay = document.getElementById('scanOverlay');
        const select = document.getElementById('cameraSelect');

        if (!window.Html5Qrcode) {
            statusEl.textContent = 'Библиотека сканирования не загружена.';
            FoodLens.toast('Не удалось загрузить библиотеку сканирования.', 'error');
            return;
        }

        if (isScanning) {
            return;
        }

        const cameraId = select && select.value ? select.value : { facingMode: 'environment' };

        try {
            html5QrCode = new Html5Qrcode('reader', { verbose: false });
            const config = { fps: 10, qrbox: { width: 260, height: 160 } };

            await html5QrCode.start(
                cameraId,
                config,
                (decodedText) => {
                    // Успешное распознавание
                    statusEl.textContent = `Распознан штрихкод: ${decodedText}`;
                    const validation = validateBarcode(decodedText);
                    if (validation.ok) {
                        stopCamera();
                        resolveBarcode(
                            decodedText,
                            'camera',
                            document.getElementById('scannerHint'),
                            document.getElementById('scannerLoading')
                        );
                    } else {
                        statusEl.textContent = 'Штрихкод распознан, но не прошёл проверку. Попробуйте снова.';
                    }
                },
                () => { /* кадр без кода — игнорируем */ }
            );

            isScanning = true;
            overlay.hidden = false;
            document.getElementById('startCamera').disabled = true;
            document.getElementById('stopCamera').disabled = false;
            statusEl.textContent = 'Наведите камеру на штрихкод…';
        } catch (err) {
            isScanning = false;
            const message = String(err && err.message ? err.message : err);
            if (/permission|denied|notallowed/i.test(message)) {
                statusEl.textContent = 'Доступ к камере запрещён. Разрешите доступ в настройках браузера.';
            } else if (/notfound|no camera|requested device/i.test(message)) {
                statusEl.textContent = 'Камера не найдена. Используйте загрузку фото или ручной ввод.';
            } else {
                statusEl.textContent = 'Не удалось запустить камеру. Используйте фото или ручной ввод.';
            }
            FoodLens.toast('Камера недоступна. Воспользуйтесь фотографией или ручным вводом.', 'warning');
        }
    }

    /** Останавливает камеру и освобождает устройство. */
    async function stopCamera() {
        const statusEl = document.getElementById('cameraStatus');
        const overlay = document.getElementById('scanOverlay');
        if (html5QrCode && isScanning) {
            try {
                await html5QrCode.stop();
                html5QrCode.clear();
            } catch (err) { /* уже остановлена */ }
        }
        isScanning = false;
        if (overlay) {
            overlay.hidden = true;
        }
        const startBtn = document.getElementById('startCamera');
        const stopBtn = document.getElementById('stopCamera');
        if (startBtn) {
            startBtn.disabled = false;
        }
        if (stopBtn) {
            stopBtn.disabled = true;
        }
        if (statusEl && statusEl.textContent.startsWith('Наведите')) {
            statusEl.textContent = 'Камера остановлена.';
        }
    }

    /** Обработка загруженной фотографии штрихкода в браузере. */
    async function handlePhoto(file) {
        const statusEl = document.getElementById('photoStatus');
        const preview = document.getElementById('photoPreview');
        const previewImg = document.getElementById('photoPreviewImg');

        if (!file) {
            return;
        }
        if (!file.type.startsWith('image/')) {
            statusEl.textContent = 'Неподдерживаемый формат файла. Выберите изображение.';
            FoodLens.toast('Неподдерживаемый формат файла.', 'error');
            return;
        }
        if (file.size > MAX_IMAGE_BYTES) {
            statusEl.textContent = 'Файл слишком большой. Максимальный размер — 5 МБ.';
            FoodLens.toast('Файл слишком большой (максимум 5 МБ).', 'error');
            return;
        }

        const reader = new FileReader();
        reader.onload = (event) => {
            previewImg.src = event.target.result;
            preview.hidden = false;
        };
        reader.readAsDataURL(file);

        statusEl.textContent = 'Распознаём штрихкод на фотографии…';
        if (!window.Html5Qrcode) {
            statusEl.textContent = 'Библиотека сканирования не загружена.';
            return;
        }

        try {
            const scanner = new Html5Qrcode('reader-photo-temp', { verbose: false });
            const decodedText = await scanner.scanFile(file, false);
            await scanner.clear();
            statusEl.textContent = `Распознан штрихкод: ${decodedText}`;
            resolveBarcode(
                decodedText,
                'photo',
                document.getElementById('scannerHint'),
                document.getElementById('scannerLoading')
            );
        } catch (err) {
            statusEl.textContent = 'Не удалось распознать штрихкод на фотографии. Попробуйте другое изображение.';
            FoodLens.toast('Штрихкод не распознан на фотографии.', 'error');
        }
    }

    function initPhoto() {
        const dropzone = document.getElementById('photoDropzone');
        const input = document.getElementById('photoInput');
        if (!dropzone || !input) {
            return;
        }
        // Контейнер для сканирования файла. Размещаем вне экрана (не display:none),
        // чтобы html5-qrcode мог отрисовать кадр при разборе изображения.
        const temp = document.createElement('div');
        temp.id = 'reader-photo-temp';
        temp.style.position = 'fixed';
        temp.style.left = '-10000px';
        temp.style.top = '0';
        temp.style.width = '320px';
        temp.style.height = '240px';
        document.body.appendChild(temp);

        dropzone.addEventListener('click', () => input.click());
        input.addEventListener('change', () => {
            if (input.files && input.files[0]) {
                handlePhoto(input.files[0]);
            }
        });
        ['dragover', 'dragenter'].forEach((evt) => {
            dropzone.addEventListener(evt, (e) => {
                e.preventDefault();
                dropzone.classList.add('dragover');
            });
        });
        ['dragleave', 'drop'].forEach((evt) => {
            dropzone.addEventListener(evt, (e) => {
                e.preventDefault();
                dropzone.classList.remove('dragover');
            });
        });
        dropzone.addEventListener('drop', (e) => {
            if (e.dataTransfer.files && e.dataTransfer.files[0]) {
                handlePhoto(e.dataTransfer.files[0]);
            }
        });
    }

    function initManual() {
        const form = document.getElementById('manualForm');
        const input = document.getElementById('scannerBarcode');
        const hint = document.getElementById('scannerHint');
        const loading = document.getElementById('scannerLoading');
        if (form) {
            form.addEventListener('submit', (e) => {
                e.preventDefault();
                resolveBarcode(input.value, 'manual', hint, loading);
            });
        }
        // Кнопки-примеры
        document.querySelectorAll('.chip[data-barcode]').forEach((btn) => {
            btn.addEventListener('click', () => {
                input.value = btn.dataset.barcode;
                resolveBarcode(btn.dataset.barcode, 'manual', hint, loading);
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        initTabs();
        initPhoto();
        initManual();
        loadCameras();

        const startBtn = document.getElementById('startCamera');
        const stopBtn = document.getElementById('stopCamera');
        if (startBtn) {
            startBtn.addEventListener('click', startCamera);
        }
        if (stopBtn) {
            stopBtn.addEventListener('click', stopCamera);
        }

        // Освобождаем камеру при уходе со страницы
        window.addEventListener('beforeunload', () => {
            if (isScanning && html5QrCode) {
                html5QrCode.stop().catch(() => {});
            }
        });
    });
})();
