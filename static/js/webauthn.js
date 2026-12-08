'use strict';

export function isWebAuthnSupported() {
    return typeof window !== 'undefined' && typeof window.PublicKeyCredential !== 'undefined' && !!navigator.credentials;
}

export function base64urlToBuffer(base64url) {
    const padded = base64url.replace(/-/g, '+').replace(/_/g, '/');
    const padLength = (4 - (padded.length % 4)) % 4;
    const binary = atob(padded + '='.repeat(padLength));
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
        bytes[i] = binary.charCodeAt(i);
    }
    return bytes;
}

export function bufferToBase64url(buffer) {
    const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
    let binary = '';
    for (let i = 0; i < bytes.byteLength; i += 1) {
        binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function prepareCreationOptions(options) {
    const publicKey = {
        ...options,
        challenge: base64urlToBuffer(options.challenge),
        user: {
            ...options.user,
            id: base64urlToBuffer(options.user.id),
        },
    };
    if (Array.isArray(options.excludeCredentials)) {
        publicKey.excludeCredentials = options.excludeCredentials.map((cred) => ({
            ...cred,
            id: base64urlToBuffer(cred.id),
        }));
    }
    return publicKey;
}

export function prepareRequestOptions(options) {
    const publicKey = {
        ...options,
        challenge: base64urlToBuffer(options.challenge),
    };
    if (Array.isArray(options.allowCredentials)) {
        publicKey.allowCredentials = options.allowCredentials.map((cred) => ({
            ...cred,
            id: base64urlToBuffer(cred.id),
        }));
    }
    return publicKey;
}

export function serializeRegistrationCredential(credential) {
    const response = credential.response;
    const transports = typeof response.getTransports === 'function' ? response.getTransports() : undefined;
    const payload = {
        id: credential.id,
        rawId: bufferToBase64url(credential.rawId),
        type: credential.type,
        response: {
            attestationObject: bufferToBase64url(response.attestationObject),
            clientDataJSON: bufferToBase64url(response.clientDataJSON),
        },
        clientExtensionResults:
            typeof credential.getClientExtensionResults === 'function' ? credential.getClientExtensionResults() : {},
    };
    if (credential.authenticatorAttachment) {
        payload.authenticatorAttachment = credential.authenticatorAttachment;
    }
    if (Array.isArray(transports) && transports.length > 0) {
        payload.response.transports = transports;
    }
    return payload;
}

export function serializeAuthenticationCredential(credential) {
    const response = credential.response;
    const payload = {
        id: credential.id,
        rawId: bufferToBase64url(credential.rawId),
        type: credential.type,
        response: {
            authenticatorData: bufferToBase64url(response.authenticatorData),
            clientDataJSON: bufferToBase64url(response.clientDataJSON),
            signature: bufferToBase64url(response.signature),
        },
        clientExtensionResults:
            typeof credential.getClientExtensionResults === 'function' ? credential.getClientExtensionResults() : {},
    };
    if (credential.authenticatorAttachment) {
        payload.authenticatorAttachment = credential.authenticatorAttachment;
    }
    if (response.userHandle) {
        payload.response.userHandle = bufferToBase64url(response.userHandle);
    }
    return payload;
}
