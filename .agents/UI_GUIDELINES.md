# Desktop UI Standards

These rules are intentionally generic and reusable across desktop-style applications that prioritize clarity, compact workflows, and dark-mode precision.

## Core principles

- Responsive
- Consistent
- Minimal
- Professional
- Inline feedback over blocking modals
- Keyboard-accessible controls
- Stable dark palette for work surfaces and forms

## Theme tokens

```css
:root {
  --surface-window: var(--app-surface-window, Canvas);
  --surface-panel: var(--app-surface-panel, Panel);
  --surface-input: var(--app-surface-input, Input);
  --surface-selected: var(--app-surface-selected, Highlight);
  --surface-muted: var(--app-surface-muted, Transparent);

  --border-subtle: var(--app-border-subtle, Border);
  --border-strong: var(--app-border-strong, ActiveBorder);
  --border-focus: var(--app-accent, AccentColor);

  --accent-primary: var(--app-accent, AccentColor);
  --accent-soft: var(--app-accent-soft, AccentColor);
  --accent-glow: var(--app-accent-glow, transparent);

  --text-primary: var(--app-text-primary, Foreground);
  --text-muted: var(--app-text-muted, GrayText);
  --text-inverse: var(--app-text-inverse, Window);

  --font-ui: var(--app-font-ui, system-ui, sans-serif);
  --font-mono: var(--app-font-mono, ui-monospace, monospace);
}
```

## Input and form control rules

Use dark surfaces and consistent focus treatment. Never allow browser-native white inputs or default black text in application UI.

```css
input:not([type="checkbox"]):not([type="radio"]):not([type="color"]):not([type="file"]),
textarea {
  background-color: var(--surface-input, inherit);
  border: 1px solid var(--border-subtle, currentColor);
  border-radius: 6px;
  color: var(--text-primary, inherit);
  font-family: var(--font-ui);
  font-size: 9pt;
  padding: 4px 8px;
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease;
}

input:not([type="checkbox"]):not([type="radio"]):not([type="color"]):not([type="file"]):hover:not(:disabled),
textarea:hover:not(:disabled) {
  border-color: var(--border-strong, currentColor);
}

input:not([type="checkbox"]):not([type="radio"]):not([type="color"]):not([type="file"]):focus-visible,
textarea:focus-visible {
  border-color: var(--border-focus, currentColor);
  box-shadow: 0 0 0 2px var(--accent-glow, transparent);
}
```

Compact inline controls should be intentionally narrow and readable:

```css
.page-jump {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.page-jump input[type="number"] {
  width: 48px;
  min-height: 28px;
  padding: 2px 6px;
  text-align: center;
  font-family: var(--font-mono, 'Consolas', monospace);
  font-size: 9pt;
  appearance: textfield;
  -moz-appearance: textfield;
}

.page-jump input[type="number"]::-webkit-outer-spin-button,
.page-jump input[type="number"]::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}
```

## Custom select pattern

Prefer custom select controls over native browser selects. Use accessible combobox semantics, keyboard navigation, and consistent dark surfaces.

