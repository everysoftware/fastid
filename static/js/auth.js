'use strict';

import {authClient} from './dependencies.js';
import {
    isWebAuthnSupported,
    prepareRequestOptions,
    serializeAuthenticationCredential,
} from './webauthn.js';

document.addEventListener('DOMContentLoaded', () => {
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        const credsStep = document.getElementById('loginCredentialsStep');
        const mfaStep = document.getElementById('loginMfaStep');
        const mfaCodeInput = document.getElementById('mfaCode');
        const mfaBackBtn = document.getElementById('mfaBackBtn');
        const passkeyLoginBtn = document.getElementById('passkeyLoginBtn');
        const mfaPasskeyBtn = document.getElementById('mfaPasskeyBtn');
        let activeMfaToken = null;

        if (passkeyLoginBtn) {
            if (!isWebAuthnSupported()) {
                passkeyLoginBtn.classList.add('d-none');
            } else {
                passkeyLoginBtn.classList.remove('d-none');
                passkeyLoginBtn.addEventListener('click', async () => {
                passkeyLoginBtn.disabled = true;
                try {
                    const emailValue = (document.getElementById('email')?.value || '').trim();
                    const payload = emailValue ? {email: emailValue} : {};
                    const optionsRes = await authClient.post('/login/passkey/options', {}, payload);
                    if (!optionsRes || !optionsRes.ok) return;
                    const {challenge_id: challengeId, options} = await optionsRes.json();

                    const publicKey = prepareRequestOptions(options);
                    const credential = await navigator.credentials.get({publicKey});
                    if (!credential) return;

                    const verifyRes = await authClient.post('/login/passkey/verify', {}, {
                        challenge_id: challengeId,
                        credential: serializeAuthenticationCredential(credential),
                    });
                    if (verifyRes && verifyRes.ok) {
                        location.reload();
                    }
                } catch (err) {
                    if (err && (err.name === 'NotAllowedError' || err.name === 'AbortError')) {
                        return;
                    }
                    alert(t('Passkey verification failed'));
                } finally {
                    passkeyLoginBtn.disabled = false;
                }
            });
            }
        }

        if (mfaPasskeyBtn) {
            mfaPasskeyBtn.addEventListener('click', async () => {
                if (!activeMfaToken || !isWebAuthnSupported()) return;
                mfaPasskeyBtn.disabled = true;
                try {
                    const optionsRes = await authClient.post('/login/mfa/passkey/options', {}, {
                        mfa_token: activeMfaToken,
                    });
                    if (!optionsRes || !optionsRes.ok) return;
                    const {challenge_id: challengeId, options} = await optionsRes.json();

                    const publicKey = prepareRequestOptions(options);
                    const credential = await navigator.credentials.get({publicKey});
                    if (!credential) return;

                    const verifyRes = await authClient.post('/login/mfa/passkey/verify', {}, {
                        mfa_token: activeMfaToken,
                        challenge_id: challengeId,
                        credential: serializeAuthenticationCredential(credential),
                    });
                    if (verifyRes && verifyRes.ok) {
                        location.reload();
                    }
                } catch (err) {
                    if (err && (err.name === 'NotAllowedError' || err.name === 'AbortError')) {
                        return;
                    }
                    alert(t('Passkey verification failed'));
                } finally {
                    mfaPasskeyBtn.disabled = false;
                }
            });
        }

        if (mfaBackBtn) {
            mfaBackBtn.addEventListener('click', () => {
                activeMfaToken = null;
                if (mfaCodeInput) {
                    mfaCodeInput.value = '';
                    mfaCodeInput.required = false;
                }
                mfaPasskeyBtn?.classList.add('d-none');
                mfaStep?.classList.add('d-none');
                credsStep?.classList.remove('d-none');
            });
        }

        loginForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            if (activeMfaToken) {
                const code = (mfaCodeInput?.value || '').trim();
                const mfaRes = await authClient.post('/login/mfa', {}, {
                    mfa_token: activeMfaToken,
                    code: code,
                });
                if (mfaRes && mfaRes.ok) {
                    location.reload();
                }
                return;
            }
            const form = new URLSearchParams();
            form.append('grant_type', 'password');
            form.append('username', document.getElementById("email").value);
            form.append('password', document.getElementById("password").value);
            form.append('scope', '*');
            form.append('client_id', '');
            const response = await authClient.post('/login', {}, form);
            if (response && response.ok) {
                const data = await response.json();
                if (data && data.mfa_required && data.mfa_token) {
                    activeMfaToken = data.mfa_token;
                    credsStep?.classList.add('d-none');
                    mfaStep?.classList.remove('d-none');
                    if (mfaPasskeyBtn) {
                        const hasPasskey = Array.isArray(data.methods) && data.methods.includes('passkey') && isWebAuthnSupported();
                        mfaPasskeyBtn.classList.toggle('d-none', !hasPasskey);
                    }
                    if (mfaCodeInput) {
                        mfaCodeInput.required = true;
                        mfaCodeInput.focus();
                    }
                    return;
                }
                location.reload();
            }
        });
    }

    const registerForm = document.getElementById('registerForm');
    if (registerForm) {
        registerForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const password = document.getElementById("password").value;
            if (password !== document.getElementById("confirmPassword").value) {
                alert(t("Passwords do not match."));
                return;
            }
            const passwordRegex = /^((?=.*\d)(?=.*[a-z])(?=.*[A-Z])(?=.*\W).{8,20})$/;
            if (!passwordRegex.test(password)) {
                alert(t("Password must be at least 8 characters long and include a number and a special character."));
                return;
            }
            const body = {
                email: document.getElementById("email").value,
                password: password,
                first_name: document.getElementById("name").value
            }
            const response = await authClient.post("/register", {}, body);
            if (response.ok) {
                location.assign("/login");
            }
        });
    }
});
