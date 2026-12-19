# Fixes by pattern

Native HTML first. Each pattern: what the user hears before, and the fix in HTML, plus notes for React (JSX) and Vue where they differ.

## Clickable div or span

Heard: nothing. Tab skips it.

```html
<!-- before -->
<div class="btn-primary" onclick="submitSignup()">Create account</div>
<!-- after: same class, same look -->
<button type="submit" class="btn-primary">Create account</button>
```

Reset the button's default styles in CSS if needed (`border: 0; background: ...; font: inherit; width: 100%`).
- Navigation (changes the URL) → `<a href="/path">`, not a button.
- JSX: `<div onClick>` → `<button type="button" onClick>`. Turn on `eslint-plugin-jsx-a11y` (`click-events-have-key-events`, `no-static-element-interactions`) so it doesn't come back.
- Vue: `<div @click>` → `<button type="button" @click>`.
- If it really must stay a div (rare): `role="button" tabindex="0"` plus a keydown handler for Enter and Space. That's three things to keep in sync instead of zero.

## Text above a field that isn't its label

Heard: "edit" or "password edit", with no name.

```html
<label for="password">Password</label>
<input type="password" id="password" autocomplete="new-password">
```

Or wrap it: `<label>Password <input type="password"></label>`. JSX: `htmlFor`. Every `id` must be unique on the page: in components, generate it (`useId()` in React, a prop or `useId()` in Vue 3.5+).

Placeholder-only fields have a name in most browsers, but the name disappears from the screen as soon as the user types, and placeholder grey usually fails contrast. Keep the placeholder only for an example value.

## Icon-only button

Heard: "button".

```html
<button type="button" aria-label="Menu" aria-expanded="false" aria-controls="nav">
  <svg aria-hidden="true" ...></svg>
</button>
```

- Toggle (show password, mute, bold): `aria-pressed="true|false"`, and update it on click.
- Disclosure (menu, accordion): `aria-expanded="true|false"`.
- An `<svg>` can also carry `<title>`, but `aria-label` on the button is the most reliable.
- Icon libraries: most accept `aria-hidden` / `title` props; check what the rendered HTML says, not the component's docs.

## Image without alt

Heard: the file name ("tally_logo_final_v2.png") or the link URL, or nothing.

- Image that is a link or button: alt is the destination or action: `alt="Tally home"`.
- Image that carries information: alt says the information, not "image of".
- Decorative image, or the text next to it already says it: `alt=""` (empty, not missing).
- Inside a button that also has text ("Sign up with Google"): `alt=""`.

## Custom checkbox, radio or switch

Heard: nothing (div), or "checkbox" with no state.

```html
<input type="checkbox" id="terms" required>
<label for="terms">I agree to the <a href="/terms">terms</a></label>
```

Style with `accent-color`, or hide the input visually (not with `display: none`) and style the label:

```css
.visually-hidden { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
  overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
```

A switch: `<button type="button" role="switch" aria-checked="false">Notifications</button>`.

## Hints and error messages

Heard: the field, but never the hint or the error.

```html
<input id="password" aria-describedby="pw-hint pw-error" aria-invalid="false">
<p id="pw-hint">At least 8 characters, one number.</p>
<p id="pw-error" aria-live="polite"></p>   <!-- present and empty from the start -->
```

On error: put the text into `#pw-error` and set `aria-invalid="true"`. A live region added to the page together with its text is often not announced; it must exist first. For a summary of several errors on submit, move focus to the summary (`tabindex="-1"` and `.focus()`).

## Low contrast

WCAG AA: 4.5:1 for normal text, 3:1 for large text (24px+, or 18.66px+ bold) and for icons and field borders that are needed to see the control.

Common light greys on white and a fix of the same hue:

| before | ratio | after | ratio |
|---|---|---|---|
| #aaaaaa | 2.3 | #595959 | 7.0 |
| #9aa0a6 | 2.6 | #59636e | 6.1 |
| #b0b7bf | 2.0 | #59636e | 6.1 |
| white on #7fb3ff | 2.1 | white on #0b5cd5 | 6.0 |

`#767676` is the lightest grey that passes 4.5:1 on white.

## Tab order

- `tabindex="1"` (or any positive value) moves the element before everything else. Remove it; change the DOM order if the order is wrong.
- `tabindex="0"` adds a non-interactive element to the Tab order. Only for custom widgets, and then it also needs a role and keyboard handlers.
- `tabindex="-1"` makes it focusable by script only (focus targets for dialogs and error summaries).
- CSS `order`, `flex-direction: row-reverse` and grid placement change what you see, not the Tab order.

## Vague links

"Click here", "Read more", "Learn more": screen reader users often list all links on a page, and the list then says "Read more, Read more, Read more". Name the destination: "See yearly pricing", "Log in". If the design needs a short visible label, add the rest visually hidden: `Read more<span class="visually-hidden"> about yearly pricing</span>`.

## Page structure

- `<html lang="en">` (or the page's language): picks the voice and pronunciation.
- One `<h1>` that says what the page is; no jumps (h1 → h3). Users jump by heading.
- Landmarks: `<header>`, `<nav>`, `<main>`, `<footer>`. With several `<nav>`, name them (`aria-label="Footer"`).
- A skip link as the first stop on pages with long navigation: `<a href="#main" class="skip">Skip to content</a>`.

## Dialogs and menus (check in a browser)

The script sees the HTML of a dialog, not its behaviour. Use `<dialog>` and `dialog.showModal()`: it moves focus in, keeps it in, closes on Escape and makes the page behind inert. Return focus to the button that opened it. Give it a name: `aria-labelledby` pointing at its heading.

Menus that are just links: a `<button aria-expanded>` and a list of links. Real `role="menu"` widgets need arrow-key handling; avoid them unless it's an app menu.

## Focus visibility (check in a browser)

`outline: none` without a replacement hides where the keyboard is. Use:

```css
:focus-visible { outline: 3px solid #0b5cd5; outline-offset: 2px; }
```
