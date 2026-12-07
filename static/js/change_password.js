'use strict';

import {profileClient} from "./dependencies.js";

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("changePasswordForm").addEventListener("submit", async (e) => {
        e.preventDefault();

        const newPassword = document.getElementById("newPassword").value;
        const confirmNewPassword = document.getElementById("confirmNewPassword").value;

        if (newPassword !== confirmNewPassword) {
            alert(t("New password and confirmation do not match."));
            return;
        }

        const passwordRegex = /^((?=.*\d)(?=.*[a-z])(?=.*[A-Z])(?=.*\W).{8,20})$/;
        if (!passwordRegex.test(newPassword)) {
            alert(t("Password must be at least 8 characters long and include a number and a special character."));
            return;
        }

        const body = {
            password: newPassword,
        };
        const response = await profileClient.patch("/users/me/password", {}, body);

        if (response) {
            alert(t("Password changed successfully!"));
            location.assign("/settings");
        }
    });
});
