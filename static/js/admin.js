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
        toggleBtn.setAttribute("aria-pressed", show ? "true" : "false");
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
  const CYRILLIC_SLUG = {
    а: "a",
    б: "b",
    в: "v",
    г: "g",
    д: "d",
    е: "e",
    ё: "e",
    ж: "zh",
    з: "z",
    и: "i",
    й: "y",
    к: "k",
    л: "l",
    м: "m",
    н: "n",
    о: "o",
    п: "p",
    р: "r",
    с: "s",
    т: "t",
    у: "u",
    ф: "f",
    х: "kh",
    ц: "ts",
    ч: "ch",
    ш: "sh",
    щ: "shch",
    ъ: "",
    ы: "y",
    ь: "",
    э: "e",
    ю: "yu",
    я: "ya",
  };

  const slugifyAppName = (value) => {
    const transliterated = value
      .toLowerCase()
      .replace(/[а-яё]/g, (char) => CYRILLIC_SLUG[char] ?? "");
    const ascii = transliterated
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^\x00-\x7f]/g, "");
    return ascii.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "app";
  };

  const initAppSlugSync = () => {
    for (const form of document.querySelectorAll('form[method="POST"], form[method="post"]')) {
      if (form.closest("#filter-sidebar")) continue;
      const nameInput = form.querySelector('input[name="name"]');
      const slugInput = form.querySelector('input[name="slug"]');
      const autoInput = form.querySelector('input[name="auto_slug"]');
      const hasRedirects = Boolean(form.querySelector('[name="redirect_uris"]'));
      if (!nameInput || !slugInput || (!autoInput && !hasRedirects)) continue;

      let autoSlug = autoInput ? autoInput.value === "on" : !slugInput.value.trim();
      const setAutoSlug = (enabled) => {
        autoSlug = enabled;
        if (autoInput) {
          autoInput.value = enabled ? "on" : "";
        }
      };

      const syncFromName = () => {
        if (!autoSlug) return;
        const raw = nameInput.value.trim();
        slugInput.value = raw ? slugifyAppName(raw) : "";
      };

      nameInput.addEventListener("input", syncFromName);
      slugInput.addEventListener("input", () => {
        setAutoSlug(!slugInput.value.trim());
      });

      if (autoSlug && nameInput.value.trim() && !slugInput.value.trim()) {
        syncFromName();
      }
    }
  };

  const initRedirectEditors = () => {
    const root = document.documentElement;
    const addText = root.getAttribute("data-add-label") || "Add";
    const addAria = root.getAttribute("data-add-redirect-label") || "Add redirect URI";
    const removeAria = root.getAttribute("data-remove-redirect-label") || "Remove redirect URI";
    const inputAria = root.getAttribute("data-redirect-label") || "Redirect URI";

    for (const field of document.querySelectorAll('textarea[name="redirect_uris"], input[name="redirect_uris"]')) {
      const form = field.closest("form");
      if (!form || form.method.toUpperCase() !== "POST" || field.closest("#filter-sidebar")) continue;
      if (field.type === "hidden" || field.dataset.redirectEnhanced === "true") continue;

      field.dataset.redirectEnhanced = "true";
      const placeholder = field.getAttribute("placeholder") || "https://app.example.com/callback";

      const editor = document.createElement("div");
      editor.className = "fid-redirect-editor";
      editor.setAttribute("data-redirect-editor", "");

      const list = document.createElement("div");
      list.className = "fid-redirect-list";
      list.setAttribute("data-redirect-list", "");

      const actions = document.createElement("div");
      actions.className = "fid-redirect-actions";

      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "btn btn-sm fid-redirect-add";
      addBtn.setAttribute("aria-label", addAria);
      addBtn.setAttribute("title", addAria);
      addBtn.innerHTML = '<i class="fa-solid fa-plus" aria-hidden="true"></i>';
      const addLabel = document.createElement("span");
      addLabel.textContent = addText;
      addBtn.appendChild(addLabel);
      actions.appendChild(addBtn);

      editor.appendChild(list);
      editor.appendChild(actions);

      const syncField = () => {
        const values = Array.from(list.querySelectorAll("input"))
          .map((input) => input.value.trim())
          .filter(Boolean);
        field.value = values.join(";");
      };

      const addRow = (initialValue = "", focus = false, afterRow = null) => {
        const row = document.createElement("div");
        row.className = "fid-redirect-row";

        const input = document.createElement("input");
        input.type = "url";
        input.className = "form-control";
        input.value = initialValue;
        input.placeholder = placeholder;
        input.setAttribute("aria-label", inputAria);
        input.addEventListener("input", syncField);
        input.addEventListener("paste", (event) => {
          const text = event.clipboardData?.getData("text") || "";
          if (!/[;\r\n]/.test(text)) return;
          const parts = text
            .split(/[;\r\n]+/)
            .map((part) => part.trim())
            .filter(Boolean);
          if (parts.length <= 1) return;
          event.preventDefault();
          input.value = parts[0];
          let anchor = row;
          for (const part of parts.slice(1)) {
            anchor = addRow(part, false, anchor);
          }
          syncField();
        });

        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "btn fid-redirect-remove";
        removeBtn.setAttribute("aria-label", removeAria);
        removeBtn.setAttribute("title", removeAria);
        removeBtn.innerHTML = '<i class="fa-solid fa-xmark" aria-hidden="true"></i>';
        removeBtn.addEventListener("click", () => {
          row.remove();
          syncField();
        });

        row.appendChild(input);
        row.appendChild(removeBtn);
        if (afterRow) {
          afterRow.after(row);
        } else {
          list.appendChild(row);
        }
        syncField();
        if (focus) {
          input.focus();
        }
        return row;
      };

      const existing = field.value
        .split(";")
        .map((uri) => uri.trim())
        .filter(Boolean);
      if (existing.length > 0) {
        existing.forEach((uri) => addRow(uri, false));
      } else {
        addRow("", false);
      }

      addBtn.addEventListener("click", () => addRow("", true));
      form.addEventListener("submit", syncField);

      if (field.id) {
        const label = form.querySelector(`label[for="${CSS.escape(field.id)}"]`);
        if (label) {
          label.addEventListener("click", (event) => {
            event.preventDefault();
            const firstInput = list.querySelector("input");
            if (firstInput) {
              firstInput.focus();
            } else {
              addRow("", true);
            }
          });
        }
      }

      field.hidden = true;
      field.setAttribute("aria-hidden", "true");
      field.after(editor);
    }
  };

  const initAdminDrawer = () => {
    const sidebar = document.getElementById("fid-admin-sidebar");
    if (!sidebar) return;

    const toggles = Array.from(document.querySelectorAll("[data-admin-drawer-toggle]"));
    const desktopMq = window.matchMedia("(min-width: 992px)");
    let lastTrigger = toggles[0] || null;

    const syncAriaAndInert = (open) => {
      const isDesktop = desktopMq.matches;
      sidebar.inert = !isDesktop && !open;
      toggles.forEach((btn) => {
        btn.setAttribute("aria-expanded", !isDesktop && open ? "true" : "false");
      });
    };

    const setDrawerOpen = (open, { restoreFocus = false } = {}) => {
      if (desktopMq.matches) {
        document.body.classList.remove("fid-drawer-open");
        syncAriaAndInert(false);
        return;
      }
      document.body.classList.toggle("fid-drawer-open", open);
      syncAriaAndInert(open);
      if (open) {
        window.requestAnimationFrame(() => {
          const closeBtn = sidebar.querySelector("[data-admin-drawer-close]");
          const firstLink = sidebar.querySelector("a.nav-link");
          (closeBtn || firstLink)?.focus();
        });
      } else if (restoreFocus && lastTrigger) {
        lastTrigger.focus();
      }
    };

    toggles.forEach((btn) => {
      btn.addEventListener("click", () => {
        lastTrigger = btn;
        const isOpen = document.body.classList.contains("fid-drawer-open");
        setDrawerOpen(!isOpen, { restoreFocus: isOpen });
      });
    });

    document.querySelectorAll("[data-admin-drawer-close]").forEach((el) => {
      el.addEventListener("click", () => {
        const restoreFocus = sidebar.contains(el);
        setDrawerOpen(false, { restoreFocus });
      });
    });

    sidebar.addEventListener("click", (event) => {
      if (desktopMq.matches) return;
      const navLink = event.target.closest("a.nav-link[href]");
      if (navLink && navLink.getAttribute("href") !== "#") {
        setDrawerOpen(false);
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      if (document.body.classList.contains("fid-drawer-open")) {
        event.preventDefault();
        setDrawerOpen(false, { restoreFocus: true });
      }
      for (const menu of document.querySelectorAll(".lang-switch[open]")) {
        menu.open = false;
        menu.querySelector("summary")?.focus();
      }
    });

    const handleBreakpoint = () => setDrawerOpen(false);
    if (desktopMq.addEventListener) {
      desktopMq.addEventListener("change", handleBreakpoint);
    } else if (desktopMq.addListener) {
      desktopMq.addListener(handleBreakpoint);
    }

    syncAriaAndInert(false);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      initAdminDrawer();
      initAppSlugSync();
      initRedirectEditors();
    });
  } else {
    initAdminDrawer();
    initAppSlugSync();
    initRedirectEditors();
  }
})();

document.addEventListener('click', (event) => {
  for (const menu of document.querySelectorAll('.lang-switch[open]')) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});
