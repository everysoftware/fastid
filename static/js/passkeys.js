'use strict';

import {authClient} from './dependencies.js';
import {
    isWebAuthnSupported,
    prepareCreationOptions,
    serializeRegistrationCredential,
} from './webauthn.js';

document.addEventListener('DOMContentLoaded', () => {
    const page = document.getElementById('passkeysPage');
    if (!page) return;

    const countBadge = document.getElementById('passkeysCountBadge');
    const messageEl = document.getElementById('passkeysMessage');
    const unsupportedEl = document.getElementById('passkeysUnsupported');
    const addForm = document.getElementById('addPasskeyForm');
    const nameInput = document.getElementById('passkeyNameInput');
    const addBtn = document.getElementById('addPasskeyBtn');
    const listEl = document.getElementById('passkeysList');

    function showMessage(text, isError = false) {
        messageEl.textContent = text;
        messageEl.className = `totp-feedback ${isError ? 'is-error' : 'is-success'}`;
    }

    function formatDate(isoString) {
        if (!isoString) return '';
        const date = new Date(isoString);
        if (Number.isNaN(date.getTime())) return isoString;
        return date.toISOString().slice(0, 10);
    }

    function updateBadge(count) {
        if (!countBadge) return;
        countBadge.classList.toggle('is-enabled', count > 0);
        countBadge.textContent = count > 0 ? t('%(n)s registered').replace('%(n)s', String(count)) : t('Off');
    }

    function renderList(items) {
        listEl.innerHTML = '';
        updateBadge(items.length);

        if (!items.length) {
            const empty = document.createElement('p');
            empty.id = 'passkeysEmptyState';
            empty.className = 'text-muted small mb-0';
            empty.textContent = t('No passkeys registered yet.');
            listEl.appendChild(empty);
            return;
        }

        items.forEach((pk) => {
            const row = document.createElement('div');
            row.className = 'passkey-item';
            row.dataset.passkeyId = pk.id;
            row.dataset.passkeyName = pk.name;

            const main = document.createElement('div');
            main.className = 'passkey-item-main';

            const titleRow = document.createElement('div');
            titleRow.className = 'passkey-item-title-row';

            const nameEl = document.createElement('strong');
            nameEl.className = 'passkey-item-name';
            nameEl.textContent = pk.name;
            titleRow.appendChild(nameEl);

            if (pk.backup_state) {
                const syncedBadge = document.createElement('span');
                syncedBadge.className = 'totp-status-badge is-enabled';
                syncedBadge.textContent = t('Synced passkey');
                titleRow.appendChild(syncedBadge);
            }

            const meta = document.createElement('div');
            meta.className = 'passkey-item-meta text-muted small';

            const addedSpan = document.createElement('span');
            addedSpan.textContent = `${t('Added')}: ${formatDate(pk.created_at)}`;
            meta.appendChild(addedSpan);

            const usedSpan = document.createElement('span');
            usedSpan.textContent = pk.last_used_at
                ? ` · ${t('Last used')}: ${formatDate(pk.last_used_at)}`
                : ` · ${t('Never used')}`;
            meta.appendChild(usedSpan);

            main.appendChild(titleRow);
            main.appendChild(meta);

            const actions = document.createElement('div');
            actions.className = 'passkey-item-actions';

            const renameBtn = document.createElement('button');
            renameBtn.type = 'button';
            renameBtn.className = 'btn btn-outline-primary btn-sm passkey-rename-btn';
            renameBtn.textContent = t('Rename');

            const deleteBtn = document.createElement('button');
            deleteBtn.type = 'button';
            deleteBtn.className = 'btn btn-outline-danger btn-sm passkey-delete-btn';
            deleteBtn.textContent = t('Delete');

            actions.appendChild(renameBtn);
            actions.appendChild(deleteBtn);

            row.appendChild(main);
            row.appendChild(actions);
            listEl.appendChild(row);
        });
    }

    async function refreshPasskeys() {
        const res = await authClient.get('/mfa/passkeys');
        if (!res || !res.ok) return;
        const items = await res.json();
        renderList(items);
    }

    if (!isWebAuthnSupported()) {
        unsupportedEl?.classList.remove('d-none');
        if (addBtn) addBtn.disabled = true;
    }

    addForm?.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!isWebAuthnSupported()) return;

        const name = (nameInput?.value || '').trim() || 'Passkey';
        if (addBtn) addBtn.disabled = true;
        try {
            const optionsRes = await authClient.post('/mfa/passkeys/register/options', {}, {});
            if (!optionsRes || !optionsRes.ok) return;
            const {challenge_id: challengeId, options} = await optionsRes.json();

            const publicKey = prepareCreationOptions(options);
            const credential = await navigator.credentials.create({publicKey});
            if (!credential) {
                showMessage(t('Passkey registration was cancelled.'), true);
                return;
            }

            const verifyRes = await authClient.post('/mfa/passkeys/register/verify', {}, {
                challenge_id: challengeId,
                name,
                credential: serializeRegistrationCredential(credential),
            });
            if (!verifyRes || !verifyRes.ok) return;

            if (nameInput) nameInput.value = '';
            await refreshPasskeys();
            showMessage(t('Passkey added successfully.'));
        } catch (err) {
            if (err && (err.name === 'NotAllowedError' || err.name === 'AbortError')) {
                showMessage(t('Passkey registration was cancelled.'), true);
            } else {
                showMessage(t('Failed to register passkey.'), true);
            }
        } finally {
            if (addBtn) addBtn.disabled = false;
        }
    });

    listEl?.addEventListener('click', async (event) => {
        const target = event.target;
        if (!(target instanceof HTMLElement)) return;
        const row = target.closest('.passkey-item');
        if (!row) return;
        const passkeyId = row.dataset.passkeyId;
        const currentName = row.dataset.passkeyName || '';

        if (target.classList.contains('passkey-rename-btn')) {
            const nextName = window.prompt(t('Enter a new name for this passkey:'), currentName);
            if (!nextName || !nextName.trim() || nextName.trim() === currentName) return;
            const res = await authClient.patch(`/mfa/passkeys/${passkeyId}`, {}, {name: nextName.trim()});
            if (!res || !res.ok) return;
            await refreshPasskeys();
            showMessage(t('Passkey renamed.'));
            return;
        }

        if (target.classList.contains('passkey-delete-btn')) {
            const confirmed = window.confirm(t('Remove this passkey from your account?'));
            if (!confirmed) return;
            const res = await authClient.delete(`/mfa/passkeys/${passkeyId}`);
            if (!res || !res.ok) return;
            await refreshPasskeys();
            showMessage(t('Passkey removed.'));
        }
    });
});
