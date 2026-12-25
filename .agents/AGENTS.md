# Development Safety Rule — Preserve Existing Logic

Before modifying any file:

1. **Treat the current file contents** (including local edits and staged changes) as the source of truth.
2. **Never replace an entire function or block** unless explicitly instructed.
3. **Merge new functionality** into the existing implementation.
4. **If a section looks unrelated** or you cannot determine its purpose, preserve it and ask before removing it.
5. **When refactoring, verify** that all existing behavior and integrations remain intact.
6. **After proposing changes, perform a feature-preservation audit**:
   - List existing responsibilities of the file.
   - Confirm which are unchanged.
   - Confirm which are extended.
   - Confirm that none were removed unintentionally.

> [!IMPORTANT]
> Development work should be additive, not destructive. Always merge new functionality into the current implementation. Before suggesting or generating changes, audit the file for existing features and preserve all unrelated logic. If a proposed change would remove existing behavior, explicitly call it out rather than silently overwriting it.

# Token-Efficient Surgical Patching

When modifying code:
1. **Prefer minimal, surgical patches**: Change only the exact lines needed; avoid rewriting surrounding code or regenerating entire blocks unnecessarily.
2. **Inspect before editing**: For large code files or UI components, locate exact line ranges first before modifying.
3. **Avoid broad formatting churn**: Preserve surrounding whitespace and existing structure to keep diffs minimal and focused.
4. **Targeted function edits**: In large functions, prefer small modular helpers or targeted line edits over replacing large function bodies.
5. **Scoped implementations**: Address implementation tasks one issue at a time for maximum clarity and token efficiency.

# Context Management & Documentation Strategy

To preserve customization budget, do not encode granular project details into AGENTS.md. Keep it short (200-400 lines max) and focused on stable behavioral and architectural rules.

For specific implementation details, always refer to the relevant project documentation:
- **`ARCHITECTURE.md`** → Read for system overview, module interactions, and core principles.
- **`DEVELOPMENT.md`** → Read for coding conventions, performance guidelines, and testing rules.
- **`UI_GUIDELINES.md`** → Read for UI standards, responsiveness guidelines, and design consistency.

If you are missing context on how to implement a feature or design a UI element, read the relevant document before proceeding.
