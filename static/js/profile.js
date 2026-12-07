'use strict';
import {profileClient} from './dependencies.js';

const status = document.getElementById('profileStatus');
const avatarFile = document.getElementById('avatarFile');
const preview = document.getElementById('avatarPreview');
let previewUrl;
function reportError(message) {
    status.dataset.error = 'true';
    status.textContent = message;
}
function fileError(file) {
    if (file.size > 5 * 1024 * 1024) return t('Choose a photo no larger than 5 MB.');
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) return t('Choose a JPEG, PNG or WebP image.');
    return '';
}
avatarFile.addEventListener('change', () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    preview.hidden = true;
    preview.removeAttribute('src');
    status.textContent = '';
    const file = avatarFile.files[0];
    document.getElementById('avatarUploadBtn').disabled = !file || Boolean(fileError(file));
    document.getElementById('avatarFileName').textContent = file?.name || t('Choose a photo');
    document.getElementById('avatarFileMeta').textContent = file ? `${(file.size / 1024 / 1024).toFixed(1)} ${t('MB')} · ${t('Ready to upload')}` : t('Browse files on your device');
    if (!file) return;
    const error = fileError(file);
    if (error) { reportError(error); return; }
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
    preview.hidden = false;
});
preview.addEventListener('error', () => {
    preview.hidden = true;
    document.getElementById('avatarUploadBtn').disabled = true;
    reportError(t('Could not preview this image. Choose a valid JPEG, PNG or WebP.'));
});
window.addEventListener('pagehide', () => { if (previewUrl) URL.revokeObjectURL(previewUrl); });
async function update(path, method, body, headers = {}) {
    status.textContent = '';
    delete status.dataset.error;
    try {
        const response = await fetch(`${profileClient.baseUrl}${path}`, {method, body, headers, credentials: 'include'});
        if (!response.ok) {
            const data = await response.json();
            reportError(typeof data.detail === 'string' ? data.detail : (data.msg && t(data.msg)) || t('Could not save your changes. Please try again.'));
            return false;
        }
        return true;
    } catch {
        reportError(t('Connection failed. Please try again.'));
        return false;
    }
}
function busy(form, active) {
    form.setAttribute('aria-busy', String(active));
    for (const button of form.querySelectorAll('button')) button.disabled = active;
}
document.getElementById('editProfileForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    busy(form, true);
    const ok = await update('/users/me/profile', 'PATCH', JSON.stringify({first_name: document.getElementById('firstName').value, last_name: document.getElementById('lastName').value}), {'Content-Type': 'application/json'});
    if (ok) location.reload();
    else busy(form, false);
});
document.getElementById('avatarForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const file = document.getElementById('avatarFile').files[0];
    if (!file) return;
    const error = fileError(file);
    if (error) { reportError(error); return; }
    busy(form, true);
    const ok = await update('/users/me/avatar', 'POST', file, {'Content-Type': file.type, 'X-FastID-Avatar': '1'});
    if (ok) location.reload();
    else busy(form, false);
});
document.getElementById('avatarRemoveBtn')?.addEventListener('click', async () => {
    const form = document.getElementById('avatarForm');
    busy(form, true);
    const ok = await update('/users/me/avatar', 'DELETE', undefined, {'X-FastID-Avatar': '1'});
    if (ok) location.reload();
    else busy(form, false);
});