```tsx
"use client";

import React, { useState, useRef, useEffect, useId } from "react";

export interface CustomSelectOption {
  value: string | number;
  label: string;
  disabled?: boolean;
}

export interface CustomSelectProps {
  value: string | number;
  onChange: (value: string) => void;
  options: CustomSelectOption[];
  disabled?: boolean;
  "aria-label"?: string;
  className?: string;
  style?: React.CSSProperties;
  id?: string;
}

export function CustomSelect({
  value,
  onChange,
  options,
  disabled = false,
  "aria-label": ariaLabel,
  className = "",
  style,
  id,
}: CustomSelectProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [focusedIndex, setFocusedIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const generatedId = useId();
  const selectId = id || generatedId;

  const selectedOption = options.find((opt) => String(opt.value) === String(value)) || options[0];

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }
    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isOpen]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (disabled) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setFocusedIndex(options.findIndex((opt) => String(opt.value) === String(value)));
      } else {
        setFocusedIndex((prev) => (prev < options.length - 1 ? prev + 1 : prev));
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setFocusedIndex(options.findIndex((opt) => String(opt.value) === String(value)));
      } else {
        setFocusedIndex((prev) => (prev > 0 ? prev - 1 : 0));
      }
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (isOpen && focusedIndex >= 0 && focusedIndex < options.length) {
        const targetOption = options[focusedIndex];
        if (!targetOption.disabled) {
          onChange(String(targetOption.value));
          setIsOpen(false);
        }
      } else {
        setIsOpen(!isOpen);
        setFocusedIndex(options.findIndex((opt) => String(opt.value) === String(value)));
      }
    } else if (e.key === "Escape" || e.key === "Tab") {
      setIsOpen(false);
    }
  };

  const handleSelect = (opt: CustomSelectOption) => {
    if (opt.disabled || disabled) return;
    onChange(String(opt.value));
    setIsOpen(false);
  };

  return (
    <div
      ref={containerRef}
      className={`custom-select-container ${className} ${disabled ? "is-disabled" : ""}`}
      style={{ position: "relative", display: "inline-block", ...style }}
    >
      <button
        type="button"
        id={selectId}
        role="combobox"
        aria-expanded={isOpen}
        aria-haspopup="listbox"
        aria-label={ariaLabel}
        disabled={disabled}
        onClick={() => !disabled && setIsOpen(!isOpen)}
        onKeyDown={handleKeyDown}
        className="custom-select-trigger"
      >
        <span className="custom-select-label">{selectedOption ? selectedOption.label : String(value)}</span>
        <svg
          className={`custom-select-chevron ${isOpen ? "is-open" : ""}`}
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>

      {isOpen && (
        <div role="listbox" aria-label={ariaLabel} className="custom-select-dropdown">
          {options.map((opt, idx) => {
            const isSelected = String(opt.value) === String(value);
            const isFocused = idx === focusedIndex;
            return (
              <div
                key={`${opt.value}-${idx}`}
                role="option"
                aria-selected={isSelected}
                tabIndex={-1}
                className={`custom-select-option ${isSelected ? "is-selected" : ""} ${
                  isFocused ? "is-focused" : ""
                } ${opt.disabled ? "is-disabled" : ""}`}
                onClick={() => handleSelect(opt)}
                onMouseEnter={() => setFocusedIndex(idx)}
              >
                {opt.label}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
```

## Loading and telemetry patterns

Use explicit progress feedback and staged, readable system messages. The UI should show what is happening, not just a spinner.

### Shimmer loader

```tsx
"use client";

import React, { useEffect, useState } from "react";

export interface ShimmerLoaderProps {
  labels: string[];
  icons?: string[];
  duration?: number;
  progress?: number;
  tokenTarget?: number;
  showPercent?: boolean;
  fontSize?: number;
  paddingY?: number;
  cellPadding?: number;
  textClassName?: string;
  onComplete?: () => void;
  className?: string;
  style?: React.CSSProperties;
}

export function ShimmerLoader({
  labels = ["Processing..."],
  icons = ["✦", "◆", "✶", "❋", "✸"],
  duration = 3000,
  progress: reportedProgress,
  tokenTarget,
  showPercent = true,
  fontSize = 13,
  paddingY = 6,
  cellPadding = 3,
  onComplete,
  className = "",
  style = {},
}: ShimmerLoaderProps) {
  const [labelIdx, setLabelIdx] = useState(0);
  const [iconIdx, setIconIdx] = useState(0);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (labels.length <= 1) return;
    const interval = setInterval(() => {
      setLabelIdx((prev) => (prev + 1) % labels.length);
    }, Math.max(400, Math.floor(duration / labels.length)));
    return () => clearInterval(interval);
  }, [labels, duration]);

  useEffect(() => {
    if (icons.length <= 1) return;
    const interval = setInterval(() => {
      setIconIdx((prev) => (prev + 1) % icons.length);
    }, 240);
    return () => clearInterval(interval);
  }, [icons]);

  useEffect(() => {
    if (reportedProgress !== undefined) return;
    const startTime = Date.now();
    const timer = setInterval(() => {
      const elapsed = Date.now() - startTime;
      const fraction = Math.min(1, elapsed / duration);
      setProgress(fraction);

      if (fraction >= 1) {
        clearInterval(timer);
        onComplete?.();
      }
    }, 30);

    return () => clearInterval(timer);
  }, [duration, onComplete, reportedProgress]);

  const fraction = Math.max(0, Math.min(1, reportedProgress ?? progress));
  const currentPercent = Math.floor(fraction * 100);
  const currentToken = tokenTarget ? (fraction * tokenTarget).toFixed(1) : null;

  return (
    <div
      className={className}
      style={{
        background: "var(--surface-panel, transparent)",
        border: "1px solid var(--border-subtle, currentColor)",
        borderRadius: "6px",
        padding: `${paddingY}px 12px`,
        display: "flex",
        flexDirection: "column",
        gap: "6px",
        fontFamily: "var(--font-mono, ui-monospace, monospace)",
        fontSize: `${fontSize}px`,
        color: "var(--text-muted, currentColor)",
        position: "relative",
        overflow: "hidden",
        ...style,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          {icons.length > 0 && (
            <span style={{ color: "var(--accent-primary, currentColor)", fontWeight: 700, minWidth: "14px", textAlign: "center" }}>
              {icons[iconIdx]}
            </span>
          )}
          <span style={{ color: "var(--text-primary, inherit)", fontWeight: 600 }}>
            {labels[labelIdx % labels.length]}
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "10px", fontSize: "11px", color: "var(--text-muted, currentColor)" }}>
          {currentToken && (
            <span>
              <strong style={{ color: "var(--accent-primary, currentColor)" }}>{currentToken}k</strong> items
            </span>
          )}
          {showPercent && (
            <span style={{ color: "var(--text-primary, inherit)", fontWeight: 600 }}>
              {currentPercent}%
            </span>
          )}
        </div>
      </div>

      <div
        style={{
          height: "4px",
          background: "var(--surface-muted, transparent)",
          borderRadius: "999px",
          overflow: "hidden",
          position: "relative",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${currentPercent}%`,
            background: "linear-gradient(var(--accent-primary), var(--accent-soft))",
            borderRadius: "999px",
            transition: "width 0.1s linear",
            boxShadow: "0 0 10px var(--accent-glow, transparent)",
          }}
        />
      </div>
    </div>
  );
}
```

### Typewriter output

```tsx
"use client";

