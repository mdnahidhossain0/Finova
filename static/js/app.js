/**
 * Finova - Production UI scripts
 *
 * Provides: toast notifications, mobile menu, active nav highlighting, chat auto-scroll.
 * No external dependencies.
 */

(function () {
  "use strict";

  /* -----------------------------------------------------------------
   * Toast notification system
   * Usage: showToast("Transfer posted.", "success")
   *        showToast("Password is incorrect.", "error")
   * ----------------------------------------------------------------- */

  var TOAST_DURATION_MS = 4000;

  function ensureContainer() {
    var el = document.getElementById("toast-container");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast-container";
      el.className = "toast-container";
      el.setAttribute("aria-live", "polite");
      el.setAttribute("aria-atomic", "true");
      document.body.appendChild(el);
    }
    return el;
  }

  function showToast(message, type) {
    var container = ensureContainer();
    var toast = document.createElement("div");
    toast.className = "toast" + (type ? " toast-" + type : "");
    toast.setAttribute("role", "status");
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(function () {
      toast.classList.add("toast-exit");
      toast.addEventListener("animationend", function () {
        toast.remove();
      });
    }, TOAST_DURATION_MS);
  }

  // Expose globally so Django templates can call it
  window.showToast = showToast;

  /* -----------------------------------------------------------------
   * Mobile workspace menu
   * The toggle is a link to #sidebar-panel, so it still works without JS.
   * ----------------------------------------------------------------- */

  function setupNavToggle() {
    var sidebar = document.querySelector(".sidebar");
    var toggle = sidebar && sidebar.querySelector(".nav-toggle");
    if (!toggle) return;

    var tabMenu = document.querySelector(".app-tabbar-menu");

    function setOpen(open) {
      sidebar.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", open ? "Close menu" : "Menu");
      if (tabMenu) tabMenu.setAttribute("aria-expanded", open ? "true" : "false");
    }

    if (tabMenu) {
      tabMenu.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        setOpen(!sidebar.classList.contains("is-open"));
      });
      tabMenu.addEventListener("keydown", function (e) {
        if (e.key === " ") {
          e.preventDefault();
          tabMenu.click();
        }
      });
    }

    toggle.addEventListener("click", function (e) {
      e.preventDefault();
      setOpen(!sidebar.classList.contains("is-open"));
    });
    toggle.addEventListener("keydown", function (e) {
      if (e.key === " ") {
        e.preventDefault();
        toggle.click();
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && sidebar.classList.contains("is-open")) {
        setOpen(false);
        toggle.focus();
      }
    });
    document.addEventListener("click", function (e) {
      if (!sidebar.contains(e.target)) setOpen(false);
    });
  }

  /* -----------------------------------------------------------------
   * Active sidebar navigation highlight
   * ----------------------------------------------------------------- */

  function highlightActiveNav() {
    var sidebar = document.querySelector(".sidebar");
    if (!sidebar) return;

    var links = document.querySelectorAll(".sidebar nav a, .app-tabbar a:not(.app-tabbar-menu)");
    var path = window.location.pathname;

    links.forEach(function (link) {
      link.classList.remove("active");
      var href = link.getAttribute("href");
      if (!href) return;

      // Exact match for dashboard root, prefix match for others
      var also = (link.dataset.navAlso || "").split(" ").filter(Boolean);
      var inSection = also.some(function (prefix) { return path.startsWith(prefix); });
      var matchesHref = href === "/dashboard/" ? path === href : href !== "/" && path.startsWith(href);
      if (matchesHref || inSection) {
        link.classList.add("active");
        link.setAttribute("aria-current", "page");
      }
    });
  }

  /* -----------------------------------------------------------------
   * Chat auto-scroll
   * ----------------------------------------------------------------- */

  function chatAutoScroll() {
    var messagesContainer = document.querySelector(".chat-messages");
    if (!messagesContainer) return;
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
    // On phones the page scrolls instead of the message list.
    var last = messagesContainer.lastElementChild;
    if (last && messagesContainer.scrollHeight <= messagesContainer.clientHeight + 1) {
      last.scrollIntoView({ block: "nearest" });
    }
  }

  /* -----------------------------------------------------------------
   * Chat textarea auto-resize
   * ----------------------------------------------------------------- */

  function setupChatInput() {
    var textarea = document.querySelector(".chat-input-bar textarea");
    if (!textarea) return;

    textarea.addEventListener("input", function () {
      this.style.height = "auto";
      this.style.height = Math.min(this.scrollHeight, 128) + "px";
    });

    // Submit on Enter (Shift+Enter for newline)
    textarea.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        var form = this.closest("form");
        if (form && this.value.trim()) {
          form.requestSubmit();
        }
      }
    });
  }

  function setupPromptChips() {
    var input = document.getElementById("id_content");
    if (!input) return;
    document.querySelectorAll(".prompt-chip[data-prompt]").forEach(function (chip) {
      chip.addEventListener("click", function () {
        input.value = chip.dataset.prompt || "";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.focus();
      });
    });
  }

  function setupCopyButtons() {
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      var original = button.textContent;
      function copyFailed() {
        showToast("Could not copy. Select the text and copy it manually.", "error");
      }
      button.addEventListener("click", function () {
        if (!navigator.clipboard) {
          copyFailed();
          return;
        }
        navigator.clipboard.writeText(button.dataset.copy || "").then(function () {
          button.textContent = "Copied";
          showToast("Copied to clipboard.", "success");
          setTimeout(function () { button.textContent = original; }, 1600);
        }, copyFailed);
      });
    });
  }

  /* -----------------------------------------------------------------
   * Custom Select / Combobox progressive enhancement
   * Conforms to UI_GUIDELINES.md and custom-ui.md
   * ----------------------------------------------------------------- */

  function enhanceSelects() {
    var selects = document.querySelectorAll("select:not([data-native])");
    selects.forEach(function (select) {
      if (select.dataset.customized) return;
      select.dataset.customized = "true";

      var container = document.createElement("div");
      container.className = "custom-select-container";

      select.style.position = "absolute";
      select.style.opacity = "0";
      select.style.pointerEvents = "none";
      select.style.width = "0";
      select.style.height = "0";
      select.setAttribute("tabindex", "-1");

      var trigger = document.createElement("button");
      trigger.type = "button";
      trigger.className = "custom-select-trigger";
      trigger.setAttribute("role", "combobox");
      trigger.setAttribute("aria-expanded", "false");
      trigger.setAttribute("aria-haspopup", "listbox");
      if (select.id) {
        trigger.id = select.id + "-trigger";
        var label = document.querySelector('label[for="' + select.id + '"]');
        if (label) {
          if (!label.id) label.id = select.id + "-label";
          trigger.setAttribute("aria-labelledby", label.id);
        }
      }

      var labelSpan = document.createElement("span");
      labelSpan.className = "custom-select-label";
      var selectedOpt = select.options[select.selectedIndex];
      labelSpan.textContent = selectedOpt ? selectedOpt.text : "Select...";

      var chevron = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      chevron.setAttribute("class", "custom-select-chevron");
      chevron.setAttribute("viewBox", "0 0 24 24");
      chevron.setAttribute("fill", "none");
      chevron.setAttribute("stroke", "currentColor");
      chevron.setAttribute("stroke-width", "2");
      chevron.setAttribute("stroke-linecap", "round");
      chevron.setAttribute("stroke-linejoin", "round");
      chevron.setAttribute("aria-hidden", "true");
      var polyline = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
      polyline.setAttribute("points", "6 9 12 15 18 9");
      chevron.appendChild(polyline);

      trigger.appendChild(labelSpan);
      trigger.appendChild(chevron);
      trigger.disabled = select.disabled;

      var dropdown = document.createElement("div");
      dropdown.className = "custom-select-dropdown";
      dropdown.setAttribute("role", "listbox");
      dropdown.style.display = "none";

      var optionElements = [];
      Array.from(select.options).forEach(function (opt, idx) {
        var optDiv = document.createElement("div");
        optDiv.className = "custom-select-option" + (idx === select.selectedIndex ? " is-selected" : "");
        optDiv.setAttribute("role", "option");
        optDiv.setAttribute("aria-selected", idx === select.selectedIndex ? "true" : "false");
        optDiv.setAttribute("tabindex", "-1");
        if (opt.disabled) {
          optDiv.classList.add("is-disabled");
          optDiv.setAttribute("aria-disabled", "true");
        }
        optDiv.textContent = opt.text;

        optDiv.addEventListener("click", function (e) {
          e.stopPropagation();
          if (opt.disabled) return;
          select.selectedIndex = idx;
          select.dispatchEvent(new Event("change", { bubbles: true }));
          labelSpan.textContent = opt.text;
          optionElements.forEach(function (el, i) {
            el.classList.toggle("is-selected", i === idx);
            el.setAttribute("aria-selected", i === idx ? "true" : "false");
          });
          closeDropdown();
          trigger.focus();
        });

        dropdown.appendChild(optDiv);
        optionElements.push(optDiv);
      });

      function openDropdown() {
        dropdown.style.display = "block";
        trigger.setAttribute("aria-expanded", "true");
        chevron.classList.add("is-open");
      }

      function closeDropdown() {
        dropdown.style.display = "none";
        trigger.setAttribute("aria-expanded", "false");
        chevron.classList.remove("is-open");
      }

      trigger.addEventListener("click", function (e) {
        e.stopPropagation();
        var isOpen = dropdown.style.display === "block";
        if (isOpen) {
          closeDropdown();
        } else {
          openDropdown();
        }
      });

      trigger.addEventListener("keydown", function (e) {
        var isOpen = dropdown.style.display === "block";
        if (e.key === "ArrowDown") {
          e.preventDefault();
          if (!isOpen) {
            openDropdown();
          } else if (select.selectedIndex < select.options.length - 1) {
            select.selectedIndex++;
            select.dispatchEvent(new Event("change", { bubbles: true }));
            labelSpan.textContent = select.options[select.selectedIndex].text;
            optionElements.forEach(function (el, i) {
              el.classList.toggle("is-selected", i === select.selectedIndex);
              el.setAttribute("aria-selected", i === select.selectedIndex ? "true" : "false");
            });
          }
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (!isOpen) {
            openDropdown();
          } else if (select.selectedIndex > 0) {
            select.selectedIndex--;
            select.dispatchEvent(new Event("change", { bubbles: true }));
            labelSpan.textContent = select.options[select.selectedIndex].text;
            optionElements.forEach(function (el, i) {
              el.classList.toggle("is-selected", i === select.selectedIndex);
              el.setAttribute("aria-selected", i === select.selectedIndex ? "true" : "false");
            });
          }
        } else if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          if (isOpen) {
            closeDropdown();
          } else {
            openDropdown();
          }
        } else if (e.key === "Escape" || e.key === "Tab") {
          closeDropdown();
        }
      });

      document.addEventListener("click", function (e) {
        if (!container.contains(e.target)) {
          closeDropdown();
        }
      });

      // The native select is hidden, so its label must focus the new control.
      if (select.labels) {
        Array.from(select.labels).forEach(function (selectLabel) {
          selectLabel.addEventListener("click", function (e) {
            e.preventDefault();
            trigger.focus();
          });
        });
      }

      select.parentNode.insertBefore(container, select);
      container.appendChild(select);
      container.appendChild(trigger);
      container.appendChild(dropdown);
    });
  }

  /* -----------------------------------------------------------------
   * Double submission prevention
   * ----------------------------------------------------------------- */

  function preventDoubleSubmission() {
    document.addEventListener("submit", function (e) {
      var form = e.target;
      if (form.dataset.activityLocked === "true") {
        e.preventDefault();
        showToast("Complete KYC to unlock this action.", "error");
        return;
      }
      if (e.defaultPrevented || form.method.toLowerCase() === "get") return;
      if (form.dataset.submitting === "true") {
        e.preventDefault();
        return;
      }
      form.dataset.submitting = "true";
      var btn = form.querySelector("button[type='submit'], button:not([type])");
      if (btn) {
        btn.disabled = true;
        btn.classList.add("is-submitting");
        btn.setAttribute("aria-busy", "true");
      }
    });
  }

  function setupActivityAccess() {
    if (document.body.dataset.activityAccess !== "read-only") return;
    document.querySelectorAll("form").forEach(function (form) {
      if (form.method.toLowerCase() === "get") return;
      var path = new URL(form.action || location.href, location.origin).pathname;
      if (path.startsWith("/accounts/")) return;
      form.dataset.activityLocked = "true";
      form.setAttribute("aria-describedby", "kyc-access-notice");
      form.querySelectorAll("input:not([type='hidden']), textarea, select, button").forEach(function (control) {
        control.disabled = true;
        control.title = "Complete KYC to unlock this action";
      });
    });
  }

  function setupFormFeedback() {
    var firstError = document.querySelector("[aria-invalid='true']");
    if (firstError) firstError.focus();
    // Bring a result that renders below the form into view after submitting.
    var result = document.querySelector(".affordability-result");
    if (result && !firstError) result.scrollIntoView({ block: "center" });
    window.addEventListener("pageshow", function (event) {
      if (!event.persisted) return;
      document.querySelectorAll("form[data-submitting='true']").forEach(function (form) {
        delete form.dataset.submitting;
        form.querySelectorAll("button[type='submit']").forEach(function (button) {
          button.disabled = form.dataset.activityLocked === "true";
          button.classList.remove("is-submitting");
          button.removeAttribute("aria-busy");
        });
      });
    });
  }

  /* -----------------------------------------------------------------
   * Phone tables are restyled as stacked rows. CSS display changes can
   * drop table semantics, so state them explicitly.
   * ----------------------------------------------------------------- */

  function setupStackedTables() {
    document.querySelectorAll("table.table-stack").forEach(function (table) {
      table.setAttribute("role", "table");
      table.querySelectorAll("thead, tbody").forEach(function (group) { group.setAttribute("role", "rowgroup"); });
      table.querySelectorAll("tr").forEach(function (row) { row.setAttribute("role", "row"); });
      table.querySelectorAll("th").forEach(function (cell) { cell.setAttribute("role", "columnheader"); });
      table.querySelectorAll("td").forEach(function (cell) { cell.setAttribute("role", "cell"); });
    });
  }

  /* -----------------------------------------------------------------
   * Installed app (PWA)
   * The worker (/sw.js) caches only versioned static files and the
   * offline page. A new deploy installs a waiting worker; the page offers
   * a reload, which activates it.
   * ----------------------------------------------------------------- */

  function isStandalone() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }

  function showUpdateToast(worker) {
    if (document.querySelector(".toast-update")) return;
    var container = ensureContainer();
    var toast = document.createElement("div");
    toast.className = "toast toast-success toast-update";
    toast.setAttribute("role", "status");
    var text = document.createElement("span");
    text.textContent = "A new version of Finova is ready.";
    var button = document.createElement("button");
    button.type = "button";
    button.className = "toast-action";
    button.textContent = "Reload";
    button.addEventListener("click", function () {
      button.disabled = true;
      worker.postMessage({ type: "SKIP_WAITING" });
    });
    toast.appendChild(text);
    toast.appendChild(button);
    container.appendChild(toast);
  }

  function registerServiceWorker() {
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    var hadController = Boolean(navigator.serviceWorker.controller);
    var reloading = false;
    navigator.serviceWorker.addEventListener("controllerchange", function () {
      // Only reload for an update the user accepted, not the first install.
      if (!hadController || reloading) return;
      reloading = true;
      window.location.reload();
    });
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).then(function (registration) {
        function watch(worker) {
          if (!worker) return;
          worker.addEventListener("statechange", function () {
            if (worker.state === "installed" && navigator.serviceWorker.controller) showUpdateToast(worker);
          });
        }
        if (registration.waiting && navigator.serviceWorker.controller) showUpdateToast(registration.waiting);
        watch(registration.installing);
        registration.addEventListener("updatefound", function () { watch(registration.installing); });
        document.addEventListener("visibilitychange", function () {
          if (document.visibilityState === "visible") registration.update().catch(function () {});
        });
      }).catch(function () {
        // The site works without the worker; there is nothing to tell the user.
      });
    });
  }

  // Captured at load: Chromium may fire this before DOMContentLoaded.
  var deferredInstall = null;
  var installButtons = [];

  function setInstallVisible(visible) {
    installButtons.forEach(function (button) { button.hidden = !visible; });
  }

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredInstall = e;
    setInstallVisible(true);
  });

  window.addEventListener("appinstalled", function () {
    deferredInstall = null;
    setInstallVisible(false);
    showToast("Finova was installed.", "success");
  });

  function setupInstallPrompt() {
    if (isStandalone()) return;
    installButtons = Array.prototype.slice.call(document.querySelectorAll("[data-install-app]"));
    setInstallVisible(Boolean(deferredInstall));
    installButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        if (!deferredInstall) return;
        var prompt = deferredInstall;
        // A prompt can be shown once; Chromium sends a new event if the user declines.
        deferredInstall = null;
        setInstallVisible(false);
        prompt.prompt();
      });
    });
    setupIosInstallHint();
  }

  var IOS_HINT_KEY = "finova-ios-install-hint-dismissed";

  function setupIosInstallHint() {
    var ua = window.navigator.userAgent;
    var isIos = /iPhone|iPad|iPod/.test(ua) || (window.navigator.platform === "MacIntel" && window.navigator.maxTouchPoints > 1);
    if (!isIos || isStandalone() || document.querySelector(".login-card")) return;
    try {
      if (window.localStorage.getItem(IOS_HINT_KEY)) return;
    } catch (err) {
      return;
    }
    var hint = document.createElement("aside");
    hint.className = "install-hint";
    hint.setAttribute("aria-label", "Install Finova");
    var icon = document.createElement("img");
    icon.src = (document.querySelector('link[rel="apple-touch-icon"]') || {}).href || "";
    icon.alt = "";
    var text = document.createElement("p");
    var title = document.createElement("strong");
    title.textContent = "Install Finova";
    text.appendChild(title);
    text.appendChild(document.createTextNode("Tap Share, then Add to Home Screen."));
    var close = document.createElement("button");
    close.type = "button";
    close.className = "button-secondary";
    close.textContent = "Close";
    close.setAttribute("aria-label", "Dismiss install tip");
    close.addEventListener("click", function () {
      hint.hidden = true;
      try { window.localStorage.setItem(IOS_HINT_KEY, "1"); } catch (err) { /* private mode */ }
    });
    hint.appendChild(icon);
    hint.appendChild(text);
    hint.appendChild(close);
    document.body.appendChild(hint);
  }

  registerServiceWorker();

  /* -----------------------------------------------------------------
   * Initialize on DOM ready
   * ----------------------------------------------------------------- */

  document.addEventListener("DOMContentLoaded", function () {
    setupNavToggle();
    highlightActiveNav();
    setupStackedTables();
    chatAutoScroll();
    setupChatInput();
    setupPromptChips();
    setupCopyButtons();
    setupActivityAccess();
    enhanceSelects();
    setupFormFeedback();
    preventDoubleSubmission();
    setupInstallPrompt();
  });

})();
