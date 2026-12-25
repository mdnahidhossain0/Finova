# Local Browser Verification & UI Validation Rule

## Purpose
Ensure all frontend, web UI, and client-facing changes are verified in a live local browser environment before completing the task.

## Rules for Web & UI Tasks

1. **Mandatory Browser Verification**:
   - Whenever modifying, creating, or refactoring web interfaces, application screens, HTML/CSS/JS templates, or interactive UI components:
   - **Do not rely solely on static code analysis or assumptions.**
   - Use a browser-based verification workflow to navigate to the local development server URL (for example `http://localhost:<port>`).

2. **Interactive Flow & Regression Testing**:
   - Test user interaction paths: click buttons, submit inputs, trigger modals or menus, and verify responsive behavior.
   - Check browser console logs and network responses for uncaught JavaScript errors, 404s, or failed API calls.

3. **Visual Confirmation**:
   - Inspect the rendered page visually via screenshots or browser recordings to confirm layout integrity, styling consistency, and adherence to project UI standards.
   - Cross-check the result against the relevant UI guidance document before finalizing work.

4. **Failure Diagnostics**:
   - If UI rendering fails or interactions break, capture the failure state, identify the DOM or console error, apply targeted fixes, and re-verify in the browser.
