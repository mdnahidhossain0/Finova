# Custom UI Control Rules

- Do not use native HTML select controls in product UI unless the platform or interaction model explicitly requires them.
- Prefer a shared custom select or combobox component for dropdown and selection controls.
- Reuse existing custom controls when available instead of browser-native UI.
- Keep custom controls keyboard accessible and provide an appropriate accessible label.
- Use a native control only when the user explicitly requests it or a platform limitation requires it. Document the reason when this exception is necessary.
- **Input Theme & Form Control Rule**:
  - Never allow unstyled browser-native inputs (for example white surfaces or default dark text) to render in any view.
  - All `<input>`, `<textarea>`, and form controls should resolve their appearance from project theme tokens rather than hard-coded colors.
  - Compact inputs such as page-jump or inline numeric controls should use centered text, monospaced digit typography, and hidden browser default spin buttons.
- **Input Icon Padding Rule**: When placing icons inside input containers (such as search or prefix icons), ensure the control includes sufficient padding or inset spacing so the icon never overlaps placeholder or user text.
- **Iconography Rule**:
  - Do not use raw emoji characters in product UI, extension interfaces, or transactional HTML emails when a crisp vector icon or text treatment is available.
  - Prefer inline SVG or system iconography styled with explicit dimensions and color values or theme tokens.
  - In transactional HTML emails, place icons in email-safe nested table cells with consistent vertical alignment to preserve rendering across clients.

