/* Matreshka Helper — логика ПК-интерфейса (Milestone 3). */

(function () {
    'use strict';

    const POLL_INTERVAL_MS = 3000;

    const els = {
        sessionName: document.getElementById('session-name'),
        qrImage: document.getElementById('qr-image'),
        mobileUrl: document.getElementById('mobile-url'),
        newSessionBtn: document.getElementById('new-session-btn'),
        ttlInput: document.getElementById('ttl-input'),
        ttlDecBtn: document.getElementById('ttl-dec-btn'),
        ttlIncBtn: document.getElementById('ttl-inc-btn'),
        autoDeleteDisabled: document.getElementById('auto-delete-disabled'),
        apiKeyLabel: document.getElementById('api-key-label'),
        apiKeyInput: document.getElementById('api-key-input'),
        apiKeyHint: document.getElementById('api-key-hint'),
        saveSettingsBtn: document.getElementById('save-settings-btn'),
        settingsFeedback: document.getElementById('settings-feedback'),
        feedTitle: document.getElementById('feed-title'),
        feedList: document.getElementById('feed-list'),
        refreshBtn: document.getElementById('refresh-btn'),
        uploadAllBtn: document.getElementById('upload-all-btn'),
        modal: document.getElementById('viewer-modal'),
        modalImage: document.getElementById('viewer-image'),
        modalVideo: document.getElementById('viewer-video'),
        toast: document.getElementById('toast'),
        drawerWrapper: document.getElementById('drawer-wrapper'),
        drawerTab: document.getElementById('drawer-tab'),
        phoneDot: document.getElementById('phone-dot'),
        // Milestone 3: конструктор
        tabFillBtn: document.getElementById('tab-fill-btn'),
        tabEditorBtn: document.getElementById('tab-editor-btn'),
        tabFill: document.getElementById('tab-fill'),
        tabEditor: document.getElementById('tab-editor'),
        profNick: document.getElementById('prof-nick'),
        profServer: document.getElementById('prof-server'),
        profFraction: document.getElementById('prof-fraction'),
        profRank: document.getElementById('prof-rank'),
        profVk: document.getElementById('prof-vk'),
        saveProfileBtn: document.getElementById('save-profile-btn'),
        tutorialBtn: document.getElementById('tutorial-btn'),
        dynamicForm: document.getElementById('dynamic-form'),
        buildBtn: document.getElementById('build-btn'),
        previewWrap: document.getElementById('preview-wrap'),
        previewHead: document.getElementById('preview-head'),
        previewToggle: document.getElementById('preview-toggle'),
        bbcodeOutput: document.getElementById('bbcode-output'),
        reportVisualPreview: document.getElementById('report-visual-preview'),
        tplList: document.getElementById('templates-list'),
        newTplBtn: document.getElementById('new-tpl-btn'),
        tplTitleInput: document.getElementById('tpl-title-input'),
        tplContent: document.getElementById('tpl-content'),
        tplVisualPreview: document.getElementById('tpl-visual-preview'),
        templateSearch: document.getElementById('template-search'),
        cheatsheet: document.getElementById('cheatsheet'),
        saveTplBtn: document.getElementById('save-tpl-btn'),
        // Milestone 4.2: обмен шаблонами в JSON
        exportTplBtn: document.getElementById('export-tpl-btn'),
        importTplBtn: document.getElementById('import-tpl-btn'),
        importTplInput: document.getElementById('import-tpl-input'),
        // Milestone 4.3: аккордеон «Автоподстановка» и кастомные теги
        autofillCard: document.getElementById('autofill-card'),
        autofillHeader: document.getElementById('autofill-header'),
        autofillStatus: document.getElementById('autofill-status'),
        addTagBtn: document.getElementById('add-tag-btn'),
        customTagsList: document.getElementById('custom-tags-list'),
        // Milestone 5: версия и автообновления
        versionBadge: document.getElementById('version-badge'),
        updateBtn: document.getElementById('update-btn'),
        // Видеохостинг Яндекс.Диск
        ydFolderInput: document.getElementById('yd-folder-input'),
        ydTokenInput: document.getElementById('yd-token-input'),
        ydToggleTokenBtn: document.getElementById('yd-toggle-token-btn'),
        ydCheckBtn: document.getElementById('yd-check-btn'),
        ydStatus: document.getElementById('yd-status'),
        ydHelpBtn: document.getElementById('yd-help-btn'),
        ydHelpModal: document.getElementById('yd-help-modal'),
        ydHelpCloseBtn: document.getElementById('yd-help-close-btn'),
    };

    let currentFiles = [];      // Последний загруженный список файлов
    let currentSession = null;  // Текущая сессия
    let toastTimer = null;

    // v1.1.0: контейнер прокрутки левой рабочей зоны — на нём ставим класс
    // .drawer-collapsed (увеличенный верхний отступ под закреплённую пилюлю),
    // а также слушаем его скролл, чтобы закрывать меню подсказок тегов.
    const workContent = document.querySelector('.work-content');

    // Состояние конструктора (Milestone 3)
    let templates = [];
    let activeTemplate = null;
    let slotAssignments = {};   // {название_слота: [имена файлов]}
    let activeSlotTitle = null;
    let textValues = {};        // {название поля: значение}
    let editingTemplateId = null;

    /* ---------- Утилиты ---------- */

    async function fetchJSON(url, options) {
        const response = await fetch(url, options);
        if (!response.ok) {
            let detail = 'Ошибка запроса';
            try {
                const body = await response.json();
                if (body && body.detail) detail = body.detail;
            } catch (_) { /* тело не JSON */ }
            throw new Error(detail);
        }
        return response.json();
    }

    function filesSignature(files) {
        // Компактная строка для сравнения списков (имя, mtime, тип, ссылка, провайдер).
        return files.map(f => [f.filename, f.timestamp, f.media_type || 'image', f.remote_url || '', f.provider || ''].join(':')).join('|');
    }

    function showToast(text, type) {
        els.toast.textContent = text;
        els.toast.className = 'toast' + (type ? ' ' + type : '');
        els.toast.hidden = false;
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { els.toast.hidden = true; }, 7000);
    }

    async function copyText(text) {
        // Clipboard API не работает в http-контексте по IP — с фолбэком.
        try {
            if (navigator.clipboard && window.isSecureContext) {
                await navigator.clipboard.writeText(text);
                return true;
            }
        } catch (_) { /* переходим к фолбэку */ }
        try {
            const area = document.createElement('textarea');
            area.value = text;
            area.style.position = 'fixed';
            area.style.opacity = '0';
            document.body.appendChild(area);
            area.select();
            const ok = document.execCommand('copy');
            document.body.removeChild(area);
            return ok;
        } catch (_) {
            return false;
        }
    }

    function findFile(filename) {
        return currentFiles.find(f => f.filename === filename) || null;
    }

    /* ---------- Кастомные тёмные выпадающие списки (Milestone 4.1) ---------- */

    function createDropdown(containerId, onChange) {
        const container = document.getElementById(containerId);
        container.classList.add('dropdown');

        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'dd-trigger';
        const valueEl = document.createElement('span');
        valueEl.className = 'dd-value';
        const arrowEl = document.createElement('span');
        arrowEl.className = 'dd-arrow';
        arrowEl.textContent = '\u25BE';
        trigger.appendChild(valueEl);
        trigger.appendChild(arrowEl);

        const menu = document.createElement('div');
        menu.className = 'dd-menu';
        menu.hidden = true;

        container.appendChild(trigger);
        container.appendChild(menu);

        let items = [];
        let currentValue = '';

        function renderMenu() {
            menu.innerHTML = '';
            for (const item of items) {
                const el = document.createElement('div');
                el.className = 'dd-item';
                if (item.value === currentValue) el.classList.add('selected');
                el.textContent = item.label;
                el.addEventListener('click', () => {
                    currentValue = item.value;
                    valueEl.textContent = item.label;
                    close();
                    if (onChange) onChange(currentValue);
                });
                menu.appendChild(el);
            }
        }

        function open() { menu.hidden = false; container.classList.add('open'); }
        function close() { menu.hidden = true; container.classList.remove('open'); }

        trigger.addEventListener('click', (e) => {
            e.stopPropagation();
            if (menu.hidden) open(); else close();
        });
        // Закрытие при клике вне элемента.
        document.addEventListener('click', () => close());

        return {
            setOptions(newItems) {
                items = Array.isArray(newItems) ? newItems.slice() : [];
                renderMenu();
            },
            getValue() { return currentValue; },
            setValue(value) {
                const item = items.find(i => i.value === value);
                if (!item) return;
                currentValue = item.value;
                valueEl.textContent = item.label;
                renderMenu();
            },
        };
    }

    const uploaderDD = createDropdown('uploader-dropdown', onUploaderChange);
    // v1.0.4: список провайдеров передаётся явно — без setOptions() дропдаун
    // пустой, а setValue() не находит совпадение и триггер остаётся без текста.
    uploaderDD.setOptions([
        { value: 'freeimage', label: 'Freeimage.host (рекомендуется)' },
        { value: 'imgbb', label: 'ImgBB' },
        { value: 'imgur', label: 'Imgur' },
    ]);
    // Дефолтное отображение до загрузки настроек, чтобы триггер не был пустым.
    uploaderDD.setValue('freeimage');
    const tplDD = createDropdown('tpl-dropdown', (id) => selectTemplate(id));

    /* ---------- Информация и настройки ---------- */

    // Локальное состояние API-ключей: при переключении хостинга значение
    // текущего поля сохраняется в state предыдущего провайдера.
    const apiKeysState = { freeimage: '', imgbb: '', imgur: '' };
    let currentKeyProvider = 'freeimage';

    const KEY_UI = {
        freeimage: {
            label: 'API ключ Freeimage.host',
            placeholder: 'публичный, уже заполнен',
            hint: 'Работает из коробки, свой ключ не обязателен',
        },
        imgbb: {
            label: 'API ключ ImgBB',
            placeholder: 'Вставьте ключ с https://imgbb.com',
            hint: '',
        },
        imgur: {
            label: 'Client-ID Imgur',
            placeholder: 'Вставьте Client-ID с https://imgur.com',
            hint: '',
        },
    };

    function applyApiKeyField(provider) {
        if (!KEY_UI[provider]) provider = 'freeimage';
        const ui = KEY_UI[provider];
        els.apiKeyLabel.textContent = ui.label;
        els.apiKeyInput.placeholder = ui.placeholder;
        els.apiKeyHint.textContent = ui.hint;
        els.apiKeyInput.value = apiKeysState[provider] || '';
        currentKeyProvider = provider;
    }

    function onUploaderChange(provider) {
        // Сохраняем введённое значение текущего поля в state его провайдера.
        apiKeysState[currentKeyProvider] = els.apiKeyInput.value.trim();
        applyApiKeyField(provider);
    }

    async function loadInfo() {
        try {
            const info = await fetchJSON('/api/info');
            els.sessionName.textContent = info.session;
            currentSession = info.session;
            els.mobileUrl.textContent = info.url;
            if (info.qr_base64) els.qrImage.src = info.qr_base64;

            const s = info.settings || {};
            if (typeof s.cleanup_ttl_hours === 'number') els.ttlInput.value = s.cleanup_ttl_hours;
            // v1.2.0: чекбокс «Не удалять» и блокировка степпера часов.
            els.autoDeleteDisabled.checked = Boolean(s.auto_delete_disabled);
            updateTtlLockState();
            // v1.0.4: активный провайдер подставляется всегда (дефолт — freeimage),
            // а не только при непустом значении в настройках.
            uploaderDD.setValue(s.active_uploader || 'freeimage');
            const keys = s.api_keys || {};
            apiKeysState.freeimage = keys.freeimage || '';
            apiKeysState.imgbb = keys.imgbb || '';
            apiKeysState.imgur = keys.imgur || '';
            // Лейбл/подсказка поля API-ключа синхронизируются с выбранным провайдером.
            applyApiKeyField(uploaderDD.getValue() || 'freeimage');
            // Синхронизация настроек видеохостинга Яндекс.Диск.
            const yd = s.yandex_disk || {};
            els.ydFolderInput.value = yd.folder_name || 'MatreshkaHelper';
            els.ydTokenInput.value = yd.access_token || '';
        } catch (err) {
            els.mobileUrl.textContent = 'Не удалось получить адрес: ' + err.message;
        }
    }

    // v1.2.0: при включённом «Не удалять» степпер часов визуально гаснет
    // (opacity 0.45 + pointer-events none) и становится недоступным.
    function updateTtlLockState() {
        const locked = els.autoDeleteDisabled.checked;
        const stepper = document.getElementById('ttl-stepper');
        if (stepper) {
            stepper.style.opacity = locked ? '0.45' : '';
            stepper.style.pointerEvents = locked ? 'none' : '';
        }
        els.ttlInput.disabled = locked;
        els.ttlDecBtn.disabled = locked;
        els.ttlIncBtn.disabled = locked;
    }

    async function saveSettings() {
        const hours = parseInt(els.ttlInput.value, 10);
        if (!hours || hours < 1) {
            els.settingsFeedback.textContent = 'Введите корректное число часов (от 1).';
            return;
        }
        els.saveSettingsBtn.disabled = true;
        try {
            await fetchJSON('/api/settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    cleanup_ttl_hours: hours,
                    auto_delete_disabled: els.autoDeleteDisabled.checked,
                    active_uploader: uploaderDD.getValue(),
                    api_keys: {
                        freeimage: (apiKeysState.freeimage || '').trim(),
                        imgbb: (apiKeysState.imgbb || '').trim(),
                        imgur: (apiKeysState.imgur || '').trim(),
                    },
                    // Настройки видеохостинга Яндекс.Диск.
                    yandex_disk: {
                        access_token: els.ydTokenInput.value.trim(),
                        folder_name: (els.ydFolderInput.value.trim() || 'MatreshkaHelper').slice(0, 64),
                    },
                }),
            });
            els.settingsFeedback.textContent = 'Настройки сохранены.';
            showToast('Настройки сохранены.', 'ok');
            await loadInfo();
        } catch (err) {
            els.settingsFeedback.textContent = 'Ошибка сохранения: ' + err.message;
            showToast('Не удалось сохранить настройки: ' + err.message, 'error');
        } finally {
            els.saveSettingsBtn.disabled = false;
        }
    }

    async function createNewSession() {
        els.newSessionBtn.disabled = true;
        try {
            const info = await fetchJSON('/api/session/new', { method: 'POST' });
            els.sessionName.textContent = info.session;
            currentSession = info.session;
            els.mobileUrl.textContent = info.url;
            if (info.qr_base64) els.qrImage.src = info.qr_base64;
            await loadFiles(true);
        } catch (err) {
            showToast('Не удалось создать сессию: ' + err.message, 'error');
        } finally {
            els.newSessionBtn.disabled = false;
        }
    }

    /* ---------- Профиль игрока и автоподстановка (Milestone 3 / 4.3) ---------- */

    // Системные имена тегов — зеркало RESERVED_TAG_NAMES на сервере.
    const RESERVED_TAG_NAMES = ['my_nick', 'server', 'fraction', 'rank', 'fraction_rank', 'vk', 'date'];

    function normalizeTagKey(rawKey) {
        return String(rawKey).trim().replace(/^\{+/, '').replace(/\}+$/, '').trim().toLowerCase()
            .replace(/[^a-z0-9_]/g, '');
    }

    function updateAutofillStatus() {
        const nick = els.profNick.value.trim();
        const server = els.profServer.value.trim();
        els.autofillStatus.textContent = nick ? (nick + ' \u2022 ' + (server || '\u2014') + ' сервер') : 'Не заполнено';
    }

    function isAutofillCollapsed() {
        return els.autofillCard.classList.contains('collapsed');
    }

    function setAutofillCollapsed(collapsed) {
        els.autofillCard.classList.toggle('collapsed', collapsed);
        try { localStorage.setItem('mh_autofill_collapsed', collapsed ? '1' : '0'); } catch (_) { /* приватный режим */ }
    }

    function addCustomTagRow(name, value) {
        const row = document.createElement('div');
        row.className = 'custom-tag-row';

        const nameWrap = document.createElement('div');
        nameWrap.className = 'ct-name-wrap';
        const nameInput = document.createElement('input');
        nameInput.className = 'input';
        nameInput.type = 'text';
        nameInput.placeholder = 'имя_тега';
        nameInput.value = name || '';
        const preview = document.createElement('span');
        preview.className = 'ct-preview';
        nameWrap.appendChild(nameInput);
        nameWrap.appendChild(preview);

        function refreshPreview() {
            const key = normalizeTagKey(nameInput.value);
            preview.textContent = key ? '{' + key + '}' : '';
        }
        nameInput.addEventListener('input', () => { refreshPreview(); renderCheatsheet(); });
        refreshPreview();

        const valueInput = document.createElement('input');
        valueInput.className = 'input';
        valueInput.type = 'text';
        valueInput.placeholder = 'Значение для автоподстановки';
        valueInput.value = value || '';

        const delBtn = document.createElement('button');
        delBtn.className = 'ct-delete';
        delBtn.type = 'button';
        delBtn.textContent = '\u00D7';
        delBtn.title = 'Удалить тег';
        delBtn.addEventListener('click', () => { row.remove(); renderCheatsheet(); });

        row.appendChild(nameWrap);
        row.appendChild(valueInput);
        row.appendChild(delBtn);
        els.customTagsList.appendChild(row);
    }

    function renderCustomTags(tags) {
        els.customTagsList.innerHTML = '';
        for (const [key, value] of Object.entries(tags || {})) {
            addCustomTagRow(key, value);
        }
    }

    function collectCustomTags() {
        const tags = {};
        for (const row of els.customTagsList.querySelectorAll('.custom-tag-row')) {
            const nameInput = row.querySelector('input[placeholder="имя_тега"]');
            const valueInput = row.querySelector('input[placeholder="Значение для автоподстановки"]');
            if (!nameInput || !valueInput) continue;
            const key = normalizeTagKey(nameInput.value);
            if (!key || RESERVED_TAG_NAMES.includes(key)) continue;
            tags[key] = valueInput.value.trim();
        }
        return tags;
    }

    async function loadProfile() {
        try {
            const profile = await fetchJSON('/api/profile');
            els.profNick.value = profile.my_nick || '';
            els.profServer.value = profile.server || '';
            els.profFraction.value = profile.fraction || '';
            els.profRank.value = profile.rank || '';
            els.profVk.value = profile.vk_link || '';
            renderCustomTags(profile.custom_tags || {});
            renderCheatsheet();
            updateAutofillStatus();
            // Свёрнут при загрузке, если сохранено свёрнутое состояние
            // либо ник уже заполнен (и явного раскрытия не было).
            let storedCollapsed = null;
            try { storedCollapsed = localStorage.getItem('mh_autofill_collapsed'); } catch (_) { /* приватный режим */ }
            const nickFilled = els.profNick.value.trim() !== '';
            setAutofillCollapsed(storedCollapsed === '1' || (storedCollapsed !== '0' && nickFilled));
        } catch (err) {
            console.error('Не удалось загрузить профиль:', err);
        }
    }

    async function saveProfile() {
        els.saveProfileBtn.disabled = true;
        try {
            await fetchJSON('/api/profile', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    my_nick: els.profNick.value.trim(),
                    server: els.profServer.value.trim(),
                    fraction: els.profFraction.value.trim(),
                    rank: els.profRank.value.trim(),
                    vk_link: els.profVk.value.trim(),
                    custom_tags: collectCustomTags(),
                }),
            });
            updateAutofillStatus();
            // v1.1.0: после сохранения шпаргалка редактора гарантированно
            // обновляется и включает все сохранённые пользовательские теги.
            renderCheatsheet();
            showToast('Данные сохранены.', 'ok');
        } catch (err) {
            showToast('Не удалось сохранить профиль: ' + err.message, 'error');
        } finally {
            els.saveProfileBtn.disabled = false;
        }
    }

    /* ---------- Шаблоны и динамическая форма (Milestone 3) ---------- */

    const TEXT_TAG_RE = /\{text:([^}]+)\}/g;
    const IMG_TAG_RE = /\{img:([^}]+)\}/g;

    // v1.1.1: слова-маркеры длинного текста в названии тега {text:...}.
    const LONG_TEXT_WORDS = ['суть', 'описание', 'текст', 'комментарий',
        'подробн', 'содержание', 'биографи', 'улучшени'];

    function isLongTextField(label) {
        const lower = String(label).toLowerCase();
        return LONG_TEXT_WORDS.some(w => lower.includes(w));
    }

    function extractTags(body, re) {
        const labels = [];
        const rx = new RegExp(re.source, 'g');
        let match;
        while ((match = rx.exec(body)) !== null) {
            if (!labels.includes(match[1])) labels.push(match[1]);
        }
        return labels;
    }

    async function loadTemplates() {
        try {
            const data = await fetchJSON('/api/templates');
            templates = Array.isArray(data.templates) ? data.templates : [];
        } catch (err) {
            console.error('Не удалось загрузить шаблоны:', err);
            templates = [];
        }
        renderTemplateSelect();
        renderEditorList();
    }

    function renderTemplateSelect() {
        const prev = tplDD.getValue();

        if (templates.length === 0) {
            tplDD.setOptions([{ value: '', label: 'Нет шаблонов — создайте в редакторе' }]);
            activeTemplate = null;
            renderDynamicForm();
            return;
        }

        tplDD.setOptions(templates.map(t => ({ value: t.id, label: t.title })));
        const exists = templates.some(t => t.id === prev);
        tplDD.setValue(exists ? prev : templates[0].id);
        selectTemplate(tplDD.getValue());
    }

    function selectTemplate(id) {
        activeTemplate = templates.find(t => t.id === id) || null;
        renderDynamicForm();
    }

    function renderDynamicForm() {
        els.dynamicForm.innerHTML = '';
        textValues = {};
        slotAssignments = {};
        activeSlotTitle = null;

        if (!activeTemplate) {
            const empty = document.createElement('div');
            empty.className = 'chips-empty';
            empty.textContent = 'Выберите шаблон или создайте новый в редакторе.';
            els.dynamicForm.appendChild(empty);
            return;
        }

        // Текстовые поля для всех {text:...}
        // v1.1.1: тип поля определяется по названию тега (регистронезависимо):
        // длинный текст — auto-grow textarea (старт 40px, рост до 360px),
        // всё остальное — компактный однострочный input в стиле карточки
        // «Автоподстановка в шаблоны».
        for (const label of extractTags(activeTemplate.body, TEXT_TAG_RE)) {
            const field = document.createElement('div');
            field.className = 'dyn-field';

            const lab = document.createElement('label');
            lab.textContent = label;

            let control;
            if (isLongTextField(label)) {
                control = document.createElement('textarea');
                control.className = 'input dyn-text-auto';
                control.rows = 1;
                control.placeholder = label;
                control.addEventListener('input', () => {
                    textValues[label] = control.value;
                    // Auto-grow: сброс до стартовой высоты и подстройка под содержимое.
                    control.style.height = '40px';
                    control.style.height = Math.min(control.scrollHeight, 360) + 'px';
                    refreshReportPreview();
                });
            } else {
                control = document.createElement('input');
                control.type = 'text';
                control.className = 'input dyn-input';
                control.placeholder = label;
                control.addEventListener('input', () => {
                    textValues[label] = control.value;
                    refreshReportPreview();
                });
            }

            field.appendChild(lab);
            field.appendChild(control);
            els.dynamicForm.appendChild(field);
        }

        // Слоты для скриншотов для всех {img:...}
        const imgLabels = extractTags(activeTemplate.body, IMG_TAG_RE);
        for (const label of imgLabels) {
            slotAssignments[label] = [];
            const slot = document.createElement('div');
            slot.className = 'slot';
            slot.dataset.slot = label;

            const title = document.createElement('div');
            title.className = 'slot-title';
            title.textContent = label;

            const chips = document.createElement('div');
            chips.className = 'chips';

            slot.appendChild(title);
            slot.appendChild(chips);
            slot.addEventListener('click', () => setActiveSlot(label));

            // Drag-and-Drop: подсветка слота при наведении файла из ленты.
            slot.addEventListener('dragover', (e) => {
                e.preventDefault();
                slot.classList.add('drag-over');
            });
            slot.addEventListener('dragleave', () => {
                slot.classList.remove('drag-over');
            });
            slot.addEventListener('drop', (e) => {
                e.preventDefault();
                slot.classList.remove('drag-over');
                const filename = e.dataTransfer.getData('text/plain');
                if (!filename || !findFile(filename)) return;
                setActiveSlot(label);
                addToActiveSlot(filename);
            });

            els.dynamicForm.appendChild(slot);
        }

        if (imgLabels.length > 0) setActiveSlot(imgLabels[0]);
    }

    function setActiveSlot(label) {
        activeSlotTitle = label;
        for (const slot of els.dynamicForm.querySelectorAll('.slot')) {
            slot.classList.toggle('active', slot.dataset.slot === label);
        }
    }

    function addToActiveSlot(filename) {
        if (!activeSlotTitle) {
            showToast('Сначала выберите шаблон со слотом для скриншотов.', 'error');
            return;
        }
        const list = slotAssignments[activeSlotTitle];
        if (list.includes(filename)) return;
        list.push(filename);
        renderChips(activeSlotTitle);
    }

    function moveChip(label, index, delta) {
        const list = slotAssignments[label] || [];
        const target = index + delta;
        if (target < 0 || target >= list.length) return;
        const tmp = list[index];
        list[index] = list[target];
        list[target] = tmp;
        renderChips(label);
    }

    function removeChip(label, filename) {
        slotAssignments[label] = (slotAssignments[label] || []).filter(n => n !== filename);
        renderChips(label);
    }

    function renderChips(label) {
        const slot = Array.from(els.dynamicForm.querySelectorAll('.slot'))
            .find(s => s.dataset.slot === label);
        if (!slot) return;

        const chipsEl = slot.querySelector('.chips');
        chipsEl.innerHTML = '';

        // Отвязываем файлы, удалённые с диска.
        slotAssignments[label] = (slotAssignments[label] || [])
            .filter(fn => currentFiles.some(f => f.filename === fn));

        if (slotAssignments[label].length === 0) {
            const empty = document.createElement('div');
            empty.className = 'chips-empty';
            empty.textContent = 'Пусто. Кликните «+ В слот» на скриншоте справа.';
            chipsEl.appendChild(empty);
            return;
        }

        slotAssignments[label].forEach((filename, index) => {
            const chip = document.createElement('div');
            chip.className = 'chip';

            const name = document.createElement('span');
            name.className = 'chip-name';
            name.textContent = filename;
            chip.appendChild(name);

            // v1.2.6: видеофайлы в слотах помечаются плашкой VID.
            const chipFile = findFile(filename);
            if (chipFile && chipFile.media_type === 'video') {
                const kind = document.createElement('span');
                kind.className = 'chip-kind';
                kind.textContent = 'VID';
                chip.appendChild(kind);
            }

            const leftBtn = document.createElement('button');
            leftBtn.className = 'chip-btn';
            leftBtn.type = 'button';
            leftBtn.textContent = '\u2190';
            leftBtn.title = 'Сдвинуть влево';
            leftBtn.disabled = index === 0;
            leftBtn.addEventListener('click', (e) => { e.stopPropagation(); moveChip(label, index, -1); });

            const rightBtn = document.createElement('button');
            rightBtn.className = 'chip-btn';
            rightBtn.type = 'button';
            rightBtn.textContent = '\u2192';
            rightBtn.title = 'Сдвинуть вправо';
            rightBtn.disabled = index === slotAssignments[label].length - 1;
            rightBtn.addEventListener('click', (e) => { e.stopPropagation(); moveChip(label, index, 1); });

            const delBtn = document.createElement('button');
            delBtn.className = 'chip-btn';
            delBtn.type = 'button';
            delBtn.textContent = '\u00D7';
            delBtn.title = 'Отвязать';
            delBtn.addEventListener('click', (e) => { e.stopPropagation(); removeChip(label, filename); });

            chip.appendChild(leftBtn);
            chip.appendChild(rightBtn);
            chip.appendChild(delBtn);
            chipsEl.appendChild(chip);
        });
        // v1.2.0: состав слотов изменился — обновляем визуальный предпросмотр.
        refreshReportPreview();
    }

    function renderAllChips() {
        for (const label of Object.keys(slotAssignments)) renderChips(label);
    }

    /* ---------- Сборка BB-кода (Milestone 3) ---------- */

    function formatDate(d) {
        const pad = n => String(n).padStart(2, '0');
        return pad(d.getDate()) + '.' + pad(d.getMonth() + 1) + '.' + d.getFullYear();
    }

    async function buildBBCode() {
        if (!activeTemplate) {
            showToast('Выберите шаблон отчёта.', 'error');
            return;
        }

        els.buildBtn.disabled = true;
        const originalText = els.buildBtn.textContent;
        try {
            // 1. Все привязанные файлы должны быть на фотохостинге.
            const assigned = [];
            for (const list of Object.values(slotAssignments)) {
                for (const fn of list) if (!assigned.includes(fn)) assigned.push(fn);
            }
            const missing = assigned.filter(fn => {
                const f = findFile(fn);
                return !f || !f.remote_url;
            });
            if (missing.length > 0) {
                els.buildBtn.textContent = 'Загрузка на хостинг...';
                let uploadRes = null;
                try {
                    uploadRes = await fetchJSON('/api/upload-remote', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ filenames: missing }),
                    });
                } catch (err) {
                    showToast('Не удалось загрузить файлы на хостинг: ' + err.message, 'error');
                    return;
                }
                // v1.2.6: показываем реальную ошибку загрузки вместо «нет ссылки».
                if (uploadRes && Array.isArray(uploadRes.errors) && uploadRes.errors.length > 0) {
                    const first = uploadRes.errors[0];
                    showToast('Ошибка загрузки на хостинг (' + first.filename + '): ' + first.error, 'error');
                    return;
                }
                await loadFiles(true);

                // Повторная проверка: если что-то всё ещё без ссылки — прерываем.
                const stillLocal = assigned.filter(fn => {
                    const f = findFile(fn);
                    return !f || !f.remote_url;
                });
                if (stillLocal.length > 0) {
                    showToast('Файлы не были загружены на хостинг: ' + stillLocal.join(', ')
                        + '. Проверьте API ключ или переключите хостинг в настройках.', 'error');
                    return;
                }
            }

            // 2. Подстановка тегов.
            let body = activeTemplate.body;
            const profile = {
                my_nick: els.profNick.value.trim(),
                server: els.profServer.value.trim(),
                fraction: els.profFraction.value.trim(),
                rank: els.profRank.value.trim(),
                vk_link: els.profVk.value.trim(),
            };

            // Совмещённый тег {fraction_rank}: оба поля — «Фракция | Ранг»,
            // заполнено только одно — подставляется без разделителя.
            const fractionRank = [profile.fraction, profile.rank].filter(Boolean).join(' | ');

            body = body.replace(/\{my_nick\}/g, profile.my_nick);
            body = body.replace(/\{server\}/g, profile.server);
            body = body.replace(/\{fraction_rank\}/g, fractionRank);
            body = body.replace(/\{fraction\}/g, profile.fraction);
            body = body.replace(/\{rank\}/g, profile.rank);
            // v1.2.4: псевдонимы тегов тулбара — только фракция / только ранг.
            body = body.replace(/\{my_fraction\}/g, profile.fraction);
            body = body.replace(/\{my_rank\}/g, profile.rank);
            body = body.replace(/\{vk\}/g, profile.vk_link);
            body = body.replace(/\{date\}/g, formatDate(new Date()));

            // Пользовательские кастомные теги: заменяем и исходный {Ключ},
            // и нормализованный {ключ} (как это делает сервер при сохранении).
            for (const row of els.customTagsList.querySelectorAll('.custom-tag-row')) {
                const nameInput = row.querySelector('input[placeholder="имя_тега"]');
                const valueInput = row.querySelector('input[placeholder="Значение для автоподстановки"]');
                if (!nameInput || !valueInput) continue;
                const key = normalizeTagKey(nameInput.value);
                if (!key || RESERVED_TAG_NAMES.includes(key)) continue;
                const value = valueInput.value.trim();
                const rawKey = nameInput.value.trim().replace(/^\{+/, '').replace(/\}+$/, '');
                if (rawKey) body = body.split('{' + rawKey + '}').join(value);
                body = body.split('{' + key + '}').join(value);
            }

            body = body.replace(TEXT_TAG_RE, (match, label) => textValues[label] || '');
            body = body.replace(IMG_TAG_RE, (match, label) => {
                const names = slotAssignments[label] || [];
                return names.map(fn => {
                    const f = findFile(fn);
                    if (!f || !f.remote_url) return '';
                    // v1.2.6: видео подставляется обычной ссылкой, фото — тегом [IMG].
                    // v1.2.7: фото оборачивается в [IMG height="450px"]...[/IMG].
                    return f.media_type === 'video' ? f.remote_url : '[IMG height="450px"]' + f.remote_url + '[/IMG]';
                }).filter(Boolean).join('\n');
            });

            // 3. Копирование и предпросмотр.
            const ok = await copyText(body);
            showToast(ok ? 'BB-код скопирован в буфер!' : 'Не удалось скопировать BB-код — он открыт в предпросмотре ниже.', ok ? 'ok' : 'error');

            els.previewWrap.hidden = false;
            els.previewWrap.classList.remove('collapsed');
            els.previewToggle.textContent = '\u25BC';
            els.bbcodeOutput.value = body;
            // v1.2.0: если активен визуальный режим — сразу рендерим результат.
            refreshReportPreview();
        } catch (err) {
            showToast('Ошибка сборки BB-кода: ' + err.message, 'error');
        } finally {
            els.buildBtn.disabled = false;
            els.buildBtn.textContent = originalText;
        }
    }

    /* ---------- Визуальный предпросмотр BB-кода (v1.2.0) ---------- */

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    // Безопасными считаются только http(s)-ссылки и локальные /uploads/.
    function isSafePreviewUrl(rawUrl) {
        return /^(https?:\/\/|\/uploads\/)/i.test(String(rawUrl).trim());
    }

    // Рендерит BB-код в HTML: сначала экранирует всё, затем циклом (до 10
    // проходов, пока есть изменения) разбирает теги форматирования. Плашки
    // .bb-placeholder, вставленные вызывающим кодом, защищены от экранирования.
    function renderBBCodePreview(rawText) {
        let html = String(rawText || '');

        const placeholders = [];
        html = html.replace(/<(?:span|div) class="bb-placeholder"[^>]*>[\s\S]*?<\/(?:span|div)>/g, (match) => {
            placeholders.push(match);
            return '\u0000' + (placeholders.length - 1) + '\u0000';
        });

        html = escapeHtml(html).replace(/\n/g, '<br>');

        for (let pass = 0; pass < 10; pass++) {
            const before = html;
            html = html
                .replace(/\[b\]([\s\S]*?)\[\/b\]/gi, '<strong>$1</strong>')
                .replace(/\[i\]([\s\S]*?)\[\/i\]/gi, '<em>$1</em>')
                .replace(/\[u\]([\s\S]*?)\[\/u\]/gi, '<span style="text-decoration: underline;">$1</span>')
                .replace(/\[s\]([\s\S]*?)\[\/s\]/gi, '<del>$1</del>')
                .replace(/\[color=([^\]]+)\]([\s\S]*?)\[\/color\]/gi, (match, color, inner) => {
                    const value = String(color).trim();
                    if (!/^[a-zA-Z0-9#(),\s]+$/.test(value)) return '<span class="bb-placeholder">[Цвет]</span>';
                    return '<span style="color: ' + value + ';">' + inner + '</span>';
                })
                .replace(/\[size=([^\]]+)\]([\s\S]*?)\[\/size\]/gi, (match, size, inner) => {
                    const value = String(size).trim();
                    if (!/^\d{1,3}$/.test(value)) return '<span class="bb-placeholder">[Размер]</span>';
                    return '<span style="font-size: ' + value + 'px;">' + inner + '</span>';
                })
                .replace(/\[font=([^\]]+)\]([\s\S]*?)\[\/font\]/gi, (match, font, inner) => {
                    const value = String(font).trim();
                    if (!/^[\w\s\-,"']+$/.test(value)) return '<span class="bb-placeholder">[Шрифт]</span>';
                    return '<span style="font-family: ' + value + ';">' + inner + '</span>';
                })
                .replace(/\[(center|left|right)\]([\s\S]*?)\[\/\1\]/gi, (match, align, inner) => {
                    return '<div style="text-align: ' + align.toLowerCase() + ';">' + inner + '</div>';
                })
                .replace(/\[url=([^\]\s]+)\]([\s\S]*?)\[\/url\]/gi, (match, url, inner) => {
                    if (!isSafePreviewUrl(url)) return '<span class="bb-placeholder">[Ссылка]</span>';
                    return '<a href="' + String(url).trim() + '" target="_blank" rel="noopener noreferrer">' + inner + '</a>';
                })
                .replace(/\[url\]([\s\S]*?)\[\/url\]/gi, (match, inner) => {
                    if (!isSafePreviewUrl(inner)) return '<span class="bb-placeholder">[Ссылка]</span>';
                    const url = String(inner).trim();
                    return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + url + '</a>';
                })
                // v1.2.7: [img] поддерживает опциональные атрибуты width/height.
                // Кавычки к этому моменту экранированы в &quot; — учитываем оба варианта.
                .replace(/\[img((?:\s+\w+=(?:&quot;|")[^&"]*?(?:&quot;|"))*)\]([\s\S]*?)\[\/img\]/gi, (match, attrs, url) => {
                    const value = String(url).trim();
                    if (!isSafePreviewUrl(value)) return '<div class="bb-placeholder">Изображение недоступно</div>';
                    const attrStr = String(attrs || '');
                    // Безопасно извлекаем только числовые значения (1–4 цифры).
                    const hMatch = attrStr.match(/height=(?:&quot;|")(\d{1,4})px?(?:&quot;|")/i);
                    const wMatch = attrStr.match(/width=(?:&quot;|")(\d{1,4})px?(?:&quot;|")/i);
                    let style = 'max-width: 100%; border-radius: 6px; margin: 6px 0;';
                    if (hMatch) style += ' height: ' + hMatch[1] + 'px; width: auto; object-fit: contain;';
                    if (wMatch) style += ' width: ' + wMatch[1] + 'px;';
                    return '<img src="' + value + '" alt="" loading="lazy"'
                        + ' style="' + style + '">';
                })
                .replace(/\[quote=([^\]]+)\]([\s\S]*?)\[\/quote\]/gi, (match, author, inner) => {
                    return '<div class="bb-quote"><span class="bb-quote-author">' + String(author).trim() + '</span>' + inner + '</div>';
                })
                .replace(/\[quote\]([\s\S]*?)\[\/quote\]/gi, '<div class="bb-quote">$1</div>')
                .replace(/\[spoiler=([^\]]+)\]([\s\S]*?)\[\/spoiler\]/gi, (match, title, inner) => {
                    return '<details class="bb-spoiler"><summary>' + String(title).trim() + '</summary>' + inner + '</details>';
                })
                .replace(/\[spoiler\]([\s\S]*?)\[\/spoiler\]/gi,
                    '<details class="bb-spoiler"><summary>Спойлер</summary>$1</details>')
                .replace(/\[list\]([\s\S]*?)\[\/list\]/gi, (match, inner) => {
                    return '<ul>' + inner.replace(/\[\*\]/gi, '<li>$1</li>') + '</ul>';
                })
                .replace(/\[\*\]([^\n]*)/gi, '<li>$1</li>')
                // v1.2.4: горизонтальная линия.
                .replace(/\[hr\]/gi, '<hr class="bb-hr">');
            if (html === before) break;
        }

        // v1.2.6: голые URL в тексте отчёта становятся кликабельными ссылками —
        // но только вне уже созданных якорей <a>...</a> и HTML-тегов.
        html = html.replace(
            /(<a\b[\s\S]*?<\/a>)|(<[^>]+>)|(https?:\/\/[^\s<>"']+)/gi,
            (match, anchor, tag, url) => {
                if (anchor || tag) return match;
                if (!isSafePreviewUrl(url)) return match;
                return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + url + '</a>';
            }
        );

        return html.replace(/\u0000(\d+)\u0000/g, (match, index) => placeholders[Number(index)] || '');
    }

    /* ---------- Режимы просмотра результата отчёта (v1.2.0) ---------- */

    let reportPreviewMode = 'code';

    // Обновляет визуальный предпросмотр, если активен режим «Предпросмотр».
    function refreshReportPreview() {
        if (reportPreviewMode !== 'visual') return;
        els.reportVisualPreview.innerHTML = renderBBCodePreview(els.bbcodeOutput.value);
    }

    function setReportPreviewMode(mode) {
        reportPreviewMode = mode === 'visual' ? 'visual' : 'code';
        document.querySelectorAll('.preview-mode-btn').forEach((btn) => {
            btn.classList.toggle('active', btn.dataset.mode === reportPreviewMode);
        });
        const showCode = reportPreviewMode === 'code';
        els.bbcodeOutput.style.display = showCode ? '' : 'none';
        els.reportVisualPreview.style.display = showCode ? 'none' : '';
        if (!showCode) refreshReportPreview();
    }

    /* ---------- Визуальный предпросмотр шаблона (v1.2.0) ---------- */

    // Готовит текст #tpl-content к рендеру: подставляет данные профиля
    // (пустые — плейсхолдерами), незаполненные поля и слоты скриншотов
    // превращает в плашки .bb-placeholder.
    function buildTemplatePreviewText() {
        let text = els.tplContent.value;
        const nick = els.profNick.value.trim();
        const server = els.profServer.value.trim();
        const fraction = els.profFraction.value.trim();
        const rank = els.profRank.value.trim();
        const vk = els.profVk.value.trim();
        const fractionRank = [fraction, rank].filter(Boolean).join(' | ');

        text = text.split('{my_nick}').join(nick || '[Ник]');
        text = text.split('{server}').join(server || '[Сервер]');
        text = text.split('{fraction_rank}').join(fractionRank || '[Фракция | Ранг]');
        text = text.split('{fraction}').join(fraction || '[Фракция]');
        text = text.split('{rank}').join(rank || '[Ранг]');
        // v1.2.4: псевдонимы тегов тулбара в предпросмотре шаблона.
        text = text.split('{my_fraction}').join(fraction || '[Фракция]');
        text = text.split('{my_rank}').join(rank || '[Ранг]');
        text = text.split('{vk}').join(vk || '[Ссылка ВК]');
        text = text.split('{date}').join(formatDate(new Date()));

        // Пользовательские кастомные теги: значение или плейсхолдер.
        for (const row of els.customTagsList.querySelectorAll('.custom-tag-row')) {
            const nameInput = row.querySelector('input[placeholder="имя_тега"]');
            const valueInput = row.querySelector('input[placeholder="Значение для автоподстановки"]');
            if (!nameInput || !valueInput) continue;
            const key = normalizeTagKey(nameInput.value);
            if (!key || RESERVED_TAG_NAMES.includes(key)) continue;
            const value = valueInput.value.trim() || '[Значение]';
            const rawKey = nameInput.value.trim().replace(/^\{+/, '').replace(/\}+$/, '');
            if (rawKey) text = text.split('{' + rawKey + '}').join(value);
            text = text.split('{' + key + '}').join(value);
        }

        // Незаполненные поля и слоты скриншотов — плашки-заглушки.
        text = text.replace(TEXT_TAG_RE, (match, label) => '<span class="bb-placeholder">[' + label + ']</span>');
        text = text.replace(IMG_TAG_RE, (match, label) => '<div class="bb-placeholder">Скриншот: ' + label + '</div>');
        return text;
    }

    function updateTemplatePreview() {
        els.tplVisualPreview.innerHTML = renderBBCodePreview(buildTemplatePreviewText());
    }

    // Auto-grow #tpl-content без прыжка скролла рабочей зоны.
    function resizeTemplateEditor() {
        const el = els.tplContent;
        const prevScroll = workContent ? workContent.scrollTop : 0;
        el.style.height = '260px';
        el.style.height = Math.max(260, el.scrollHeight) + 'px';
        if (workContent) workContent.scrollTop = prevScroll;
    }

    /* ---------- Редактор шаблонов (Milestone 3) ---------- */

    const CHEATSHEET_TAGS = [
        '{my_nick}', '{server}', '{fraction}', '{rank}', '{fraction_rank}', '{vk}', '{date}',
        '{text:Название поля}', '{img:Название блока скринов}',
    ];

    // v1.2.2: сортировка шаблонов — стрелки ↑/↓ и HTML5 Drag-and-Drop.
    // Отдельный тип dataTransfer ('application/x-mrp-template') не конфликтует
    // с перетаскиванием скриншотов из ленты в слоты {img:...}.
    let dragTemplateId = null;

    function syncTemplateDropdown() {
        // Порядок в выпадающем списке «Заполнение отчета» синхронизируется
        // сразу, без повторного запроса к серверу; текущий выбор сохраняется.
        const prev = tplDD.getValue();
        tplDD.setOptions(templates.map(t => ({ value: t.id, label: t.title })));
        if (prev && templates.some(t => t.id === prev)) tplDD.setValue(prev);
    }

    async function persistTemplateOrder() {
        try {
            await fetchJSON('/api/templates/reorder', {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ ids: templates.map(t => t.id) }),
            });
        } catch (err) {
            showToast('Не удалось сохранить порядок шаблонов: ' + err.message, 'error');
        }
    }

    function moveTemplate(id, direction) {
        const idx = templates.findIndex(t => t.id === id);
        const target = idx + direction;
        if (idx < 0 || target < 0 || target >= templates.length) return;
        const [moved] = templates.splice(idx, 1);
        templates.splice(target, 0, moved);
        renderEditorList();
        syncTemplateDropdown();
        persistTemplateOrder();
    }

    function reorderTemplates(draggedId, targetId) {
        const from = templates.findIndex(t => t.id === draggedId);
        const to = templates.findIndex(t => t.id === targetId);
        if (from < 0 || to < 0 || from === to) return;
        const [moved] = templates.splice(from, 1);
        templates.splice(to, 0, moved);
        renderEditorList();
        syncTemplateDropdown();
        persistTemplateOrder();
    }

    function clearDragState() {
        dragTemplateId = null;
        els.tplList.querySelectorAll('.template-item').forEach(el => {
            el.classList.remove('dragging');
            el.classList.remove('drag-over-top');
            el.classList.remove('drag-over-bottom');
        });
    }

    function renderEditorList() {
        els.tplList.innerHTML = '';
        if (templates.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'chips-empty';
            empty.textContent = 'Шаблонов пока нет — нажмите «+ Новый шаблон».';
            els.tplList.appendChild(empty);
            return;
        }

        // v1.2.0: фильтр по названию без учёта регистра; применяется и при
        // вводе, и при каждой перерисовке (сохранение/удаление шаблона).
        const query = (els.templateSearch.value || '').trim().toLowerCase();
        const visible = query
            ? templates.filter(t => String(t.title || '').toLowerCase().includes(query))
            : templates;

        if (visible.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'chips-empty';
            empty.textContent = 'Ничего не найдено по запросу «' + query + '».';
            els.tplList.appendChild(empty);
            return;
        }

        // v1.2.2: при активном поиске сортировка заблокирована — стрелки
        // дизейблятся, перетаскивание отключено (подсказка в title).
        const sortingBlocked = query.length > 0;
        const sortHint = 'Сортировка доступна при пустом поиске';

        for (const tpl of visible) {
            const item = document.createElement('div');
            item.className = 'template-item';
            // v1.2.3: подсветка строки шаблона, который сейчас открыт в редакторе.
            if (tpl.id === editingTemplateId) item.classList.add('editing');
            if (!sortingBlocked) item.draggable = true;

            // Ручка перетаскивания слева от названия.
            const handle = document.createElement('span');
            handle.className = 'tpl-drag-handle';
            handle.textContent = '\u22EE\u22EE';
            handle.title = sortingBlocked ? sortHint : 'Перетащите, чтобы изменить порядок';
            item.appendChild(handle);

            const name = document.createElement('span');
            name.className = 'tpl-name';
            name.textContent = tpl.title;
            item.appendChild(name);

            const actions = document.createElement('div');
            actions.className = 'tpl-actions';

            // v1.2.2: компактные стрелки сортировки перед «Редактировать».
            const idx = templates.findIndex(t => t.id === tpl.id);
            const upBtn = document.createElement('button');
            upBtn.className = 'mini-btn tpl-move-btn';
            upBtn.type = 'button';
            upBtn.textContent = '\u2191';
            upBtn.disabled = sortingBlocked || idx <= 0;
            upBtn.title = sortingBlocked ? sortHint : 'Поднять выше';
            upBtn.addEventListener('click', () => moveTemplate(tpl.id, -1));

            const downBtn = document.createElement('button');
            downBtn.className = 'mini-btn tpl-move-btn';
            downBtn.type = 'button';
            downBtn.textContent = '\u2193';
            downBtn.disabled = sortingBlocked || idx >= templates.length - 1;
            downBtn.title = sortingBlocked ? sortHint : 'Опустить ниже';
            downBtn.addEventListener('click', () => moveTemplate(tpl.id, 1));

            const editBtn = document.createElement('button');
            editBtn.className = 'mini-btn';
            editBtn.type = 'button';
            editBtn.textContent = 'Редактировать';
            editBtn.addEventListener('click', () => startEditTemplate(tpl.id));

            const delBtn = document.createElement('button');
            delBtn.className = 'mini-btn';
            delBtn.type = 'button';
            delBtn.textContent = 'Удалить';
            delBtn.addEventListener('click', () => deleteTemplate(tpl.id, tpl.title));

            actions.appendChild(upBtn);
            actions.appendChild(downBtn);
            actions.appendChild(editBtn);
            actions.appendChild(delBtn);
            item.appendChild(actions);

            if (!sortingBlocked) {
                // HTML5 Drag-and-Drop со своим типом данных — не конфликтует
                // с перетаскиванием скриншотов в слоты {img:...}.
                item.addEventListener('dragstart', (e) => {
                    dragTemplateId = tpl.id;
                    e.dataTransfer.setData('application/x-mrp-template', tpl.id);
                    e.dataTransfer.effectAllowed = 'move';
                    item.classList.add('dragging');
                });
                item.addEventListener('dragover', (e) => {
                    if (!dragTemplateId || dragTemplateId === tpl.id) return;
                    e.preventDefault();
                    e.dataTransfer.dropEffect = 'move';
                    // v1.2.3: индикатор позиции вставки — полоса сверху или снизу
                    // строки-цели в зависимости от того, в какую половину наведено.
                    const rect = item.getBoundingClientRect();
                    const above = e.clientY < rect.top + rect.height / 2;
                    item.classList.toggle('drag-over-top', above);
                    item.classList.toggle('drag-over-bottom', !above);
                });
                item.addEventListener('dragleave', () => {
                    item.classList.remove('drag-over-top');
                    item.classList.remove('drag-over-bottom');
                });
                item.addEventListener('drop', (e) => {
                    e.preventDefault();
                    item.classList.remove('drag-over-top');
                    item.classList.remove('drag-over-bottom');
                    const draggedId = e.dataTransfer.getData('application/x-mrp-template') || dragTemplateId;
                    if (!draggedId || draggedId === tpl.id) return;
                    reorderTemplates(draggedId, tpl.id);
                });
                item.addEventListener('dragend', clearDragState);
            }

            els.tplList.appendChild(item);
        }
    }

    function startEditTemplate(id) {
        const tpl = templates.find(t => t.id === id);
        if (!tpl) return;
        editingTemplateId = id;
        // v1.2.3: перерисовываем список, чтобы подсветка .editing сразу
        // переключилась на новую строку.
        renderEditorList();
        els.tplTitleInput.value = tpl.title;
        els.tplContent.value = tpl.body;
        resizeTemplateEditor();
        updateTemplatePreview();
        els.tplTitleInput.focus();
    }

    function startNewTemplate() {
        editingTemplateId = null;
        // v1.2.3: подсветка редактируемого шаблона снимается.
        renderEditorList();
        els.tplTitleInput.value = '';
        els.tplContent.value = '';
        resizeTemplateEditor();
        updateTemplatePreview();
        els.tplTitleInput.focus();
    }

    async function saveTemplate() {
        const title = els.tplTitleInput.value.trim();
        const body = els.tplContent.value;
        if (!title) {
            showToast('Укажите название шаблона.', 'error');
            return;
        }
        if (!body.trim()) {
            showToast('Тело шаблона не может быть пустым.', 'error');
            return;
        }

        els.saveTplBtn.disabled = true;
        try {
            const res = await fetchJSON('/api/templates', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: editingTemplateId || '', title, body }),
            });
            showToast('Шаблон сохранён.', 'ok');
            await loadTemplates();
            // Открываем сохранённый шаблон в выпадающем списке.
            if (res.template && templates.some(t => t.id === res.template.id)) {
                tplDD.setValue(res.template.id);
                selectTemplate(res.template.id);
            }
        } catch (err) {
            showToast('Не удалось сохранить шаблон: ' + err.message, 'error');
        } finally {
            els.saveTplBtn.disabled = false;
        }
    }

    async function deleteTemplate(id, title) {
        if (!confirm('Удалить шаблон «' + title + '»?')) return;
        try {
            await fetchJSON('/api/templates/' + encodeURIComponent(id), { method: 'DELETE' });
            showToast('Шаблон удалён.', 'ok');
            if (editingTemplateId === id) startNewTemplate();
            await loadTemplates();
        } catch (err) {
            showToast('Не удалось удалить шаблон: ' + err.message, 'error');
        }
    }

    function insertTagAtCursor(tag) {
        const ta = els.tplContent;
        const pos = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
        ta.value = ta.value.slice(0, pos) + tag + ta.value.slice(pos);
        ta.focus();
        ta.selectionStart = ta.selectionEnd = pos + tag.length;
        // v1.2.0: высота и предпросмотр подстраиваются под вставленный тег.
        resizeTemplateEditor();
        updateTemplatePreview();
    }

    /* ---------- BB-тулбар редактора шаблонов (v1.2.4) ---------- */

    const bbToolbar = document.getElementById('bb-toolbar');
    const bbColorBtn = document.getElementById('bb-color-btn');
    const bbColorPopover = document.getElementById('bb-color-popover');
    const bbSizeBtn = document.getElementById('bb-size-btn');
    const bbSizePopover = document.getElementById('bb-size-popover');
    const bbTagsBtn = document.getElementById('bb-tags-btn');
    const bbTagsPopover = document.getElementById('bb-tags-popover');
    const bbHexInput = document.getElementById('bb-hex-input');

    // v1.2.5: переключатель форматирования (toggle) — если теги уже стоят,
    // снимает их; иначе оборачивает выделение (или вставляет плейсхолдер).
    function wrapSelection(openTag, closeTag, placeholder) {
        const ta = els.tplContent;
        const val = ta.value;
        const start = ta.selectionStart;
        const end = ta.selectionEnd;
        const selected = val.slice(start, end);

        // Случай A: теги стоят прямо снаружи выделения — удаляем их.
        if (val.slice(0, start).endsWith(openTag) && val.slice(end).startsWith(closeTag)) {
            ta.value = val.slice(0, start - openTag.length) + selected + val.slice(end + closeTag.length);
            ta.focus();
            ta.selectionStart = start - openTag.length;
            ta.selectionEnd = end - openTag.length;
            ta.dispatchEvent(new Event('input', { bubbles: true }));
            return;
        }

        // Случай B: теги попали внутрь выделения — раскрываем до внутреннего текста.
        if (selected.startsWith(openTag) && selected.endsWith(closeTag)
            && selected.length >= openTag.length + closeTag.length) {
            const inner = selected.slice(openTag.length, selected.length - closeTag.length);
            ta.value = val.slice(0, start) + inner + val.slice(end);
            ta.focus();
            ta.selectionStart = start;
            ta.selectionEnd = start + inner.length;
            ta.dispatchEvent(new Event('input', { bubbles: true }));
            return;
        }

        // Случай C: форматирования нет — оборачиваем или вставляем плейсхолдер.
        const inner = selected || placeholder;
        ta.value = val.slice(0, start) + openTag + inner + closeTag + val.slice(end);
        ta.focus();
        ta.selectionStart = start + openTag.length;
        ta.selectionEnd = start + openTag.length + inner.length;
        // Событие input обновляет живой предпросмотр и auto-grow высоты поля.
        ta.dispatchEvent(new Event('input', { bubbles: true }));
    }

    // Вставляет текст в позицию курсора (кнопки data-bb-insert).
    function insertBBText(text) {
        const ta = els.tplContent;
        const pos = ta.selectionStart;
        ta.value = ta.value.slice(0, pos) + text + ta.value.slice(pos);
        ta.focus();
        ta.selectionStart = ta.selectionEnd = pos + text.length;
        ta.dispatchEvent(new Event('input', { bubbles: true }));
    }

    function closeAllBBPopovers() {
        bbColorPopover.classList.add('hidden');
        bbSizePopover.classList.add('hidden');
        bbTagsPopover.classList.add('hidden');
    }

    // Открывает один поповер, закрывая остальные (повторный клик — закрывает).
    function toggleBBPopover(popover) {
        const wasHidden = popover.classList.contains('hidden');
        closeAllBBPopovers();
        if (wasHidden) popover.classList.remove('hidden');
    }

    // v1.2.5: умное применение цвета — существующий [color=...] заменяется,
    // а не вкладывается повторно.
    function applyColorTag(rawHex) {
        let hex = String(rawHex || '').trim();
        if (hex && !hex.startsWith('#')) hex = '#' + hex;
        if (!/^#([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$/.test(hex)) {
            // Неверный формат — подсвечиваем рамку ввода красным.
            bbHexInput.style.borderColor = '#EF4444';
            return;
        }
        bbHexInput.style.borderColor = '';

        const ta = els.tplContent;
        const val = ta.value;
        const start = ta.selectionStart;
        const end = ta.selectionEnd;
        const selected = val.slice(start, end);
        const openTag = '[color=' + hex + ']';
        const closeTag = '[/color]';

        if (val.slice(0, start).match(/\[color=[^\]]+\]$/i) && val.slice(end).startsWith(closeTag)) {
            // Случай A: теги снаружи выделения — меняем старый цвет на новый.
            const openLen = val.slice(0, start).match(/\[color=[^\]]+\]$/i)[0].length;
            ta.value = val.slice(0, start - openLen) + openTag + selected + closeTag + val.slice(end + closeTag.length);
            ta.focus();
            ta.selectionStart = start - openLen + openTag.length;
            ta.selectionEnd = end - openLen + openTag.length;
        } else if (selected.match(/^\[color=[^\]]+\]/i) && selected.endsWith(closeTag)) {
            // Случай B: теги внутри выделения — меняем старый цвет на новый.
            const inner = selected.replace(/^\[color=[^\]]+\]/i, '');
            ta.value = val.slice(0, start) + openTag + inner + closeTag + val.slice(end);
            ta.focus();
            ta.selectionStart = start + openTag.length;
            ta.selectionEnd = start + openTag.length + inner.length;
        } else {
            // Случай C: оборачиваем как обычно.
            const text = selected || 'текст';
            ta.value = val.slice(0, start) + openTag + text + closeTag + val.slice(end);
            ta.focus();
            ta.selectionStart = start + openTag.length;
            ta.selectionEnd = start + openTag.length + text.length;
        }

        const bar = bbColorBtn.querySelector('.bb-color-bar');
        if (bar) bar.style.background = hex;
        bbHexInput.value = hex;
        closeAllBBPopovers();
        ta.dispatchEvent(new Event('input', { bubbles: true }));
    }

    // v1.2.5: снимает оборачивающие [color=...] и [/color] (снаружи или внутри
    // выделения), оставляя чистый текст выделенным.
    function clearColorTag() {
        const ta = els.tplContent;
        const val = ta.value;
        const start = ta.selectionStart;
        const end = ta.selectionEnd;
        const selected = val.slice(start, end);

        if (val.slice(0, start).match(/\[color=[^\]]+\]$/i) && /^\[\/color\]/i.test(val.slice(end))) {
            // Случай A: теги снаружи выделения — удаляем.
            const openLen = val.slice(0, start).match(/\[color=[^\]]+\]$/i)[0].length;
            ta.value = val.slice(0, start - openLen) + selected + val.slice(end + 8);
            ta.focus();
            ta.selectionStart = start - openLen;
            ta.selectionEnd = end - openLen;
        } else {
            // Случай B: теги внутри выделения — оставляем чистый текст.
            const m = /^\[color=[^\]]+\]([\s\S]*)\[\/color\]$/i.exec(selected);
            if (!m) return;
            ta.value = val.slice(0, start) + m[1] + val.slice(end);
            ta.focus();
            ta.selectionStart = start;
            ta.selectionEnd = start + m[1].length;
        }
        closeAllBBPopovers();
        ta.dispatchEvent(new Event('input', { bubbles: true }));
    }

    // v1.2.5: при открытии палитры подставляет HEX выделенного [color=...].
    function prefillHexFromSelection() {
        const ta = els.tplContent;
        const val = ta.value;
        let m = /^\[color=([^\]]+)\]/i.exec(val.slice(ta.selectionStart, ta.selectionEnd));
        if (!m) m = /\[color=([^\]]+)\]$/i.exec(val.slice(0, ta.selectionStart));
        bbHexInput.value = m ? m[1] : '';
        bbHexInput.style.borderColor = '';
    }

    // Теги для меню «{ } Теги ▾»: код, короткая подпись и полная подсказка.
    const BB_TAG_HINTS = [
        { tag: '{my_nick}', label: 'Никнейм', title: 'Подставит ваш игровой никнейм из блока «Автоподстановка»' },
        { tag: '{fraction_rank}', label: 'Фракция | Ранг', title: 'Подставит вашу фракцию и звание/ранг (например: МВД | Капитан)' },
        { tag: '{my_fraction}', label: 'Фракция', title: 'Подставит только название вашей фракции' },
        { tag: '{my_rank}', label: 'Ранг', title: 'Подставит только вашу должность / ранг' },
        { tag: '{date}', label: 'Дата', title: 'Подставит текущую дату в формате ДД.ММ.ГГГГ' },
        { tag: '{text:Название поля}', label: 'Текстовое поле', title: 'Создаст текстовое поле для ручного ввода при заполнении отчёта' },
        { tag: '{img:Название слота}', label: 'Слот скриншота', title: 'Создаст слот для перетаскивания скриншота из ленты справа' },
    ];

    // Вставляет тег в позицию курсора; у {text:...}/{img:...} выделяет название
    // после двоеточия, чтобы поле можно было сразу переименовать.
    function insertBBTagSmart(tag) {
        const ta = els.tplContent;
        const pos = ta.selectionStart;
        ta.value = ta.value.slice(0, pos) + tag + ta.value.slice(pos);
        ta.focus();
        const m = /^\{(text|img):([^}]*)\}$/.exec(tag);
        if (m && m[2]) {
            ta.selectionStart = pos + m[1].length + 2;
            ta.selectionEnd = pos + tag.length - 1;
        } else {
            ta.selectionStart = ta.selectionEnd = pos + tag.length;
        }
        ta.dispatchEvent(new Event('input', { bubbles: true }));
    }

    // Формирует меню тегов при каждом открытии: системные теги + кастомные
    // из блока «Автоподстановка» (живое состояние полей профиля).
    function renderBBTagsPopover() {
        bbTagsPopover.innerHTML = '';
        const items = BB_TAG_HINTS.slice();
        for (const row of els.customTagsList.querySelectorAll('.custom-tag-row')) {
            const nameInput = row.querySelector('input[placeholder="имя_тега"]');
            if (!nameInput) continue;
            const key = normalizeTagKey(nameInput.value);
            if (!key || RESERVED_TAG_NAMES.includes(key)) continue;
            const valueInput = row.querySelector('input[placeholder="Значение для автоподстановки"]');
            const value = valueInput ? valueInput.value.trim() : '';
            items.push({
                tag: '{' + key + '}',
                label: value || key,
                title: 'Кастомный тег из профиля → подставит: ' + (value || '(пусто)'),
            });
        }
        for (const item of items) {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'bb-popover-item';
            btn.title = item.title;
            const code = document.createElement('span');
            code.textContent = item.tag;
            const hint = document.createElement('span');
            hint.style.color = '#71717A';
            hint.textContent = item.label;
            btn.appendChild(code);
            btn.appendChild(hint);
            btn.addEventListener('click', () => {
                insertBBTagSmart(item.tag);
                closeAllBBPopovers();
            });
            bbTagsPopover.appendChild(btn);
        }
    }

    function initBBToolbar() {
        if (!bbToolbar) return;

        bbToolbar.addEventListener('click', (e) => {
            const btn = e.target.closest('.bb-btn, .bb-color-swatch, .bb-popover-item');
            if (!btn) return;

            // Клик по образцу цвета: умная замена/обёртка [color=...].
            if (btn.dataset.bbColor) {
                applyColorTag(btn.dataset.bbColor);
                return;
            }
            // Клик по размеру: обёртка в [size=N].
            if (btn.dataset.bbSize) {
                wrapSelection('[size=' + btn.dataset.bbSize + ']', '[/size]', 'текст');
                closeAllBBPopovers();
                return;
            }

            if (btn === bbColorBtn) {
                const wasHidden = bbColorPopover.classList.contains('hidden');
                closeAllBBPopovers();
                if (wasHidden) {
                    prefillHexFromSelection();
                    bbColorPopover.classList.remove('hidden');
                }
                return;
            }
            if (btn === bbSizeBtn) { toggleBBPopover(bbSizePopover); return; }
            if (btn === bbTagsBtn) {
                const wasHidden = bbTagsPopover.classList.contains('hidden');
                closeAllBBPopovers();
                if (wasHidden) {
                    renderBBTagsPopover();
                    bbTagsPopover.classList.remove('hidden');
                }
                return;
            }

            // Обёртки форматирования: [b], [i], [u], [s], [center], [quote].
            if (btn.dataset.bbWrap) {
                const tag = btn.dataset.bbWrap;
                wrapSelection('[' + tag + ']', '[/' + tag + ']', 'текст');
                return;
            }
            // Простая вставка: [hr] и подобные.
            if (btn.dataset.bbInsert) {
                insertBBText('\n' + btn.dataset.bbInsert + '\n');
                return;
            }

            // Действия: список, ссылка, картинка, спойлер.
            const action = btn.dataset.bbAction;
            if (action === 'list') {
                const ta = els.tplContent;
                const start = ta.selectionStart;
                const end = ta.selectionEnd;
                const selected = ta.value.slice(start, end);
                if (selected && /\n/.test(selected.trim())) {
                    // Выделено несколько строк — каждая непустая строка в [*].
                    const lines = selected.split('\n').map((l) => l.trim()).filter(Boolean);
                    const block = '[list]\n' + lines.map((l) => '[*]' + l).join('\n') + '\n[/list]';
                    ta.value = ta.value.slice(0, start) + block + ta.value.slice(end);
                    ta.focus();
                    ta.selectionStart = start;
                    ta.selectionEnd = start + block.length;
                    ta.dispatchEvent(new Event('input', { bubbles: true }));
                } else {
                    insertBBText('[list]\n[*]Пункт 1\n[*]Пункт 2\n[/list]');
                }
                return;
            }
            if (action === 'url') {
                // Обёртка в [url=...]; адрес выделяется для быстрой вставки.
                const ta = els.tplContent;
                const start = ta.selectionStart;
                const end = ta.selectionEnd;
                const inner = ta.value.slice(start, end) || 'текст ссылки';
                const url = 'https://example.com';
                const open = '[url=' + url + ']';
                ta.value = ta.value.slice(0, start) + open + inner + '[/url]' + ta.value.slice(end);
                ta.focus();
                ta.selectionStart = start + open.length;
                ta.selectionEnd = start + open.length + url.length;
                ta.dispatchEvent(new Event('input', { bubbles: true }));
                return;
            }
            if (action === 'img') {
                wrapSelection('[img]', '[/img]', 'https://example.com');
                return;
            }
            if (action === 'spoiler') {
                wrapSelection('[spoiler="Спойлер"]', '[/spoiler]', 'текст');
                return;
            }
        });

        // v1.2.5: сброс цвета и HEX-ввод внутри палитры.
        bbColorPopover.addEventListener('click', (e) => {
            if (e.target.closest('#bb-color-clear')) { clearColorTag(); return; }
            if (e.target.closest('#bb-hex-ok')) applyColorTag(bbHexInput.value.trim());
        });
        bbHexInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') { e.preventDefault(); applyColorTag(bbHexInput.value.trim()); }
        });

        // Клик вне выпадающих обёрток закрывает все открытые поповеры.
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.bb-dropdown-wrap')) closeAllBBPopovers();
        });

        // Горячие клавиши в #tpl-content: Ctrl+B / Ctrl+I / Ctrl+U.
        els.tplContent.addEventListener('keydown', (e) => {
            if (!e.ctrlKey || e.altKey || e.metaKey) return;
            const key = e.key.toLowerCase();
            if (key === 'b') { e.preventDefault(); wrapSelection('[b]', '[/b]', 'текст'); }
            else if (key === 'i') { e.preventDefault(); wrapSelection('[i]', '[/i]', 'текст'); }
            else if (key === 'u') { e.preventDefault(); wrapSelection('[u]', '[/u]', 'текст'); }
        });
    }

    initBBToolbar();

    /* ---------- Экспорт/импорт шаблонов в JSON (Milestone 4.2) ---------- */

    function exportTemplates() {
        // Скачивание через скрытую ссылку: сервер отдаёт файл с Content-Disposition.
        const link = document.createElement('a');
        link.href = '/api/templates/export';
        link.download = 'matreshka_templates.json';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    async function importTemplates(file) {
        const formData = new FormData();
        formData.append('file', file);
        els.importTplBtn.disabled = true;
        try {
            const res = await fetchJSON('/api/templates/import', { method: 'POST', body: formData });
            showToast('Импортировано шаблонов: ' + (res.imported || 0), 'ok');
            await loadTemplates();
        } catch (err) {
            showToast('Не удалось импортировать шаблоны: ' + err.message, 'error');
        } finally {
            els.importTplBtn.disabled = false;
            els.importTplInput.value = '';
        }
    }

    /* ---------- Автодополнение тегов «{...}» в редакторе (v1.1.0) ---------- */

    const suggestEl = document.createElement('div');
    suggestEl.className = 'tag-suggest';
    suggestEl.hidden = true;
    document.body.appendChild(suggestEl);

    let suggestItems = [];
    let suggestIndex = 0;
    let suggestOpen = false;

    // Все доступные теги: системные + актуальные сохранённые пользовательские.
    function getTagCandidates() {
        const list = [
            { tag: '{my_nick}' },
            { tag: '{server}' },
            { tag: '{fraction}' },
            { tag: '{rank}' },
            { tag: '{fraction_rank}' },
            { tag: '{vk}' },
            { tag: '{date}' },
            { tag: '{text:}', cursorInside: true },
            { tag: '{img:}', cursorInside: true },
        ];
        for (const key of Object.keys(collectCustomTags())) {
            list.push({ tag: '{' + key + '}' });
        }
        return list;
    }

    // v1.1.3: скрытое зеркальное div для точного расчёта координат
    // каретки как в VS Code — живёт постоянно, стили синхронизируются с textarea.
    const caretMirror = document.createElement('div');
    caretMirror.id = 'caret-mirror';
    caretMirror.setAttribute('aria-hidden', 'true');
    caretMirror.style.position = 'fixed';
    caretMirror.style.left = '-9999px';
    caretMirror.style.top = '0';
    caretMirror.style.visibility = 'hidden';
    caretMirror.style.pointerEvents = 'none';
    caretMirror.style.whiteSpace = 'pre-wrap';
    caretMirror.style.wordWrap = 'break-word';
    caretMirror.style.overflowWrap = 'break-word';
    document.body.appendChild(caretMirror);

    // Копируем в зеркало все текстовые и блочные свойства textarea.
    function syncCaretMirrorStyles(ta) {
        const cs = getComputedStyle(ta);
        for (const prop of ['boxSizing', 'width', 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft',
            'borderTopWidth', 'borderRightWidth', 'borderBottomWidth', 'borderLeftWidth',
            'fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'lineHeight', 'letterSpacing',
            'textTransform', 'textIndent']) {
            caretMirror.style[prop] = cs[prop];
        }
    }

    // Позиция каретки внутри textarea (в пикселях от её контентного начала).
    function getCaretOffset(ta, position) {
        syncCaretMirrorStyles(ta);
        caretMirror.textContent = ta.value.substring(0, position);
        const marker = document.createElement('span');
        marker.id = 'caret-marker';
        marker.innerHTML = '&#8203;';
        caretMirror.appendChild(marker);
        const cs = getComputedStyle(ta);
        return {
            left: marker.offsetLeft,
            top: marker.offsetTop,
            lineHeight: parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) * 1.5),
        };
    }

    function closeSuggest() {
        suggestOpen = false;
        suggestItems = [];
        suggestEl.hidden = true;
    }

    function renderSuggest() {
        suggestEl.innerHTML = '';
        suggestItems.forEach((item, index) => {
            const el = document.createElement('div');
            el.className = 'tag-suggest-item' + (index === suggestIndex ? ' active' : '');
            el.textContent = item.tag;
            // mousedown + preventDefault — textarea не теряет фокус до вставки.
            el.addEventListener('mousedown', (e) => {
                e.preventDefault();
                applySuggestion(item);
            });
            suggestEl.appendChild(el);
        });
    }

    // v1.1.3: меню позиционируется строго у каретки в экранных координатах
    // (position: fixed + getBoundingClientRect), снизу строки, а если места
    // не хватает — над строкой.
    function positionSuggest() {
        const ta = els.tplContent;
        const pos = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
        const caret = getCaretOffset(ta, pos);
        const rect = ta.getBoundingClientRect();
        const caretX = rect.left + caret.left - ta.scrollLeft;
        const caretY = rect.top + caret.top - ta.scrollTop;
        // Меню уже показано (hidden снят в updateSuggest) — меряем реальные габариты.
        const menuRect = suggestEl.getBoundingClientRect();
        const left = Math.max(12, Math.min(caretX, window.innerWidth - menuRect.width - 16));
        let top = caretY + caret.lineHeight + 4;
        if (top + menuRect.height > window.innerHeight - 12) {
            // Снизу не хватает места — открываем меню над текущей строкой.
            top = caretY - menuRect.height - 4;
        }
        suggestEl.style.left = left + 'px';
        suggestEl.style.top = Math.max(12, top) + 'px';
    }

    function updateSuggest() {
        const ta = els.tplContent;
        const pos = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
        // Незакрытый «{» с подстрокой без пробелов и без «}» перед кареткой.
        const m = ta.value.slice(0, pos).match(/\{([^{}\s]*)$/);
        if (!m) { closeSuggest(); return; }
        const query = m[1].toLowerCase();
        const candidates = getTagCandidates()
            .filter(c => c.tag.slice(1, -1).toLowerCase().startsWith(query));
        if (candidates.length === 0) { closeSuggest(); return; }
        suggestItems = candidates;
        suggestIndex = 0;
        renderSuggest();
        suggestEl.hidden = false;
        positionSuggest();
        suggestOpen = true;
    }

    function applySuggestion(item) {
        const ta = els.tplContent;
        const pos = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
        const before = ta.value.slice(0, pos);
        const m = before.match(/\{([^{}\s]*)$/);
        if (!m) { closeSuggest(); return; }
        const start = pos - m[1].length - 1; // позиция символа «{»
        let after = ta.value.slice(pos);
        let insert = item.tag;
        let cursor;
        if (item.cursorInside) {
            // Для {text:} и {img:} курсор ставится внутрь, перед «}».
            if (after.startsWith('}')) after = after.slice(1);
            else insert += '}';
            cursor = start + insert.length - 1;
        } else {
            // Если сразу после курсора уже стоит «}» — не дублируем её.
            if (after.startsWith('}')) after = after.slice(1);
            cursor = start + insert.length;
        }
        ta.value = before.slice(0, start) + insert + after;
        closeSuggest();
        ta.focus();
        ta.selectionStart = ta.selectionEnd = cursor;
        // v1.2.0: автодополнение тоже меняет содержимое — обновляем всё.
        resizeTemplateEditor();
        updateTemplatePreview();
    }

    els.tplContent.addEventListener('input', () => {
        updateSuggest();
        resizeTemplateEditor();
        updateTemplatePreview();
    });

    els.tplContent.addEventListener('keydown', (e) => {
        if (!suggestOpen) return;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            // Перехватываем, чтобы курсор не прыгал по строкам textarea.
            e.preventDefault();
            const delta = e.key === 'ArrowDown' ? 1 : -1;
            suggestIndex = (suggestIndex + delta + suggestItems.length) % suggestItems.length;
            renderSuggest();
        } else if (e.key === 'Tab' || e.key === 'Enter') {
            e.preventDefault();
            applySuggestion(suggestItems[suggestIndex]);
        } else if (e.key === 'Escape' || e.key === ' ' || e.key === '}') {
            closeSuggest();
        }
    });

    // Клик вне меню подсказок закрывает его.
    document.addEventListener('mousedown', (e) => {
        if (suggestOpen && !suggestEl.contains(e.target)) closeSuggest();
    });

    // При прокрутке рабочей зоны или самой textarea подсказки скрываем —
    // позиция каретки устаревает (v1.1.3).
    if (workContent) workContent.addEventListener('scroll', () => { if (suggestOpen) closeSuggest(); });
    els.tplContent.addEventListener('scroll', () => { if (suggestOpen) closeSuggest(); });

    /* ---------- Отключение контекстного меню ПКМ (v1.1.0) ---------- */

    document.addEventListener('contextmenu', (event) => {
        // В текстовых полях разрешаем стандартное меню браузера (вставка/копирование).
        const target = event.target;
        if (target && typeof target.closest === 'function' && target.closest('input, textarea')) return;
        event.preventDefault();
    });

    function renderCheatsheet() {
        els.cheatsheet.innerHTML = '';
        const tags = CHEATSHEET_TAGS.slice();
        // Дорисовываем сохранённые пользовательские теги (без дублей с системными).
        for (const row of els.customTagsList.querySelectorAll('.custom-tag-row')) {
            const nameInput = row.querySelector('input[placeholder="имя_тега"]');
            if (!nameInput) continue;
            const key = normalizeTagKey(nameInput.value);
            if (!key || RESERVED_TAG_NAMES.includes(key)) continue;
            const tag = '{' + key + '}';
            if (tags.includes(tag)) continue;
            tags.push(tag);
        }
        for (const tag of tags) {
            const chip = document.createElement('button');
            chip.className = 'tag-chip';
            chip.type = 'button';
            chip.textContent = tag;
            chip.addEventListener('click', () => insertTagAtCursor(tag));
            els.cheatsheet.appendChild(chip);
        }
    }

    /* ---------- Лента медиа (фото и видео) ---------- */

    // v1.2.6: человекочитаемый размер файла для бейджей превью.
    function formatSize(bytes) {
        const n = Number(bytes) || 0;
        if (n < 1024) return n + ' Б';
        if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' КБ';
        return (n / (1024 * 1024)).toFixed(1) + ' МБ';
    }

    function buildBadge(file) {
        const badge = document.createElement('div');
        if (file.remote_url) {
            badge.className = 'shot-badge remote';
            const label = document.createElement('span');
            // Провайдер видеохостинга показывается человекочитаемо.
            label.textContent = PROVIDER_LABELS[file.provider] || file.provider || 'хостинг';
            badge.appendChild(label);

            const copyBtn = document.createElement('button');
            copyBtn.className = 'copy-btn';
            copyBtn.type = 'button';
            // v1.2.6: видео копируется голой ссылкой, фото — BB-тегом [IMG].
            const isVideo = file.media_type === 'video';
            copyBtn.textContent = isVideo ? 'Копировать ссылку' : 'Копировать [IMG]';
            copyBtn.addEventListener('click', async (e) => {
                e.stopPropagation();
                // v1.2.7: фото копируется с атрибутом height="450px".
                const payload = isVideo ? file.remote_url : '[IMG height="450px"]' + file.remote_url + '[/IMG]';
                const ok = await copyText(payload);
                showToast(ok ? 'Скопировано в буфер обмена.' : 'Не удалось скопировать текст.', ok ? 'ok' : 'error');
            });
            badge.appendChild(copyBtn);
        } else {
            badge.className = 'shot-badge';
            badge.textContent = 'Локально';
        }
        return badge;
    }

    function renderFeed(files) {
        els.feedTitle.textContent = 'Медиа (' + files.length + ')';
        els.feedList.innerHTML = '';

        if (files.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'feed-empty';
            empty.textContent = 'Пока пусто. Скиньте фото или видео с телефона по QR-коду.';
            els.feedList.appendChild(empty);
            return;
        }

        files.forEach((file, index) => {
            const card = document.createElement('div');
            card.className = 'shot-card';

            // Drag-and-Drop: перетаскивание карточки в слот шаблона.
            card.draggable = true;
            card.addEventListener('dragstart', (e) => {
                e.dataTransfer.setData('text/plain', file.filename);
                card.classList.add('dragging');
            });
            card.addEventListener('dragend', () => {
                card.classList.remove('dragging');
            });

            if (file.media_type === 'video') {
                // v1.2.6: превью видео без ffmpeg — первый кадр через #t=0.5.
                const thumb = document.createElement('div');
                thumb.className = 'video-thumb';

                const video = document.createElement('video');
                video.className = 'preview';
                video.src = file.url + '#t=0.5';
                video.muted = true;
                video.playsInline = true;
                video.preload = 'metadata';
                thumb.appendChild(video);

                const playBadge = document.createElement('span');
                playBadge.className = 'video-play-badge';
                playBadge.textContent = '\u25B6';
                thumb.appendChild(playBadge);

                const metaBadge = document.createElement('span');
                metaBadge.className = 'video-meta-badge';
                metaBadge.textContent = 'VIDEO \u2022 ' + formatSize(file.size);
                thumb.appendChild(metaBadge);

                // Клик по превью (само <video> с pointer-events: none) — просмотр.
                thumb.addEventListener('click', () => openViewer(file));
                // Двойной клик по превью — быстрая привязка к активному слоту.
                thumb.addEventListener('dblclick', () => { closeViewer(); addToActiveSlot(file.filename); });
                card.appendChild(thumb);
            } else {
                const img = document.createElement('img');
                img.className = 'preview';
                img.src = file.url + '?v=' + file.timestamp;
                img.alt = file.filename;
                img.loading = 'lazy';
                img.addEventListener('click', () => openViewer(file));
                img.addEventListener('dblclick', () => { closeViewer(); addToActiveSlot(file.filename); });
                card.appendChild(img);
            }

            card.appendChild(buildBadge(file));

            const delBtn = document.createElement('button');
            delBtn.className = 'shot-delete';
            delBtn.type = 'button';
            delBtn.textContent = '\u00D7';
            delBtn.title = 'Удалить файл';
            delBtn.addEventListener('click', () => deleteFile(file.filename));
            card.appendChild(delBtn);

            const nameRow = document.createElement('div');
            nameRow.className = 'shot-name-row';

            const name = document.createElement('span');
            name.className = 'shot-name';
            name.textContent = file.filename;
            nameRow.appendChild(name);

            const controls = document.createElement('div');
            controls.className = 'order-btns';

            const addBtn = document.createElement('button');
            addBtn.className = 'slot-add-btn';
            addBtn.type = 'button';
            addBtn.textContent = '+ В слот';
            addBtn.title = 'Привязать к активному слоту шаблона';
            addBtn.addEventListener('click', () => addToActiveSlot(file.filename));

            const upBtn = document.createElement('button');
            upBtn.className = 'order-btn';
            upBtn.type = 'button';
            upBtn.textContent = '\u2191';
            upBtn.title = 'Поднять выше';
            upBtn.disabled = index === 0;
            upBtn.addEventListener('click', () => moveFile(index, -1));

            const downBtn = document.createElement('button');
            downBtn.className = 'order-btn';
            downBtn.type = 'button';
            downBtn.textContent = '\u2193';
            downBtn.title = 'Опустить ниже';
            downBtn.disabled = index === files.length - 1;
            downBtn.addEventListener('click', () => moveFile(index, 1));

            controls.appendChild(addBtn);
            controls.appendChild(upBtn);
            controls.appendChild(downBtn);
            nameRow.appendChild(controls);
            card.appendChild(nameRow);

            els.feedList.appendChild(card);
        });
    }

    async function loadFiles(force) {
        try {
            const data = await fetchJSON('/api/files');
            currentSession = data.session;
            if (force || filesSignature(data.files) !== filesSignature(currentFiles)) {
                currentFiles = data.files;
                renderFeed(currentFiles);
                renderAllChips();
            }
        } catch (err) {
            console.error('Не удалось загрузить список файлов:', err);
        }
    }

    async function moveFile(index, delta) {
        const target = index + delta;
        if (target < 0 || target >= currentFiles.length) return;

        const names = currentFiles.map(f => f.filename);
        const tmp = names[index];
        names[index] = names[target];
        names[target] = tmp;

        try {
            await fetchJSON('/api/files/reorder', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ order: names }),
            });
            await loadFiles(true);
        } catch (err) {
            showToast('Не удалось изменить порядок: ' + err.message, 'error');
        }
    }

    async function deleteFile(filename) {
        if (!confirm('Удалить файл "' + filename + '"?')) return;
        try {
            await fetchJSON('/api/files/' + encodeURIComponent(filename), { method: 'DELETE' });
            await loadFiles(true);
        } catch (err) {
            showToast('Не удалось удалить файл: ' + err.message, 'error');
        }
    }

    /* ---------- Пакетная загрузка на хостинг ---------- */

    async function uploadAllToHosting() {
        els.uploadAllBtn.disabled = true;
        const originalText = els.uploadAllBtn.textContent;
        els.uploadAllBtn.textContent = 'Загрузка...';
        try {
            const res = await fetchJSON('/api/upload-remote', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({}),
            });
            await loadFiles(true);

            if (res.errors && res.errors.length > 0) {
                const first = res.errors[0];
                showToast(
                    'Ошибки загрузки (' + res.errors.length + '): ' + first.filename + ' — ' + first.error
                    + '. Проверьте API ключ или переключите хостинг в настройках.',
                    'error'
                );
            } else if (res.uploaded > 0) {
                showToast('Загружено на хостинг: ' + res.uploaded + ' файл(ов) через ' + res.provider + '.', 'ok');
            } else {
                showToast('Нет файлов без ссылок — всё уже загружено.', 'ok');
            }
        } catch (err) {
            showToast('Не удалось загрузить на хостинг: ' + err.message, 'error');
        } finally {
            els.uploadAllBtn.disabled = false;
            els.uploadAllBtn.textContent = originalText;
        }
    }

    /* ---------- Модальное окно просмотра фото и видео ---------- */

    function openViewer(file) {
        if (file.media_type === 'video') {
            els.modalImage.hidden = true;
            els.modalVideo.hidden = false;
            els.modalVideo.src = file.url;
        } else {
            els.modalVideo.pause();
            els.modalVideo.removeAttribute('src');
            els.modalVideo.load();
            els.modalVideo.hidden = true;
            els.modalImage.hidden = false;
            els.modalImage.src = file.url;
        }
        els.modal.hidden = false;
    }

    function closeViewer() {
        els.modal.hidden = true;
        els.modalImage.src = '';
        els.modalImage.hidden = true;
        // v1.2.6: останавливаем видео и очищаем src — иначе оно играет в фоне.
        els.modalVideo.pause();
        els.modalVideo.removeAttribute('src');
        els.modalVideo.load();
        els.modalVideo.hidden = true;
    }

    els.modal.addEventListener('click', closeViewer);
    // Клик по самому видео (плеер, перемотка) не закрывает модалку.
    els.modalVideo.addEventListener('click', (e) => e.stopPropagation());
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape') return;
        if (!els.ydHelpModal.hidden) { closeYdHelp(); return; }
        if (!els.modal.hidden) closeViewer();
    });

    /* ---------- Видеохостинг Яндекс.Диск ---------- */

    // Человекочитаемые имена провайдеров видеохостинга для бейджей ленты.
    const PROVIDER_LABELS = {
        yandex_disk: 'Яндекс.Диск',
    };

    function setYdStatus(text, type) {
        els.ydStatus.textContent = text;
        els.ydStatus.className = 'yd-status' + (type ? ' ' + type : '');
    }

    // Если вставили URL с access_token=... или строку с префиксом «OAuth » —
    // вырезаем чистый токен и подсказываем это.
    function extractYandexTokenFromInput(raw) {
        let text = String(raw || '').trim();
        if (!text) return '';
        const m = /access_token=([^&\s#]+)/.exec(text);
        if (m) return m[1];
        text = text.replace(/^oauth\s+/i, '').trim();
        return text;
    }

    els.ydTokenInput.addEventListener('input', () => {
        const raw = els.ydTokenInput.value;
        if (!/access_token=|^oauth\s/i.test(raw.trim())) return;
        const clean = extractYandexTokenFromInput(raw);
        if (clean && clean !== raw.trim()) {
            els.ydTokenInput.value = clean;
            setYdStatus('Токен очищен от лишнего — нажмите «Проверить».', 'ok');
        }
    });

    els.ydToggleTokenBtn.addEventListener('click', () => {
        const showing = els.ydTokenInput.type === 'text';
        els.ydTokenInput.type = showing ? 'password' : 'text';
        els.ydToggleTokenBtn.title = showing ? 'Показать токен' : 'Скрыть токен';
    });

    async function checkYandexToken() {
        els.ydCheckBtn.disabled = true;
        setYdStatus('Проверяю токен Яндекс.Диска…');
        try {
            const res = await fetchJSON('/api/yandex-disk/check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ access_token: els.ydTokenInput.value.trim() }),
            });
            if (res.clean_token) els.ydTokenInput.value = res.clean_token;
            setYdStatus(
                'Подключено: ' + (res.name || 'Яндекс.Диск') +
                ' (свободно ' + (typeof res.free_gb === 'number' ? res.free_gb : '?') + ' ГБ) ✓. Не забудьте сохранить настройки.',
                'ok'
            );
        } catch (err) {
            setYdStatus(err.message, 'error');
        } finally {
            els.ydCheckBtn.disabled = false;
        }
    }

    els.ydCheckBtn.addEventListener('click', checkYandexToken);

    function openYdHelp() { els.ydHelpModal.hidden = false; }
    function closeYdHelp() { els.ydHelpModal.hidden = true; }

    els.ydHelpBtn.addEventListener('click', openYdHelp);
    els.ydHelpCloseBtn.addEventListener('click', closeYdHelp);
    // Закрытие инструкции по клику на затемнённый фон.
    els.ydHelpModal.addEventListener('click', (e) => {
        if (e.target === els.ydHelpModal) closeYdHelp();
    });

    /* ---------- Выдвижная шторка подключения ---------- */

    function isDrawerCollapsed() {
        return els.drawerWrapper.classList.contains('collapsed');
    }

    function collapseDrawer() {
        els.drawerWrapper.classList.add('collapsed');
        if (workContent) workContent.classList.add('drawer-collapsed');
    }

    function expandDrawer() {
        els.drawerWrapper.classList.remove('collapsed');
        if (workContent) workContent.classList.remove('drawer-collapsed');
    }

    function toggleDrawer() {
        if (isDrawerCollapsed()) expandDrawer();
        else collapseDrawer();
    }

    async function pollMobileStatus() {
        try {
            const status = await fetchJSON('/api/mobile/status');
            // Индикатор онлайна телефона на язычке.
            els.phoneDot.classList.toggle('online', status.is_online === true);
            // Авто-сворачивание при первом обнаружении подключения телефона.
            if (status.should_auto_collapse === true && !isDrawerCollapsed()) {
                collapseDrawer();
            }
        } catch (_) {
            // Сервер недоступен — помечаем телефон оффлайн, не мешаем пользователю.
            els.phoneDot.classList.remove('online');
        }
    }

    /* ---------- Вкладки конструктора ---------- */

    function switchTab(name) {
        const fillActive = name === 'fill';
        els.tabFillBtn.classList.toggle('active', fillActive);
        els.tabEditorBtn.classList.toggle('active', !fillActive);
        els.tabFill.hidden = !fillActive;
        els.tabEditor.hidden = fillActive;
        // v1.1.0: при переходе на вкладку «Редактор шаблонов» шпаргалка
        // гарантированно перерисовывается со всеми сохранёнными тегами.
        if (!fillActive) renderCheatsheet();
    }

    /* ---------- Версия и автообновления (Milestone 5) ---------- */

    let updateInfo = null; // Последний результат /api/update/check

    async function loadVersionInfo() {
        try {
            const info = await fetchJSON('/api/version');
            els.versionBadge.textContent = 'v' + (info.version || '?');
            if (info.repo_configured === true) checkForUpdates(true);
        } catch (err) {
            console.error('Не удалось получить версию:', err);
        }
    }

    // Человекочитаемое описание причин ошибки проверки обновлений (v1.0.3):
    // раньше любая ошибка тихо показывала «Обновлений нет».
    function updateCheckErrorMessage(reason) {
        if (reason === 'asset_missing') return 'к новому релизу не прикреплён MatreshkaHelper.exe';
        if (reason.startsWith('network_error')) return 'сеть недоступна или GitHub не отвечает';
        if (reason.startsWith('http_error')) return 'GitHub вернул ошибку HTTP (' + reason.replace('http_error_', '') + ')';
        if (reason === 'no_releases') return 'на GitHub ещё нет ни одного релиза';
        return reason || 'неизвестная ошибка';
    }

    async function checkForUpdates(silent) {
        els.versionBadge.disabled = true;
        try {
            const result = await fetchJSON('/api/update/check');
            updateInfo = result;
            if (result.update_available === true && result.download_url) {
                els.updateBtn.textContent = 'Обновить до v' + result.latest_version;
                els.updateBtn.hidden = false;
                if (!silent) showToast('Доступна новая версия v' + result.latest_version, 'ok');
            } else {
                els.updateBtn.hidden = true;
                if (!silent) {
                    const reason = String(result.reason || '');
                    if (reason.startsWith('network_error') || reason.startsWith('http_error')
                        || reason === 'asset_missing' || reason === 'bad_response' || reason === 'no_releases') {
                        // Реальная ошибка проверки — показываем причину, а не «актуальную версию».
                        showToast('Не удалось проверить обновления: ' + updateCheckErrorMessage(reason), 'error');
                    } else if (reason === 'up_to_date') {
                        // Версия действительно совпадает с релизом или новее.
                        showToast('Обновлений нет — установлена актуальная версия.', 'ok');
                    }
                    // reason === 'repo_not_set' — автообновления не настроены, молчим.
                }
            }
        } catch (err) {
            if (!silent) showToast('Не удалось проверить обновления: ' + err.message, 'error');
        } finally {
            els.versionBadge.disabled = false;
        }
    }

    async function installUpdate() {
        if (!updateInfo || !updateInfo.download_url) return;
        const ok = confirm('Доступна новая версия v' + updateInfo.latest_version
            + '. Скачать и установить обновление?');
        if (!ok) return;

        els.updateBtn.disabled = true;
        els.updateBtn.textContent = 'Скачивание...';
        try {
            await fetchJSON('/api/update/install', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ download_url: updateInfo.download_url }),
            });
            showToast('Обновление установлено, перезапуск...', 'ok');
            setTimeout(() => { window.location.reload(); }, 3000);
        } catch (err) {
            showToast('Не удалось установить обновление: ' + err.message, 'error');
            els.updateBtn.disabled = false;
            els.updateBtn.textContent = 'Обновить до v' + updateInfo.latest_version;
        }
    }

    /* ---------- Инициализация и polling ---------- */

    els.saveSettingsBtn.addEventListener('click', saveSettings);
    els.apiKeyInput.addEventListener('input', () => {
        apiKeysState[currentKeyProvider] = els.apiKeyInput.value;
    });

    // v1.2.0: чекбокс «Не удалять» мгновенно блокирует/разблокирует степпер.
    els.autoDeleteDisabled.addEventListener('change', updateTtlLockState);

    // v1.2.0: переключение режима просмотра результата (BB-код / Предпросмотр).
    document.querySelectorAll('.preview-mode-btn').forEach((btn) => {
        btn.addEventListener('click', () => setReportPreviewMode(btn.dataset.mode));
    });

    // v1.2.0: живой поиск по названию шаблона.
    els.templateSearch.addEventListener('input', renderEditorList);

    // v1.1.1: кастомный тёмный степпер «Автоудаление скринов (часов)» —
    // шаг 1 час, зажим в пределах 1..720.
    const TTL_MIN = 1;
    const TTL_MAX = 720;

    function stepTtl(delta) {
        const current = parseInt(els.ttlInput.value, 10);
        const base = Number.isFinite(current) ? current : TTL_MIN;
        els.ttlInput.value = String(Math.min(TTL_MAX, Math.max(TTL_MIN, base + delta)));
    }

    document.getElementById('ttl-dec-btn').addEventListener('click', () => stepTtl(-1));
    document.getElementById('ttl-inc-btn').addEventListener('click', () => stepTtl(1));
    els.newSessionBtn.addEventListener('click', createNewSession);
    els.refreshBtn.addEventListener('click', () => loadFiles(true));
    els.uploadAllBtn.addEventListener('click', uploadAllToHosting);
    els.drawerTab.addEventListener('click', toggleDrawer);

    els.tabFillBtn.addEventListener('click', () => switchTab('fill'));
    els.tabEditorBtn.addEventListener('click', () => switchTab('editor'));
    els.saveProfileBtn.addEventListener('click', saveProfile);
    els.autofillHeader.addEventListener('click', () => setAutofillCollapsed(!isAutofillCollapsed()));
    els.addTagBtn.addEventListener('click', () => addCustomTagRow('', ''));
    els.profNick.addEventListener('input', updateAutofillStatus);
    els.profServer.addEventListener('input', updateAutofillStatus);
    els.tutorialBtn.addEventListener('click', startTutorial);
    els.versionBadge.addEventListener('click', () => checkForUpdates(false));
    els.updateBtn.addEventListener('click', installUpdate);
    els.buildBtn.addEventListener('click', buildBBCode);
    els.previewHead.addEventListener('click', () => {
        const collapsed = els.previewWrap.classList.toggle('collapsed');
        els.previewToggle.textContent = collapsed ? '\u25B6' : '\u25BC';
    });
    els.newTplBtn.addEventListener('click', startNewTemplate);
    els.saveTplBtn.addEventListener('click', saveTemplate);
    els.exportTplBtn.addEventListener('click', exportTemplates);
    els.importTplBtn.addEventListener('click', () => els.importTplInput.click());
    els.importTplInput.addEventListener('change', () => {
        const file = els.importTplInput.files && els.importTplInput.files[0];
        if (file) importTemplates(file);
    });

    /* ---------- Пошаговый Spotlight-туториал (только ПК, Milestone 4.1) ---------- */

    const TUTORIAL_STEPS = [
        {
            target: () => document.getElementById('qr-box'),
            text: 'Отсканируйте QR-код камерой телефона в той же Wi-Fi сети, чтобы быстро скидывать скриншоты.',
            before: () => {
                drawerWasCollapsedBeforeTutorial = isDrawerCollapsed();
                expandDrawer();
            },
        },
        {
            target: () => document.getElementById('feed'),
            text: 'Все отправленные с телефона скрины мгновенно появляются здесь. Вы можете менять их порядок стрелками \u2191/\u2193.',
        },
        {
            // С v1.0.2 подсвечиваем сам аккордеон «Автоподстановка в шаблоны»
            // (#autofill-card), а не блок табов: карточку перенесли наверх рабочей зоны.
            target: () => document.getElementById('autofill-card'),
            text: 'Выберите готовый код подачи и один раз заполните свои данные (ник, фракцию, ранг) — они подставятся сами.',
            before: () => {
                // На этом шаге гарантированно раскрываем аккордеон автоподстановки,
                // чтобы рамка туториала мерилась по полной карточке.
                autofillWasCollapsedBeforeTutorial = isAutofillCollapsed();
                autofillTouchedByTutorial = true;
                setAutofillCollapsed(false);
            },
        },
        {
            target: () => document.getElementById('dynamic-form'),
            text: 'Перетащите нужные скриншоты мышкой из правой ленты прямо в слот или нажмите «+ В слот».',
        },
        {
            target: () => document.getElementById('build-btn'),
            text: 'Нажмите кнопку — программа сама зальёт фото на хостинг, видео на Яндекс.Диск и скопирует готовый код для форума в буфер обмена.',
        },
    ];

    let tutorialActive = false;
    let tutorialIndex = 0;
    let drawerWasCollapsedBeforeTutorial = false;
    let autofillWasCollapsedBeforeTutorial = false;
    let autofillTouchedByTutorial = false;
    let tutSpotlightEl = null;
    let tutCardEl = null;

    function buildTutCard() {
        const card = document.createElement('div');
        card.className = 'tut-card';

        const label = document.createElement('div');
        label.className = 'tut-step-label';
        label.textContent = 'Шаг ' + (tutorialIndex + 1) + ' из ' + TUTORIAL_STEPS.length;
        card.appendChild(label);

        const text = document.createElement('div');
        text.className = 'tut-text';
        text.textContent = TUTORIAL_STEPS[tutorialIndex].text;
        card.appendChild(text);

        const actions = document.createElement('div');
        actions.className = 'tut-actions';

        const skipBtn = document.createElement('button');
        skipBtn.type = 'button';
        skipBtn.className = 'tut-skip';
        skipBtn.textContent = 'Пропустить';
        skipBtn.addEventListener('click', finishTutorial);

        const nextBtn = document.createElement('button');
        nextBtn.type = 'button';
        nextBtn.className = 'btn';
        nextBtn.textContent = tutorialIndex === TUTORIAL_STEPS.length - 1 ? 'Готово' : 'Далее \u2192';
        nextBtn.addEventListener('click', () => {
            if (tutorialIndex === TUTORIAL_STEPS.length - 1) finishTutorial();
            else { tutorialIndex += 1; showTutorialStep(); }
        });

        actions.appendChild(skipBtn);
        actions.appendChild(nextBtn);
        card.appendChild(actions);
        return card;
    }

    function positionTutCard(rect) {
        const margin = 16;
        const cardW = tutCardEl.offsetWidth;
        const cardH = tutCardEl.offsetHeight;

        // Предпочтительно под целью; если не влезает — над ней.
        let top = rect.bottom + margin;
        if (top + cardH > window.innerHeight - margin) {
            top = rect.top - cardH - margin;
        }
        let left = rect.left + rect.width / 2 - cardW / 2;

        // Жёсткий клампинг: карточка никогда не уходит за края окна браузера.
        top = Math.min(Math.max(16, top), Math.max(16, window.innerHeight - cardH - 16));
        left = Math.min(Math.max(16, left), Math.max(16, window.innerWidth - cardW - 16));

        tutCardEl.style.top = top + 'px';
        tutCardEl.style.left = left + 'px';
    }

    function clearTutLayers() {
        if (tutSpotlightEl) { tutSpotlightEl.remove(); tutSpotlightEl = null; }
        if (tutCardEl) { tutCardEl.remove(); tutCardEl = null; }
    }

    // Карточка по центру экрана — когда рамку показывать не к чему.
    function showCenteredTutCard() {
        clearTutLayers();
        tutCardEl = buildTutCard();
        tutCardEl.classList.add('centered');
        document.body.appendChild(tutCardEl);
    }

    function renderSpotlight(target) {
        // Прокручиваем цель в видимую зону (.work-content / .feed) до замеров.
        target.scrollIntoView({ behavior: 'instant', block: 'center' });
        const rect = target.getBoundingClientRect();

        if (rect.width === 0 || rect.height === 0) {
            // Цель невидима — скрываем только рамку, карточку показываем по центру.
            showCenteredTutCard();
            return;
        }

        clearTutLayers();

        const spot = document.createElement('div');
        spot.className = 'tut-spotlight';
        spot.style.left = (rect.left - 4) + 'px';
        spot.style.top = (rect.top - 4) + 'px';
        spot.style.width = (rect.width + 8) + 'px';
        spot.style.height = (rect.height + 8) + 'px';
        document.body.appendChild(spot);
        tutSpotlightEl = spot;

        tutCardEl = buildTutCard();
        document.body.appendChild(tutCardEl);
        positionTutCard(rect);
    }

    async function showTutorialStep() {
        const step = TUTORIAL_STEPS[tutorialIndex];
        let needsSettleDelay = false;

        if (step.before) {
            step.before();
            needsSettleDelay = true;
        } else if (tutorialIndex > 0 && !isDrawerCollapsed()) {
            // После шага 1 сворачиваем шторку, чтобы она не перекрывала рабочую зону.
            collapseDrawer();
            needsSettleDelay = true;
        }
        if (needsSettleDelay) {
            // Даём анимации шторки завершиться, прежде чем мерить геометрию.
            await new Promise(resolve => setTimeout(resolve, 400));
        }

        const target = step.target();
        if (!target) {
            // Элемент не найден в DOM — показываем только карточку по центру экрана.
            showCenteredTutCard();
            return;
        }
        renderSpotlight(target);
    }

    function startTutorial() {
        if (tutorialActive) return;
        tutorialActive = true;
        tutorialIndex = 0;
        autofillTouchedByTutorial = false;
        showTutorialStep();
    }

    function finishTutorial() {
        tutorialActive = false;
        clearTutLayers();
        try { localStorage.setItem('mh_tutorial_done', '1'); } catch (_) { /* приватный режим */ }
        // Восстанавливаем исходное состояние шторки после туториала.
        if (drawerWasCollapsedBeforeTutorial) collapseDrawer();
        else expandDrawer();
        // И возвращаем аккордеон автоподстановки в прежнее состояние,
        // если туториал успел раскрыть его на своём шаге.
        if (autofillTouchedByTutorial) setAutofillCollapsed(autofillWasCollapsedBeforeTutorial);
    }

    /* ---------- Инициализация и polling ---------- */

    async function init() {
        renderCheatsheet();
        loadVersionInfo();
        await Promise.all([loadInfo(), loadProfile(), loadTemplates()]);
        await loadFiles(true);
        setInterval(() => { loadFiles(false); pollMobileStatus(); }, POLL_INTERVAL_MS);

        // Автозапуск туториала при первом открытии ПК-страницы.
        let tutorialDone = false;
        try { tutorialDone = localStorage.getItem('mh_tutorial_done') === '1'; } catch (_) { /* приватный режим */ }
        if (!tutorialDone) setTimeout(startTutorial, 600);
    }

    init();
})();