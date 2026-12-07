(() => {
  const media = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)");
  const syncTheme = (dark) => {
    if (dark) {
      document.documentElement.setAttribute("data-bs-theme", "dark");
    } else {
      document.documentElement.removeAttribute("data-bs-theme");
    }
  };
  if (media) {
    syncTheme(media.matches);
    media.addEventListener("change", (event) => syncTheme(event.matches));
  }

  document.addEventListener("click", async (event) => {
    const toggleBtn = event.target.closest("[data-toggle-password]");
    if (toggleBtn) {
      const input = document.getElementById(toggleBtn.getAttribute("data-toggle-password"));
      if (input) {
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        const icon = toggleBtn.querySelector("i");
        if (icon) {
          icon.className = show ? "fa-regular fa-eye-slash" : "fa-regular fa-eye";
        }
      }
      return;
    }

    const genBtn = event.target.closest("[data-generate-password]");
    if (genBtn) {
      const ids = (genBtn.getAttribute("data-generate-password") || "").split(",");
      const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*";
      const bytes = new Uint8Array(18);
      window.crypto.getRandomValues(bytes);
      const generated = Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("");
      ids.forEach((id) => {
        const input = document.getElementById(id.trim());
        if (input) {
          input.value = generated;
          input.type = "text";
        }
      });
      return;
    }

    const ttlBtn = event.target.closest("[data-set-ttl]");
    if (ttlBtn) {
      const ttlInput = document.getElementById("tok-ttl");
      if (ttlInput) {
        ttlInput.value = ttlBtn.getAttribute("data-set-ttl") || "3600";
      }
      return;
    }

    const copyBtn = event.target.closest("[data-copy-target]");
    if (copyBtn) {
      const target = document.getElementById(copyBtn.getAttribute("data-copy-target"));
      if (!target) return;
      const prefix = copyBtn.getAttribute("data-copy-prefix") || "";
      const text = prefix + target.textContent.trim();
      try {
        await navigator.clipboard.writeText(text);
        const original = copyBtn.innerHTML;
        copyBtn.innerHTML = '<i class="fa-solid fa-check me-1"></i> ';
        copyBtn.appendChild(document.createTextNode(copyBtn.getAttribute("data-copied-label") || "Copied"));
        setTimeout(() => {
          copyBtn.innerHTML = original;
        }, 1600);
      } catch {
        // Clipboard API may be unavailable in insecure contexts.
      }
    }
  });
})();

document.addEventListener('click', (event) => {
  for (const menu of document.querySelectorAll('.lang-switch[open]')) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});
