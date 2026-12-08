'use strict';

import {authClient} from './dependencies.js';

document.addEventListener('DOMContentLoaded', () => {
    const page = document.getElementById('totpPage');
    if (!page) return;

    const statusBadge = document.getElementById('totpStatusBadge');
    const messageEl = document.getElementById('totpMessage');
    const setupSection = document.getElementById('totpSetupSection');
    const setupFlow = document.getElementById('totpSetupFlow');
    const qrBox = document.getElementById('totpQrBox');
    const secretText = document.getElementById('totpSecretText');
    const recoveryBanner = document.getElementById('totpRecoveryBanner');
    const recoveryList = document.getElementById('totpRecoveryList');
    const recoveryCount = document.getElementById('totpRecoveryCount');
    const manageSection = document.getElementById('totpManageSection');
    const disableSection = document.getElementById('totpDisableSection');

    let latestCodes = [];

    function showMessage(text, isError = false) {
        messageEl.textContent = text;
        messageEl.className = `totp-feedback ${isError ? 'is-error' : 'is-success'}`;
    }

    function setEnabledState(enabled, remaining) {
        statusBadge.textContent = enabled ? t('Enabled') : t('Off');
        statusBadge.classList.toggle('is-enabled', enabled);
        setupSection.classList.toggle('d-none', enabled);
        manageSection.classList.toggle('d-none', !enabled);
        disableSection.classList.toggle('d-none', !enabled);
        if (typeof remaining === 'number' && recoveryCount) {
            recoveryCount.textContent = String(remaining);
        }
    }

    function showRecoveryCodes(codes) {
        latestCodes = codes;
        recoveryList.innerHTML = '';
        codes.forEach((code) => {
            const li = document.createElement('li');
            const el = document.createElement('code');
            el.textContent = code;
            li.appendChild(el);
            recoveryList.appendChild(li);
        });
        recoveryBanner.classList.remove('d-none');
    }

    document.getElementById('startTotpSetupBtn')?.addEventListener('click', async () => {
        const res = await authClient.post('/mfa/totp/setup', {}, {});
        if (!res.ok) return;
        const data = await res.json();
        qrBox.innerHTML = data.qr_svg;
        secretText.textContent = data.secret;
        setupFlow.classList.remove('d-none');
        document.getElementById('confirmTotpCode')?.focus();
    });

    document.getElementById('copySecretBtn')?.addEventListener('click', async () => {
        if (!secretText.textContent) return;
        await navigator.clipboard.writeText(secretText.textContent);
        showMessage(t('Secret key copied to clipboard.'));
    });

    document.getElementById('confirmTotpForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const codeInput = document.getElementById('confirmTotpCode');
        const res = await authClient.post('/mfa/totp/confirm', {}, {code: codeInput.value.trim()});
        if (!res.ok) return;
        const data = await res.json();
        codeInput.value = '';
        setupFlow.classList.add('d-none');
        setEnabledState(true, data.recovery_codes.length);
        showRecoveryCodes(data.recovery_codes);
        showMessage(t('Two-factor authentication is now enabled.'));
    });

    document.getElementById('regenRecoveryForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const codeInput = document.getElementById('regenTotpCode');
        const res = await authClient.post('/mfa/totp/recovery-codes/regenerate', {}, {code: codeInput.value.trim()});
        if (!res.ok) return;
        const data = await res.json();
        codeInput.value = '';
        if (recoveryCount) recoveryCount.textContent = String(data.recovery_codes.length);
        showRecoveryCodes(data.recovery_codes);
        showMessage(t('New recovery codes generated. Previous codes are no longer valid.'));
    });

    document.getElementById('disableTotpForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const codeInput = document.getElementById('disableTotpCode');
        const res = await authClient.post('/mfa/totp/disable', {}, {code: codeInput.value.trim()});
        if (!res.ok) return;
        codeInput.value = '';
        recoveryBanner.classList.add('d-none');
        setEnabledState(false, 0);
        showMessage(t('Two-factor authentication has been disabled.'));
    });

    document.getElementById('copyRecoveryBtn')?.addEventListener('click', async () => {
        if (!latestCodes.length) return;
        await navigator.clipboard.writeText(latestCodes.join('\n'));
        showMessage(t('Recovery codes copied to clipboard.'));
    });

    document.getElementById('downloadRecoveryBtn')?.addEventListener('click', () => {
        if (!latestCodes.length) return;
        const blob = new Blob([latestCodes.join('\n') + '\n'], {type: 'text/plain;charset=utf-8'});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'fastid-recovery-codes.txt';
        a.click();
        URL.revokeObjectURL(url);
    });
});
