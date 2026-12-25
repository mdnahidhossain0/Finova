# Readable Code and Formatting Rules

## General readability

- Write code for human review and maintenance, not for minimum line count.
- Do not compress multiple statements, JSX elements, callbacks, or conditional branches onto one line.
- Prefer a maximum line length of approximately 100-120 characters. Long Tailwind class strings may exceed this when splitting them would make the component harder to understand.
- Use descriptive intermediate variables and small helper functions when they make intent clearer.
- Keep indentation consistent with the surrounding file.

## React and JSX

- Put nested JSX elements on separate, properly indented lines.
- A JSX element with multiple props must use multiline formatting, with one prop per line when the opening tag would otherwise be difficult to scan.
- Put child text and child components on their own lines when an element contains multiple children.
- Do not place several sibling buttons, table cells, or nested containers on one source line.
- Expand inline event handlers when they perform more than one operation.
- Extract large repeated UI structures into clearly named components.
- Avoid monolithic components. Separate headers, filters, tables, drawers, modals, metrics, and forms when they represent distinct responsibilities.

## Functions and data structures

- Format object and array literals across multiple lines when they contain several fields or nested values.
- Format long boolean expressions with one condition per line.
- Use braces and multiline function bodies for callbacks that perform multiple actions.
- Do not use dense one-line return statements for non-trivial components.

## Required cleanup

- When editing an existing area, reformat any dense code introduced or materially changed as part of the task.
- Before finishing frontend work, run the configured formatter or manually inspect changed JSX for compressed single-line structures.
- Build and lint success do not override these readability requirements.

## Example

Avoid compressed JSX:

```jsx
<div><h2>Title</h2><button onClick={save}>Save</button></div>
```

Use readable JSX:

```jsx
<div>
  <h2>Title</h2>
  <button onClick={save}>
    Save
  </button>
</div>
```
