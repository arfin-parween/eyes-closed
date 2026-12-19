---
name: eyes-closed
description: Check that a web page works for people who use a keyboard and a screen reader, by listing what a screen reader announces at every Tab stop ("(no name), button"), which controls a keyboard never reaches (div and span with click handlers), and walking a real task (sign up, check out, search) step by step to find where a user without sight or mouse gets stuck - then fixing it with native elements, labels, alt text, names for icon buttons, announced errors and readable contrast, and re-running until the task completes. Use when building or reviewing HTML, JSX, Vue, Svelte or templates for forms, sign-up and login, checkout, dialogs, menus, icon buttons, custom checkboxes, dropdowns or toggles; for "make this accessible", "a11y", "WCAG", "screen reader", "keyboard navigation", or before shipping any user-facing page.
---

# Eyes Closed

AI-written front-ends look right and fail people who can't see them. The "Create account" button is a `<div>` with a click handler: the mouse works, the Tab key never reaches it. The password field has the word "Password" above it, but not as its label, so the screen reader says "password edit" and nothing else. The menu is an icon, announced as "button". The page passes a visual review and nobody using a screen reader can sign up.

This skill **listens to the page**: it prints what a keyboard and screen reader user gets, in order, walks the task they came to do, and fixes what stops them.

## The workflow

### 1. Get the HTML the browser shows

- Static HTML or server-rendered templates: use the file, or the URL of the running app.
- Pages built by JavaScript (React, Vue, Svelte, Angular): render first. It needs Node 22+ and Chrome, Chromium or Edge:

```bash
node <skill-dir>/scripts/render.mjs http://localhost:3000/signup > /tmp/signup.html
```

It loads the page headless, waits (`--wait 3000` for slow apps), and prints the final DOM with every stylesheet inlined. For a component, render a page or story that shows it in the state you care about (error shown, menu open).

### 2. Listen, and walk the task

```bash
python3 <skill-dir>/scripts/listen.py /tmp/signup.html \
    --step "Email" --step "Password" --step "I agree" --step "Create account"
```

Pick the steps from what the page is for: the controls a user must use, in order, by the words a sighted user sees. It prints:

- **The Tab order, as spoken**: `Email, edit, required` / `(no name), password edit` / `(no name), button`. Read this list as if it were all you had. It is.
- **Never reached with Tab**: elements with click handlers or `cursor: pointer` that a keyboard can't focus.
- **The task**: each step `ok` with the number of Tab presses, or `STUCK` and why ("the text 'Password' is on screen, but it isn't connected to a control").
- **Problems** by severity: no name, mouse-only, images read as file names, placeholder-only labels, error messages never announced, contrast below WCAG AA (4.5:1, or 3:1 for large text), `tabindex` > 0, vague links ("Click here"), missing `lang`, `<h1>`, `<main>`, and skipped heading levels.

Report the result before changing anything: *"A keyboard and screen reader user gets stuck at step 2 of 4. 7 blockers."*

### 3. Fix with native HTML first

Most fixes are the element the browser already made accessible. Details per pattern and framework are in `references/fixes.md`.

- **Clickable `div`/`span`** → `<button type="button">` (actions) or `<a href>` (navigation). A real `<button>` gets focus, Enter and Space, and the role for free. Restyle it to look identical.
- **Submit "button" that is a div** → `<button type="submit">` inside the form, so Enter submits too.
- **Custom checkbox** → `<input type="checkbox">` with a `<label for>`, styled (`accent-color`, or a visually hidden input plus a styled label).
- **Text above a field** → make it the `<label for="id">`. Placeholders are hints, not labels.
- **Icon-only buttons** → `aria-label="Menu"` on the button and `aria-hidden="true"` on the icon. Toggles get `aria-pressed` or `aria-expanded`.
- **Images** → `alt` that says what the image does there ("Tally home" for a logo link), or `alt=""` if decorative or the text already says it.
- **Hints and errors** → `aria-describedby` from the field to the hint and the error. Put the error in a container with `aria-live="polite"` that exists before the error appears, and set `aria-invalid="true"` on the field.
- **Contrast** → darken the text or the background until it reaches 4.5:1 (3:1 for 24px+, or 18.66px+ bold). Keep the hue so the design still reads the same.
- **Tab order** → remove `tabindex` > 0. Fix the DOM order instead.
- **Vague links** → say where they go ("Log in", "See yearly pricing").
- **Page** → `<html lang>`, a `<title>`, one `<h1>`, no skipped heading levels, `<main>` around the content.

Use ARIA only where no native element fits (tabs, a combobox with suggestions). ARIA adds a role and a name; it adds no keyboard behaviour. A `role="button"` div still needs `tabindex="0"` and Enter/Space handlers.

### 4. Re-run until the task completes

Same command, same steps. Done means: **every step `ok`, 0 blockers**, and no new problems. Then compare the spoken Tab order before and after, and make sure each stop now says what it is.

### 5. Check what a static pass can't see

The script reads HTML and CSS. It doesn't run event handlers. Before calling it done, check these in a browser with the keyboard, and once with a real screen reader (VoiceOver: Cmd+F5; NVDA on Windows is free):

- focus is visible on every stop (no `outline: none` without a replacement)
- dialogs move focus in, keep it in, close with Escape and return focus to the opener
- menus and custom widgets work with arrow keys, Enter, Space and Escape
- the error is announced when it appears
- nothing traps focus

Say which of these you checked and which you couldn't.

### 6. Report

```
## Keyboard and screen reader check: sign-up page

Task "sign up" (Email, Password, I agree, Create account):
before: stuck at step 2 of 4, 7 blockers, 21 problems
after:  completed in 10 Tab presses, 0 problems

| before (spoken)                 | after (spoken)                                              |
|---------------------------------|-------------------------------------------------------------|
| (no name), password edit        | Password, password edit, required, At least 8 characters... |
| (never reached: div)            | I agree to the terms, checkbox, not checked, required       |
| (never reached: div)            | Create account, button                                      |
| (no name), button               | Menu, button, collapsed                                     |

Not checked statically: focus visibility, the menu's keyboard behaviour (checked by hand: ...).
```

## Scope

- Static analysis of HTML and CSS: what Tab reaches, what each stop is called, contrast for solid colours. Names follow the browser's rules (checked against Chrome's accessibility tree on the demo pages).
- It doesn't run JavaScript itself (use `render.mjs`), and it can't judge text over images or gradients, focus styles, animation, or whether `alt` text is *good*. Read the transcript for that.
- It complements axe-core or Lighthouse, if the project has them: those count rule violations; this shows whether someone can do the task.
