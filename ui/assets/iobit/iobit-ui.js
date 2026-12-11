/* ==========================================================================
   IObit UI Kit — Reusable JavaScript Runtime (v1.0)
   Zero-dependency helper for Theme Switching, Modals, Dialogs, Dropdowns,
   Toasts, Clipboard Copy, and JSON Token Export/Import.
   ========================================================================== */

(function (global) {
  "use strict";

  const STORAGE_THEME_KEY = "iobit_ui_kit_theme";
  const STORAGE_ACCENT_KEY = "iobit_ui_kit_accent";

  const activeTimers = new Set();
  let toastStackEl = null;

  function safeStorageGet(key, fallback) {
    try {
      const val = global.localStorage.getItem(key);
      return val !== null ? val : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function safeStorageSet(key, val) {
    try {
      if (val === null || val === undefined) {
        global.localStorage.removeItem(key);
      } else {
        global.localStorage.setItem(key, String(val));
      }
    } catch (_) {
      // Fallback safely when running in restricted storage environments
    }
  }

  function registerTimer(id, isInterval) {
    const entry = { id, isInterval: Boolean(isInterval) };
    activeTimers.add(entry);
    return entry;
  }

  function clearTimer(entry) {
    if (!entry) return;
    if (entry.isInterval) {
      global.clearInterval(entry.id);
    } else {
      global.clearTimeout(entry.id);
    }
    activeTimers.delete(entry);
  }

  function clearAllTimers() {
    activeTimers.forEach((entry) => {
      if (entry.isInterval) {
        global.clearInterval(entry.id);
      } else {
        global.clearTimeout(entry.id);
      }
    });
    activeTimers.clear();
  }

  /* ---------- Theme Management ---------- */
  function getTheme() {
    const attr = document.documentElement.getAttribute("data-theme");
    return attr === "white" ? "white" : "classic";
  }

  function setTheme(themeName) {
    const valid = themeName === "white" ? "white" : "classic";
    document.documentElement.setAttribute("data-theme", valid);
    safeStorageSet(STORAGE_THEME_KEY, valid);
    document.dispatchEvent(new CustomEvent("iobit:themechange", { detail: { theme: valid } }));
    return valid;
  }

  function toggleTheme() {
    return setTheme(getTheme() === "classic" ? "white" : "classic");
  }

  function applyCustomAccent(hex) {
    if (!/^#[0-9A-Fa-f]{6}$/.test(hex)) return false;
    const root = document.documentElement.style;
    root.setProperty("--io-brand-primary", hex);
    root.setProperty("--io-btn-emphasize-normal", hex);
    root.setProperty("--io-btn-emphasize-hover", hex);
    root.setProperty("--io-link-green", hex);
    root.setProperty("--io-link-green-hover", hex);
    safeStorageSet(STORAGE_ACCENT_KEY, hex);
    document.dispatchEvent(new CustomEvent("iobit:accentchange", { detail: { accent: hex } }));
    return true;
  }

  function resetCustomAccent() {
    const root = document.documentElement.style;
    [
      "--io-brand-primary",
      "--io-btn-emphasize-normal",
      "--io-btn-emphasize-hover",
      "--io-link-green",
      "--io-link-green-hover",
    ].forEach((prop) => root.removeProperty(prop));
    safeStorageSet(STORAGE_ACCENT_KEY, null);
    document.dispatchEvent(new CustomEvent("iobit:accentchange", { detail: { accent: null } }));
  }

  function initTheme() {
    const saved = safeStorageGet(STORAGE_THEME_KEY, "classic");
    setTheme(saved);
    const savedAccent = safeStorageGet(STORAGE_ACCENT_KEY, "");
    if (savedAccent) {
      applyCustomAccent(savedAccent);
    }
  }

  /* ---------- Toast Notifications ---------- */
  function ensureToastStack() {
    if (toastStackEl && document.body.contains(toastStackEl)) {
      return toastStackEl;
    }
    toastStackEl = document.createElement("div");
    toastStackEl.className = "io-toast-stack";
    toastStackEl.setAttribute("aria-live", "polite");
    document.body.appendChild(toastStackEl);
    return toastStackEl;
  }

  function toast(message, options) {
    const opts = options || {};
    const type = opts.type || "success";
    const duration = typeof opts.duration === "number" ? opts.duration : 2800;

    const stack = ensureToastStack();
    const el = document.createElement("div");
    el.className = "io-toast" + (type === "warning" ? " is-warning" : type === "danger" ? " is-danger" : "");
    el.innerHTML = `<span class="io-toast-dot"></span><span></span>`;
    el.lastElementChild.textContent = message;
    stack.appendChild(el);

    const timer = registerTimer(
      global.setTimeout(() => {
        el.style.opacity = "0";
        el.style.transform = "translateY(6px)";
        el.style.transition = "opacity 160ms ease, transform 160ms ease";
        const removeTimer = registerTimer(
          global.setTimeout(() => {
            el.remove();
            clearTimer(removeTimer);
          }, 170),
          false
        );
        clearTimer(timer);
      }, duration),
      false
    );
  }

  /* ---------- Clipboard Helper (safe for file://) ---------- */
  async function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) {
      // Fallback below
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch (_) {
      return false;
    }
  }

  /* ---------- Modals & Confirm Dialog ---------- */
  function openModal(modalId) {
    const el = document.getElementById(modalId);
    if (!el) return;
    el.classList.add("is-open");
    el.setAttribute("aria-hidden", "false");
  }

  function closeModal(modalId) {
    const el = document.getElementById(modalId);
    if (!el) return;
    el.classList.remove("is-open");
    el.setAttribute("aria-hidden", "true");
  }

  function closeAllModals() {
    document.querySelectorAll(".io-modal-backdrop.is-open").forEach((m) => {
      m.classList.remove("is-open");
      m.setAttribute("aria-hidden", "true");
    });
  }

  function confirmDialog(options) {
    const opts = options || {};
    return new Promise((resolve) => {
      const backdrop = document.getElementById("io-confirm-backdrop");
      if (!backdrop) {
        resolve(false);
        return;
      }
      const titleEl = backdrop.querySelector("[data-dialog-title]");
      const msgEl = backdrop.querySelector("[data-dialog-msg]");
      const subEl = backdrop.querySelector("[data-dialog-sub]");
      const okBtn = backdrop.querySelector("[data-dialog-ok]");
      const cancelBtn = backdrop.querySelector("[data-dialog-cancel]");
      const closeBtn = backdrop.querySelector("[data-dialog-close]");

      if (titleEl) titleEl.textContent = opts.title || "Xác nhận thao tác";
      if (msgEl) msgEl.textContent = opts.message || "Bạn có chắc chắn muốn tiếp tục?";
      if (subEl) subEl.textContent = opts.subtext || "";
      if (okBtn) {
        okBtn.textContent = opts.confirmText || "Đồng ý";
        okBtn.className = "io-btn io-btn-md " + (opts.variant === "warning" ? "io-btn-warning" : "io-btn-primary");
      }
      if (cancelBtn) cancelBtn.textContent = opts.cancelText || "Hủy bỏ";

      function finish(result) {
        backdrop.classList.remove("is-open");
        backdrop.setAttribute("aria-hidden", "true");
        okBtn.removeEventListener("click", onOk);
        cancelBtn.removeEventListener("click", onCancel);
        closeBtn.removeEventListener("click", onCancel);
        backdrop.removeEventListener("click", onBackdrop);
        resolve(result);
      }

      function onOk() { finish(true); }
      function onCancel() { finish(false); }
      function onBackdrop(e) { if (e.target === backdrop) finish(false); }

      okBtn.addEventListener("click", onOk);
      cancelBtn.addEventListener("click", onCancel);
      closeBtn.addEventListener("click", onCancel);
      backdrop.addEventListener("click", onBackdrop);

      backdrop.classList.add("is-open");
      backdrop.setAttribute("aria-hidden", "false");
    });
  }

  /* ---------- Dropdowns & Global Escape ---------- */
  function closeAllDropdowns(exceptEl) {
    document.querySelectorAll(".io-dropdown.is-open").forEach((dd) => {
      if (dd !== exceptEl) dd.classList.remove("is-open");
    });
    const ctx = document.getElementById("io-context-menu");
    if (ctx) ctx.classList.remove("is-open");
  }

  function bindGlobalEvents() {
    document.addEventListener("click", (e) => {
      const trigger = e.target.closest("[data-dropdown-toggle]");
      if (trigger) {
        const dd = trigger.closest(".io-dropdown");
        const wasOpen = dd.classList.contains("is-open");
        closeAllDropdowns(dd);
        dd.classList.toggle("is-open", !wasOpen);
        return;
      }

      if (!e.target.closest(".io-dropdown") && !e.target.closest("#io-context-menu")) {
        closeAllDropdowns(null);
      }

      const closeTarget = e.target.closest("[data-modal-close]");
      if (closeTarget) {
        const modal = closeTarget.closest(".io-modal-backdrop");
        if (modal) {
          modal.classList.remove("is-open");
          modal.setAttribute("aria-hidden", "true");
        }
      }

      if (e.target.classList.contains("io-modal-backdrop") && e.target.id !== "io-confirm-backdrop") {
        e.target.classList.remove("is-open");
        e.target.setAttribute("aria-hidden", "true");
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeAllDropdowns(null);
        document.querySelectorAll(".io-modal-backdrop.is-open").forEach((m) => {
          if (m.id !== "io-confirm-backdrop") {
            m.classList.remove("is-open");
            m.setAttribute("aria-hidden", "true");
          }
        });
      }
    });

    global.addEventListener("beforeunload", clearAllTimers);
  }

  /* ---------- Export / Import Current CSS Tokens JSON ---------- */
  function exportCurrentTokens() {
    const computed = global.getComputedStyle(document.documentElement);
    const keys = [
      "--io-surface-dark",
      "--io-surface-default",
      "--io-surface-light-a",
      "--io-surface-light-b",
      "--io-brand-primary",
      "--io-brand-dark",
      "--io-text-white",
      "--io-text-light",
      "--io-text-primary",
      "--io-warning",
      "--io-danger",
      "--io-blue",
      "--io-item-selected",
      "--io-item-hover",
      "--io-line",
      "--io-btn-emphasize-normal",
      "--io-btn-emphasize-hover",
      "--io-btn-ordinary-normal",
      "--io-btn-warning-normal",
    ];
    const tokens = {};
    keys.forEach((k) => {
      tokens[k] = computed.getPropertyValue(k).trim();
    });
    return {
      kit: "IObit UI Kit",
      version: "1.0.0",
      theme: getTheme(),
      exportedAt: new Date().toISOString(),
      tokens,
    };
  }

  function importTokensConfig(jsonString) {
    try {
      const parsed = JSON.parse(jsonString);
      if (!parsed || typeof parsed !== "object" || !parsed.tokens) {
        throw new Error("Cấu trúc JSON không hợp lệ (thiếu trường tokens).");
      }
      if (parsed.theme === "classic" || parsed.theme === "white") {
        setTheme(parsed.theme);
      }
      const root = document.documentElement.style;
      let count = 0;
      Object.entries(parsed.tokens).forEach(([k, v]) => {
        if (k.startsWith("--io-") && typeof v === "string" && v.length <= 40) {
          root.setProperty(k, v);
          count++;
        }
      });
      return { ok: true, count };
    } catch (err) {
      return { ok: false, error: err.message || "Không thể đọc JSON." };
    }
  }

  global.IObitUI = {
    init() {
      initTheme();
      bindGlobalEvents();
    },
    getTheme,
    setTheme,
    toggleTheme,
    applyCustomAccent,
    resetCustomAccent,
    toast,
    copyText,
    openModal,
    closeModal,
    closeAllModals,
    confirmDialog,
    closeAllDropdowns,
    registerTimer,
    clearTimer,
    clearAllTimers,
    exportCurrentTokens,
    importTokensConfig,
  };
})(window);
