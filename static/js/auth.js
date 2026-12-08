'use strict';

import {authClient} from './dependencies.js';

document.addEventListener('DOMContentLoaded', () => {
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        const credsStep = document.getElementById('loginCredentialsStep');
        const mfaStep = document.getElementById('loginMfaStep');
        const mfaCodeInput = document.getElementById('mfaCode');
        const mfaBackBtn = document.getElementById('mfaBackBtn');
        let activeMfaToken = null;

        if (mfaBackBtn) {
            mfaBackBtn.addEventListener('click', () => {
                activeMfaToken = null;
                if (mfaCodeInput) {
                    mfaCodeInput.value = '';
                    mfaCodeInput.required = false;
                }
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
                if (mfaRes.ok) {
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
            if (response.ok) {
                const data = await response.json();
                if (data && data.mfa_required && data.mfa_token) {
                    activeMfaToken = data.mfa_token;
                    credsStep?.classList.add('d-none');
                    mfaStep?.classList.remove('d-none');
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
