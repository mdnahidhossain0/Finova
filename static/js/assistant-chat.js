(() => {
    "use strict";

    // ------------------------------------------------------------------
    // Chat management (star / rename / delete menus) and voice input for
    // the assistant pages. Everything here is an enhancement: without JS,
    // star is a plain form and rename/delete open their own pages.
    // ------------------------------------------------------------------

    function csrfToken() {
        const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return input ? input.value : "";
    }

    function hidden(name, value) {
        const input = document.createElement("input");
        input.type = "hidden";
        input.name = name;
        input.value = value;
        return input;
    }

    function postForm(action, fields) {
        const form = document.createElement("form");
        form.method = "post";
        form.action = action;
        form.hidden = true;
        form.appendChild(hidden("csrfmiddlewaretoken", csrfToken()));
        Object.entries(fields).forEach(([name, value]) => form.appendChild(hidden(name, value)));
        document.body.appendChild(form);
        form.submit();
    }

    // -----------------------------------------------------------------
    // "More" menus: one open at a time, close on outside click / Escape
    // -----------------------------------------------------------------

    const menus = () => document.querySelectorAll(".chat-menu");

    document.addEventListener("toggle", (event) => {
        const menu = event.target;
        if (!(menu instanceof HTMLDetailsElement) || !menu.classList.contains("chat-menu") || !menu.open) return;
        menus().forEach((other) => { if (other !== menu) other.open = false; });
        menu.querySelector(".chat-menu-item")?.focus();
    }, true);

    document.addEventListener("click", (event) => {
        menus().forEach((menu) => {
            if (menu.open && !menu.contains(event.target)) menu.open = false;
        });
    });

    document.addEventListener("keydown", (event) => {
        if (event.key !== "Escape") return;
        menus().forEach((menu) => {
            if (!menu.open) return;
            menu.open = false;
            menu.querySelector("summary")?.focus();
        });
    });

    // -----------------------------------------------------------------
    // Inline rename
    // -----------------------------------------------------------------

    function titleElementFor(actions) {
        const row = actions.closest(".conversation-item-row");
        if (row) return { host: row, title: row.querySelector("[data-chat-title-text]") };
        const header = actions.closest(".chat-header");
        if (header) return { host: header, title: header.querySelector("h1[data-chat-title-text]") };
        return null;
    }

    function startRename(actions) {
        const target = titleElementFor(actions);
        if (!target || !target.title) return false;
        if (target.host.querySelector(".chat-rename-form")) return true;

        const current = actions.dataset.chatTitle || target.title.textContent.trim();

        const form = document.createElement("form");
        form.method = "post";
        form.action = actions.dataset.renameUrl;
        form.className = "chat-rename-form";
        form.noValidate = true;
        form.appendChild(hidden("csrfmiddlewaretoken", csrfToken()));
        form.appendChild(hidden("next", actions.dataset.next || ""));

        const input = document.createElement("input");
        input.type = "text";
        input.name = "title";
        input.maxLength = 160;
        input.required = true;
        input.autocomplete = "off";
        input.value = current;
        input.setAttribute("aria-label", "Chat name");

        const save = document.createElement("button");
        save.type = "submit";
        save.textContent = "Save";

        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.className = "button-secondary";
        cancel.textContent = "Cancel";

        const error = document.createElement("p");
        error.className = "chat-rename-error";
        error.setAttribute("role", "alert");
        error.hidden = true;

        form.append(input, save, cancel, error);

        const isRow = target.host.classList.contains("conversation-item-row");
        if (isRow) {
            target.host.classList.add("is-renaming");
            target.host.appendChild(form);
        } else {
            target.title.classList.add("is-renaming");
            target.title.after(form);
        }

        function close() {
            form.remove();
            target.host.classList.remove("is-renaming");
            target.title.classList.remove("is-renaming");
            const trigger = actions.querySelector("summary") || actions.querySelector("button");
            trigger?.focus();
        }

        cancel.addEventListener("click", close);
        form.addEventListener("keydown", (event) => {
            if (event.key === "Escape") { event.stopPropagation(); close(); }
        });
        form.addEventListener("submit", (event) => {
            const value = input.value.replace(/\s+/g, " ").trim();
            if (!value) {
                event.preventDefault();
                error.textContent = "Enter a name for this chat.";
                error.hidden = false;
                input.setAttribute("aria-invalid", "true");
                input.focus();
                return;
            }
            if (value === current) {
                event.preventDefault();
                close();
                return;
            }
            input.value = value;
            save.disabled = true;
        });

        input.focus();
        input.select();
        return true;
    }

    document.addEventListener("click", (event) => {
        const trigger = event.target.closest("[data-rename-trigger]");
        if (!trigger) return;
        const actions = trigger.closest("[data-chat-actions]");
        if (!actions) return;
        if (startRename(actions)) {
            event.preventDefault();
            trigger.closest(".chat-menu")?.removeAttribute("open");
        }
    });

    // -----------------------------------------------------------------
    // Voice input
    // -----------------------------------------------------------------

    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const scope = document.querySelector("[data-voice-scope]");
    if (!Recognition || !scope) return;

    const form = scope.querySelector("form.chat-input-bar");
    const textarea = form?.querySelector("textarea");
    const button = scope.querySelector("[data-voice-button]");
    const panel = document.querySelector("[data-voice-panel]");
    const status = panel?.querySelector("[data-voice-status]");

    if (!form || !textarea || !button || !panel || !status) return;

    button.hidden = false;
    panel.hidden = false;
    setStatus("Tap the microphone to speak your message.");

    const headerActions = document.querySelector(".chat-header [data-chat-actions]");

    let recognition = null;
    let listening = false;
    let baseText = "";
    let committed = "";

    function setStatus(text, kind) {
        status.textContent = text;
        status.classList.toggle("is-error", kind === "error");
        status.classList.toggle("is-live", kind === "live");
    }

    function setListening(on) {
        listening = on;
        button.setAttribute("aria-pressed", on ? "true" : "false");
        button.setAttribute("aria-label", on ? "Stop voice input" : "Start voice input");
        button.title = on ? "Stop voice input" : "Voice input";
    }

    function joined(...parts) {
        return parts.map((part) => part.trim()).filter(Boolean).join(" ");
    }

    function showText(interim) {
        textarea.value = joined(baseText, committed, interim).slice(0, textarea.maxLength > 0 ? textarea.maxLength : 4000);
        textarea.dispatchEvent(new Event("input", { bubbles: true }));
    }

    function normalise(text) {
        return text.toLowerCase().replace(/[.,!?;:"“”]/g, "").replace(/\s+/g, " ").trim();
    }

    function stop() {
        if (recognition && listening) recognition.stop();
    }

    // Returns true when the phrase was a command (so it is not typed).
    function runCommand(raw) {
        const phrase = normalise(raw);

        if (/^(send|send it|send message|send the message)$/.test(phrase)) {
            stop();
            if (!textarea.value.trim()) {
                setStatus("There's nothing to send yet. Say your message first.", "error");
                return true;
            }
            setStatus("Sending…", "live");
            if (form.requestSubmit) form.requestSubmit(); else form.submit();
            return true;
        }

        if (/^(clear|clear message|clear the message|clear text)$/.test(phrase)) {
            baseText = "";
            committed = "";
            showText("");
            setStatus("Message cleared.", "live");
            return true;
        }

        if (/^(stop|stop listening|cancel)$/.test(phrase)) {
            stop();
            setStatus("Stopped listening.");
            return true;
        }

        if (/^(new chat|new conversation|start a new chat|start a new conversation)$/.test(phrase)) {
            stop();
            window.location.href = scope.dataset.newUrl;
            return true;
        }

        if (scope.dataset.deleteUrl && /^delete( this)?( chat| conversation)?$/.test(phrase)) {
            stop();
            setStatus("Opening delete confirmation…", "live");
            // Never deletes directly: the confirmation page still needs a click.
            window.location.href = scope.dataset.deleteUrl;
            return true;
        }

        const starForm = headerActions?.querySelector("[data-star-form]");
        if (starForm) {
            const starred = starForm.querySelector('input[name="starred"]').value === "0";
            if (/^(star|star( this)? (chat|conversation))$/.test(phrase)) {
                stop();
                if (starred) setStatus("This chat is already starred.", "live");
                else starForm.submit();
                return true;
            }
            if (/^(unstar|remove star|unstar( this)? (chat|conversation)|remove( the)? star from( this)? (chat|conversation))$/.test(phrase)) {
                stop();
                if (!starred) setStatus("This chat isn't starred.", "live");
                else {
                    starForm.querySelector('input[name="starred"]').value = "0";
                    starForm.submit();
                }
                return true;
            }
        }

        if (headerActions) {
            const rename = raw.trim().match(/^rename(?: this)? (?:chat|conversation) (?:to|as) (.+)$/i);
            if (rename) {
                stop();
                const title = rename[1].replace(/[.!?]+$/, "").trim();
                if (!title) {
                    setStatus("Say the new name after “rename chat to”.", "error");
                    return true;
                }
                setStatus(`Renaming chat to “${title}”…`, "live");
                postForm(headerActions.dataset.renameUrl, { title, next: headerActions.dataset.next || "" });
                return true;
            }
        }

        return false;
    }

    function start() {
        recognition = new Recognition();
        recognition.lang = navigator.language || "en-US";
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;

        baseText = textarea.value;
        committed = "";

        recognition.onstart = () => {
            setListening(true);
            setStatus("Listening… speak now. Say “send” when you're done.", "live");
        };

        recognition.onresult = (event) => {
            let interim = "";
            for (let i = event.resultIndex; i < event.results.length; i += 1) {
                const result = event.results[i];
                const text = result[0].transcript;
                if (result.isFinal) {
                    if (!runCommand(text)) {
                        committed = joined(committed, text);
                        setStatus(`Heard: “${text.trim()}”`, "live");
                    }
                } else {
                    interim += text;
                }
            }
            showText(interim);
        };

        recognition.onerror = (event) => {
            const messages = {
                "not-allowed": "Microphone access is blocked. Allow it in your browser's site settings, then try again.",
                "service-not-allowed": "Voice input isn't allowed in this browser.",
                "audio-capture": "No microphone was found.",
                "network": "Voice input needs an internet connection.",
                "no-speech": "Didn't catch that. Tap the microphone and try again.",
                "language-not-supported": "Voice input doesn't support your browser's language.",
            };
            if (event.error === "aborted") return;
            setStatus(messages[event.error] || "Voice input stopped unexpectedly. Try again.", "error");
        };

        recognition.onend = () => {
            setListening(false);
            showText("");
            if (!status.classList.contains("is-error") && status.textContent.startsWith("Listening")) {
                setStatus("Stopped listening. Review your message, then send it.");
            }
            textarea.focus();
        };

        try {
            recognition.start();
        } catch (error) {
            setStatus("Voice input couldn't start. Try again.", "error");
        }
    }

    button.addEventListener("click", () => {
        if (listening) {
            stop();
            setStatus("Stopped listening. Review your message, then send it.");
        } else {
            start();
        }
    });

    window.addEventListener("pagehide", () => {
        if (recognition && listening) recognition.abort();
    });
})();