import React, { useEffect, useState } from "react";

export interface TypeWritterProps {
  text: string;
  speed?: number;
  onComplete?: () => void;
  className?: string;
  style?: React.CSSProperties;
}

export function TypeWritter({
  text,
  speed = 22,
  onComplete,
  className = "",
  style = {},
}: TypeWritterProps) {
  const [displayed, setDisplayed] = useState("");
  const [isDone, setIsDone] = useState(false);

  useEffect(() => {
    let index = 0;
    setDisplayed("");
    setIsDone(false);

    const interval = setInterval(() => {
      index++;
      if (index <= text.length) {
        setDisplayed(text.slice(0, index));
      } else {
        clearInterval(interval);
        setIsDone(true);
        onComplete?.();
      }
    }, speed);

    return () => clearInterval(interval);
  }, [text, speed, onComplete]);

  return (
    <div
      className={className}
      style={{
        fontFamily: "var(--font-mono, ui-monospace, monospace)",
        fontSize: "12px",
        color: "var(--text-muted, currentColor)",
        lineHeight: 1.5,
        display: "flex",
        alignItems: "center",
        gap: "4px",
        ...style,
      }}
    >
      <span style={{ color: "var(--accent-primary, currentColor)" }}>&gt;</span>
      <span>{displayed}</span>
      {!isDone && (
        <span
          style={{
            display: "inline-block",
            width: "6px",
            height: "12px",
            background: "var(--accent-soft, currentColor)",
            marginLeft: "2px",
            animation: "blink 0.8s infinite",
          }}
        />
      )}
    </div>
  );
}
```

### Pipeline sequence container

```tsx
"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ShimmerLoader } from "./shimmer-loader";
import { TypeWritter } from "./typing-writter";

export type PipelinePhase =
  | { type: "divider" }
  | {
      type: "bar";
      labels: string[];
      icons?: string[];
      duration: number;
      tokenTarget?: number;
      showPercent?: boolean;
    }
  | { type: "lines"; lines: string[] }
  | { type: "message"; text: string };

export interface PipelineSequenceProps {
  sequence?: PipelinePhase[];
  onComplete?: () => void;
  className?: string;
  style?: React.CSSProperties;
}

interface RenderedItem {
  id: string;
  phase: PipelinePhase;
  lineIndex?: number;
}

function Divider() {
  return (
    <div
      style={{
        color: "var(--border-focus, currentColor)",
        opacity: 0.25,
        fontSize: 11,
        letterSpacing: "1px",
        fontFamily: "var(--font-mono, ui-monospace, monospace)",
        margin: "2px 0",
      }}
    >
      {"-".repeat(44)}
    </div>
  );
}

const DEFAULT_PIPELINE: PipelinePhase[] = [
  { type: "divider" },
  {
    type: "bar",
    labels: ["Scanning pages...", "Detecting regions...", "Running analysis..."],
    icons: ["✦", "◆", "✶", "❋", "✸"],
    duration: 2500,
    tokenTarget: 0.18,
    showPercent: true,
  },
  {
    type: "lines",
    lines: ["Regions localized", "Bounding box coordinates mapped", "Speech detected"],
  },
  { type: "divider" },
  {
    type: "bar",
    labels: ["Querying memory...", "Matching glossary...", "Applying batch..."],
    icons: ["◈", "◉", "⬡", "⬢", "◍"],
    duration: 2500,
    tokenTarget: 0.84,
    showPercent: true,
  },
  {
    type: "lines",
    lines: ["Glossary phrases applied", "Layout calculated"],
  },
  { type: "divider" },
  {
    type: "bar",
    labels: ["Processing background fill...", "Rendering output...", "Packaging results..."],
    icons: ["✦", "◆", "✶", "❋", "✸"],
    duration: 2000,
    showPercent: true,
  },
  { type: "message", text: "Pipeline complete: results rendered" },
];

