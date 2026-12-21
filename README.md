# eyes-closed

**Day 13 of [30 Days of Claude Skills](https://github.com/arfin-parween/30-days-of-claude-skills)**

![Before and after: on a sign-up page, a keyboard and screen reader user got stuck at step 2 of 4 with 7 blockers; after the fix, the task completes in 10 Tab presses with 0 problems](assets/before-after.png)

AI-written front-ends look right and fail the people who can't see them. The "Create account" button is a `<div>` with a click handler: a mouse can click it, the Tab key never reaches it. The word "Password" sits above the password field, but it isn't its label, so the screen reader says "password edit" and nothing more. The menu is an icon, announced as "button".

`eyes-closed` makes Claude **listen to the page**. It prints what a keyboard and screen reader user hears at each Tab stop, and walks the task the page is for (sign up, pay, search) to find where that user gets stuck. Then it fixes the page with native HTML and runs the check again until the task completes.

## The demo

A sign-up page, written the way AI assistants usually write one. It looks fine. Tabbing through it with a screen reader:

```
$ python3 ../../scripts/listen.py before/index.html \
      --step Email --step Password --step "I agree" --step "Create account"

What a keyboard and screen reader user hears, in Tab order (12 stops):

   1  Read more, link  <--
   2  (no name), link  <--
   3  (no name), button  <--
   4  Email, edit  <--
   5  (no name), password edit  <--
   6  Country, combo box
   7  terms, link
   8  (no name), button  <--
   9  Click here, link  <--
  ...

Never reached with Tab (3: they work with a mouse only):

      "(no text)"  <span.eye> line 53, click handler
      "(no text)"  <div.checkbox> line 68, click handler
      "Create account"  <div.btn-primary> line 72, click handler

Task, without sight or mouse (4 steps):

  1. Email           ok    Tab x4: "Email, edit"
  2. Password        STUCK the text "Password" is on screen, but it isn't connected to a control;
                           the next Tab stop is announced as "(no name), password edit"
  3. I agree         STUCK the control next to "I agree" is <div.checkbox> line 68 with a click
                           handler: Tab never lands on it
  4. Create account  STUCK it's <div.btn-primary> line 72 with a click handler: Tab never lands on it

Problems (7 blockers, 11 serious, 3 minor):

  blocker  <a> line 36
           no name: its only content is an image without alt, so screen readers fall back to the
           file name or URL ("tally_logo_final_v2.png")
  blocker  <button.icon-btn> line 37
           announced as "(no name), button": no name, so nobody knows what it does
  ...
  serious  <p#pw-error.error-msg> line 58
           error message "Password is too short." is never announced: not linked to its field
           (aria-describedby) and not in a live region
  serious  <div.btn-primary> line 72
           low contrast 2.1:1 (needs 4.5:1): "Create account", #ffffff on #7fb3ff
  ...

Task: stuck at step 2 of 4. 7 blockers, 21 problems in all.
```

The fixed page ([`after/`](examples/signup/after/index.html)) looks the same: same layout, same classes, greys a little darker. The elements underneath are native:

```
   1  See yearly pricing, link
   2  Tally home, link
   3  Menu, button, collapsed
   4  Email, edit, required
   5  Password, password edit, required, At least 8 characters, one number.
   6  Show password, toggle button, not pressed
   7  Country, combo box
   8  I agree to the terms, checkbox, not checked, required
   9  terms, link
  10  Create account, button
  11  Sign up with Google, button
  12  Log in, link
  ...

  1. Email           ok    Tab x4: "Email, edit, required"
  2. Password        ok    Tab x1: "Password, password edit, required, At least 8 characters, one number."
  3. I agree         ok    Tab x3: "I agree to the terms, checkbox, not checked, required"
  4. Create account  ok    Tab x2: "Create account, button"

Task: completed. No problems found.
```

| | before | after |
|---|---|---|
| sign-up task | stuck at step 2 of 4 | completed, 10 Tab presses |
| Tab stops with no name | 4 | 0 |
| controls a keyboard can't reach | 3 | 0 |
| text below 4.5:1 contrast | 5 colour pairs | 0 |
| problems in all | 21 | 0 |

The fixes are ordinary HTML: `<button type="submit">` instead of the div, `<input type="checkbox">` with a `<label>`, `<label for>` on both fields, `aria-label` on the icon buttons, `alt` on the logo, `aria-describedby` and a live region for the hint and the error, darker greys, and no `tabindex="1"`.

### Checked against Chrome

The accessible names come from a simplified version of the browser's naming rules. On both demo pages they match the names in Chrome's own accessibility tree, read through the DevTools protocol. That includes the cases that trip people up: Chrome gives the logo link and the Google button **no name at all** (only screen readers' fallbacks read the file name), and a `<label for>` pointing at a contenteditable `div` labels nothing.

Run it yourself (Python 3.8+, no packages):

```bash
git clone https://github.com/arfin-parween/eyes-closed
cd eyes-closed/examples/signup
python3 ../../scripts/listen.py before/index.html --step Email --step Password --step "I agree" --step "Create account"
python3 ../../scripts/listen.py after/index.html  --step Email --step Password --step "I agree" --step "Create account"
```

## How it works

[`scripts/listen.py`](scripts/listen.py) parses the HTML and its CSS (`<style>` and linked local stylesheets) and works out, for each element:

- whether Tab reaches it (native controls, `tabindex`, `disabled`, `hidden`, `display: none`), and in what order
- what a screen reader calls it: name (`aria-labelledby`, `aria-label`, `<label>`, `alt`, content, `title`, placeholder), role and state (checked, pressed, expanded, required) and description (`aria-describedby`)
- whether it looks clickable but isn't focusable (click handlers in plain HTML, Vue, Angular and Alpine syntax, or `cursor: pointer`)
- the contrast of its text against its background, with the WCAG large-text rule

With `--step`, it Tabs forward through the page for each step, as a user who can't see the screen would, and explains the first place they get stuck.

For pages that JavaScript builds (React, Vue, Svelte), [`scripts/render.mjs`](scripts/render.mjs) loads the page in headless Chrome or Edge and prints the final HTML with every stylesheet inlined. On the demo, a JavaScript-built copy of the page with an external stylesheet gives the same result as the plain HTML.

```bash
node scripts/render.mjs http://localhost:3000/signup > signup.html
python3 scripts/listen.py signup.html --step ...
```

Claude uses these to show what a user hears before changing anything, fixes it with native elements first (patterns for HTML, JSX and Vue in [the reference](references/fixes.md)), and runs the check again until the task completes. It also says what a static check can't see (focus styles, dialog focus, keyboard behaviour of custom widgets) and what to test by hand.

It triggers when you build or review forms, sign-up, checkout, dialogs, menus, icon buttons and custom controls, and on *"make this accessible"*, *"screen reader"*, *"keyboard"* or *"WCAG"*.

## Install

**Claude Code** (all projects):

```bash
git clone https://github.com/arfin-parween/eyes-closed ~/.claude/skills/eyes-closed
```

For one project only, clone it into `.claude/skills/eyes-closed` inside that project. To update: `git -C ~/.claude/skills/eyes-closed pull`

**Claude.ai**: download the repo as a ZIP (Code → Download ZIP) and upload it under Settings → Capabilities → Skills.

## Requirements and limits

- `listen.py`: Python 3.8+, standard library only. `render.mjs`: Node 22+ and Chrome, Chromium or Edge.
- It's a static check. It doesn't press keys or run event handlers, so it can't see focus styles, focus moving into dialogs, arrow-key behaviour in menus, or text over images and gradients. Claude lists these for a manual check with a keyboard and a real screen reader (VoiceOver, NVDA).
- It can't tell whether `alt` text is *good*, only whether it's there. Read the transcript for that.
- It complements axe-core and Lighthouse: they count rule violations, this shows whether a person can finish the task.

## Contributing

Contributions are welcome, including your first one. [CONTRIBUTING.md](CONTRIBUTING.md) shows how to set up and check a change.

## License

MIT