export function PipelineSequence({
  sequence = DEFAULT_PIPELINE,
  onComplete,
  className = "",
  style = {},
}: PipelineSequenceProps) {
  const [items, setItems] = useState<RenderedItem[]>([]);
  const phaseRef = useRef(0);
  const lineRef = useRef(0);
  const completedRef = useRef(false);

  const advance = useCallback(() => {
    const phase = sequence[phaseRef.current];
    if (!phase) {
      if (!completedRef.current) {
        completedRef.current = true;
        onComplete?.();
      }
      return;
    }

    if (phase.type === "divider") {
      setItems((prev) => [...prev, { id: `divider-${phaseRef.current}`, phase }]);
      phaseRef.current++;
      setTimeout(advance, 60);
      return;
    }

    if (phase.type === "bar") {
      setItems((prev) => [...prev, { id: `bar-${phaseRef.current}`, phase }]);
      phaseRef.current++;
      return;
    }

    if (phase.type === "lines") {
      lineRef.current = 0;
      phaseRef.current++;
      typeNextLine(phase.lines);
      return;
    }

    if (phase.type === "message") {
      setItems((prev) => [...prev, { id: `msg-${phaseRef.current}`, phase }]);
      phaseRef.current++;
      setTimeout(advance, 300);
      return;
    }
  }, [sequence, onComplete]);

  function typeNextLine(lines: string[]) {
    const idx = lineRef.current;
    if (idx >= lines.length) {
      setTimeout(advance, 150);
      return;
    }
    setItems((prev) => [
      ...prev,
      {
        id: `line-${phaseRef.current - 1}-${idx}`,
        phase: { type: "lines", lines },
        lineIndex: idx,
      },
    ]);
    lineRef.current++;
  }

  useEffect(() => {
    const timer = setTimeout(advance, 150);
    return () => clearTimeout(timer);
  }, [advance]);

  return (
    <div
      className={className}
      style={{
        background: "var(--surface-window, transparent)",
        border: "1px solid var(--border-subtle, currentColor)",
        borderRadius: "8px",
        padding: "16px 18px",
        display: "flex",
        flexDirection: "column",
        gap: 8,
        fontFamily: "var(--font-mono, ui-monospace, monospace)",
        ...style,
      }}
    >
      {items.map((item) => {
        const { id, phase } = item;

        if (phase.type === "divider") return <Divider key={id} />;

        if (phase.type === "bar") {
          return (
            <ShimmerLoader
              key={id}
              labels={phase.labels}
              icons={phase.icons}
              duration={phase.duration}
              tokenTarget={phase.tokenTarget}
              showPercent={phase.showPercent}
              onComplete={() => {
                setTimeout(advance, 100);
              }}
            />
          );
        }

        if (phase.type === "lines" && item.lineIndex !== undefined) {
          const isLast = item.lineIndex === phase.lines.length - 1;
          return (
            <TypeWritter
              key={id}
              text={phase.lines[item.lineIndex]}
              onComplete={() => {
                setTimeout(() => typeNextLine(phase.lines), isLast ? 0 : 150);
              }}
            />
          );
        }

        if (phase.type === "message") {
          return (
            <div
              key={id}
              style={{
                color: "var(--text-primary, inherit)",
                fontWeight: 700,
                fontSize: 13,
                paddingLeft: 4,
              }}
            >
              {phase.text}
            </div>
          );
        }

        return null;
      })}
    </div>
  );
}
```

## Rules to preserve

- Keep the palette consistent, dark, and work-focused.
- Prefer inline system status over modal interruption.
- Use monospaced output for operational telemetry and progress streams.
- Keep small controls compact, centered, and keyboard accessible.
- Use custom controls instead of browser default selects whenever possible.
- Ensure all form controls respect the dark theme, even when native controls are styled by the browser.

## Recommended pattern

When building UI for operational or workflow-heavy products, default to this stack:

1. Dark sidebar / panel palette with blue accents.
2. Inline status and progress updates.
3. Monospaced telemetry rows and command-style logs.
4. Keyboard-accessible, custom dropdown controls.
5. Compact controls with precise spacing and minimal visual noise.


