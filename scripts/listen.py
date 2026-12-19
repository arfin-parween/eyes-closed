#!/usr/bin/env python3
"""What a keyboard and screen reader user gets from an HTML page, and whether they can finish a task.

  python listen.py page.html [--step "Email" --step "Password" --step "Create account"] [--json]
  python listen.py https://localhost:8000/signup ...       (server-rendered HTML; no JavaScript is run)

It prints, in Tab order, what a screen reader announces for each stop ("Email, edit, required"),
then the controls a keyboard can't reach, then problems (no name, image file names read aloud,
placeholder-only labels, low contrast, errors that are never announced, Tab order jumps).

With --step, it walks the page like a user who can't see or use a mouse: Tab forward to a control
whose spoken name contains each step's text, in order. It reports the first step where they get stuck.

Exit status: 0 no blockers and every step reachable, 1 otherwise, 2 on a setup problem.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
AUTOCLOSE = {"p", "li", "option", "tr", "td", "th", "dt", "dd"}
CLICK_ATTRS = ("onclick", "onmousedown", "onmouseup", "@click", "v-on:click", "ng-click", "x-on:click", "(click)")
TEXT_INPUTS = {"", "text", "email", "tel", "url", "search", "number", "password", "date", "time",
               "datetime-local", "month", "week"}
VAGUE_LINKS = {"click here", "here", "read more", "more", "link", "this", "learn more", "click", "go"}


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []
        self.line = 0
        self.idx = 0

    def get(self, k, default=None):
        return self.attrs.get(k, default)

    def ancestors(self):
        p = self.parent
        while p is not None:
            yield p
            p = p.parent

    def walk(self):
        for c in self.children:
            if isinstance(c, Node):
                yield c
                yield from c.walk()

    def classes(self):
        return set((self.get("class") or "").split())


class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root
        self.css = []
        self.sheets = []

    def handle_starttag(self, tag, attrs):
        if tag in AUTOCLOSE and self.cur.tag == tag:
            self.cur = self.cur.parent
        n = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur)
        n.line = self.getpos()[0]
        if tag == "link" and "stylesheet" in n.get("rel", "").lower() and n.get("href"):
            self.sheets.append(n.get("href"))
        self.cur.children.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.cur = self.cur.parent

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        if self.cur.tag == "style":
            self.css.append(data)
        elif self.cur.tag != "script":
            self.cur.children.append(data)


# ---------- CSS: enough of the cascade for display, visibility, colours and font size ----------

def parse_css(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    rules = []
    for order, m in enumerate(re.finditer(r"([^{}]+)\{([^{}]*)\}", text)):
        decls = parse_decls(m.group(2))
        for sel in m.group(1).split(","):
            sel = sel.strip().replace(">", " ")
            if not sel or sel.startswith("@") or re.search(r"[:\[+~]", sel):
                continue
            parts = sel.split()
            comp = []
            for p in parts:
                mm = re.fullmatch(r"([a-zA-Z0-9*]+)?((?:[.#][\w-]+)*)", p)
                if not mm:
                    comp = None
                    break
                tag = (mm.group(1) or "*").lower()
                ids = re.findall(r"#([\w-]+)", mm.group(2))
                cls = re.findall(r"\.([\w-]+)", mm.group(2))
                comp.append((tag, ids, cls))
            if comp:
                spec = (sum(len(c[1]) for c in comp), sum(len(c[2]) for c in comp),
                        sum(c[0] != "*" for c in comp))
                rules.append((comp, spec, order, decls))
    return rules


def parse_decls(s):
    out = {}
    for d in s.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            out[k.strip().lower()] = v.replace("!important", "").strip().lower()
    return out


def matches_one(n, c):
    tag, ids, cls = c
    return (tag == "*" or n.tag == tag) and all(n.get("id") == i for i in ids) and set(cls) <= n.classes()


def matches(n, comp):
    if not matches_one(n, comp[-1]):
        return False
    rest = comp[:-1]
    anc = list(n.ancestors())
    for c in reversed(rest):
        while anc and not matches_one(anc[0], c):
            anc.pop(0)
        if not anc:
            return False
        anc.pop(0)
    return True


class Styles:
    INHERITED = {"color", "visibility", "font-size", "font-weight"}

    def __init__(self, rules):
        self.rules = rules
        self.cache = {}

    def own(self, n):
        if id(n) not in self.cache:
            got = {}
            for comp, spec, order, decls in sorted(self.rules, key=lambda r: (r[1], r[2])):
                if matches(n, comp):
                    got.update(decls)
            got.update(parse_decls(n.get("style") or ""))
            if "background" in got and "background-color" not in got:
                col = next((t for t in re.findall(r"#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|\b[a-z]+\b", got["background"])
                            if parse_color(t)), None)
                if col:
                    got["background-color"] = col
            self.cache[id(n)] = got
        return self.cache[id(n)]

    def get(self, n, prop):
        x = n
        while x is not None and x.tag != "#root":
            v = self.own(x).get(prop)
            if v is not None and v != "inherit":
                return v
            if prop not in self.INHERITED:
                return None
            x = x.parent
        return None


NAMED = {"white": "#ffffff", "black": "#000000", "gray": "#808080", "grey": "#808080", "red": "#ff0000",
         "green": "#008000", "blue": "#0000ff", "silver": "#c0c0c0", "lightgray": "#d3d3d3",
         "lightgrey": "#d3d3d3", "darkgray": "#a9a9a9", "darkgrey": "#a9a9a9", "orange": "#ffa500",
         "yellow": "#ffff00", "navy": "#000080", "transparent": None}


def parse_color(v):
    if not v:
        return None
    v = v.strip()
    if v in NAMED:
        v = NAMED[v]
        if v is None:
            return None
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})([0-9a-f]{2})?", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if m.group(2) and int(m.group(2), 16) == 0:
            return None
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)(?:[,\s/]+([\d.]+%?))?\s*\)", v)
    if m:
        if m.group(4) not in (None, "1", "100%") and float(m.group(4).rstrip("%")) == 0:
            return None
        return tuple(int(m.group(i)) for i in (1, 2, 3))
    return None


def luminance(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def px(v, parent=16.0):
    if not v:
        return parent
    m = re.fullmatch(r"([\d.]+)(px|rem|em|pt|%)?", v)
    if not m:
        return parent
    x, u = float(m.group(1)), m.group(2) or "px"
    return {"px": x, "rem": x * 16, "em": x * parent, "pt": x * 4 / 3, "%": x * parent / 100}[u]


# ---------- the page as assistive technology sees it ----------

class Page:
    def __init__(self, html, load_sheet=None):
        p = Parser()
        p.feed(html)
        p.close()
        self.root = p.root
        self.missing_css = []
        css = []
        for href in p.sheets:  # linked stylesheets come before <style> blocks (good enough for most pages)
            got = load_sheet(href) if load_sheet else None
            if got is None:
                self.missing_css.append(href)
            else:
                css.append(got)
        self.styles = Styles(parse_css("\n".join(css + p.css)))
        self.nodes = list(self.root.walk())
        for i, n in enumerate(self.nodes):
            n.idx = i
        self.by_id = {n.get("id"): n for n in self.nodes if n.get("id")}
        self.labels_for = {}
        for n in self.nodes:
            if n.tag == "label" and n.get("for"):
                self.labels_for.setdefault(n.get("for"), []).append(n)

    def hidden(self, n):
        """Not rendered at all (display:none, hidden, visibility:hidden): skipped by keyboard and reader."""
        for x in [n] + list(n.ancestors()):
            if x.tag == "#root":
                break
            if "hidden" in x.attrs or (x.tag == "input" and x.get("type", "").lower() == "hidden"):
                return True
            if self.styles.own(x).get("display") == "none":
                return True
        return self.styles.get(n, "visibility") == "hidden"

    def aria_hidden(self, n):
        return any(x.get("aria-hidden") == "true" for x in [n] + list(n.ancestors()))

    def text(self, n, skip=None):
        """Text a screen reader gets from an element's content (name from content)."""
        out = []
        for c in n.children:
            if isinstance(c, str):
                out.append(c)
            elif c is skip or self.hidden(c) or c.get("aria-hidden") == "true":
                continue
            elif c.get("aria-label"):
                out.append(" " + c.get("aria-label") + " ")
            elif c.tag == "img":
                out.append(" " + (c.get("alt") or "") + " ")
            elif c.tag == "svg":
                t = next((x for x in c.walk() if x.tag == "title"), None)
                out.append(" " + (self.text(t) if t else "") + " ")
            elif c.tag in ("input", "select", "textarea"):
                continue
            else:
                out.append(" " + self.text(c, skip) + " ")
        return squash("".join(out))

    def name(self, n):
        """Accessible name and where it came from (simplified accname 1.2)."""
        ids = (n.get("aria-labelledby") or "").split()
        if ids:
            t = squash(" ".join(self.text(self.by_id[i]) for i in ids if i in self.by_id))
            if t:
                return t, "aria-labelledby"
        if (n.get("aria-label") or "").strip():
            return squash(n.get("aria-label")), "aria-label"
        tag, typ = n.tag, n.get("type", "").lower()
        if tag == "input" and typ in ("submit", "reset", "button"):
            v = n.get("value")
            if v:
                return squash(v), "value"
            if typ != "button":
                return {"submit": "Submit", "reset": "Reset"}[typ], "default"
        if tag == "input" and typ == "image":
            return squash(n.get("alt") or ""), "alt"
        if tag in ("input", "select", "textarea") and typ not in ("submit", "reset", "button", "image"):
            labels = list(self.labels_for.get(n.get("id"), [])) if n.get("id") else []
            labels += [a for a in n.ancestors() if a.tag == "label"]
            t = squash(" ".join(self.text(l, skip=n) for l in labels))
            if t:
                return t, "label"
        if tag in ("img", "area"):
            return squash(n.get("alt") or ""), "alt"
        if tag == "fieldset":
            lg = next((c for c in n.children if isinstance(c, Node) and c.tag == "legend"), None)
            if lg:
                return self.text(lg), "legend"
        if self.role(n)[0] in ("button", "link", "checkbox", "radio button", "tab", "menu item", "option",
                                "switch", "heading", "toggle button"):
            t = self.text(n)
            if t:
                return t, "content"
        if (n.get("title") or "").strip():
            return squash(n.get("title")), "title"
        if tag in ("input", "textarea") and (n.get("placeholder") or "").strip():
            return squash(n.get("placeholder")), "placeholder"
        return "", ""

    def role(self, n):
        """(spoken role, is a control)"""
        r = (n.get("role") or "").split()
        r = r[0] if r else ""
        explicit = {"button": "button", "link": "link", "checkbox": "checkbox", "radio": "radio button",
                    "switch": "switch", "tab": "tab", "menuitem": "menu item", "option": "option",
                    "textbox": "edit", "combobox": "combo box", "slider": "slider", "dialog": "dialog",
                    "alert": "alert", "heading": "heading", "img": "graphic", "navigation": "navigation",
                    "main": "main", "banner": "banner", "contentinfo": "content info", "search": "search",
                    "presentation": "", "none": ""}
        if r in explicit:
            return explicit[r], r in ("button", "link", "checkbox", "radio", "switch", "tab", "menuitem",
                                      "option", "textbox", "combobox", "slider")
        t, typ = n.tag, n.get("type", "").lower()
        if t == "a":
            return ("link", True) if "href" in n.attrs else ("", False)
        if t == "button":
            return ("toggle button" if n.get("aria-pressed") in ("true", "false") else "button"), True
        if t == "input":
            if typ in ("submit", "reset", "button", "image", "file"):
                return "button", True
            if typ == "checkbox":
                return "checkbox", True
            if typ == "radio":
                return "radio button", True
            if typ == "range":
                return "slider", True
            if typ == "password":
                return "password edit", True
            return "edit", True
        if t == "select":
            return "combo box", True
        if t == "textarea":
            return "multi-line edit", True
        if t == "summary":
            return "button", True
        if n.get("contenteditable") in ("", "true", "plaintext-only"):
            return "editable text", True
        if re.fullmatch(r"h[1-6]", t):
            return f"heading level {t[1]}", False
        if t == "img":
            return ("graphic", False) if n.get("alt") != "" else ("", False)
        return {"nav": "navigation", "main": "main", "dialog": "dialog", "form": "form"}.get(t, ""), False

    def states(self, n):
        s = []
        typ = n.get("type", "").lower()
        if n.tag == "input" and typ in ("checkbox", "radio"):
            s.append("checked" if "checked" in n.attrs else "not checked")
        elif n.get("role") in ("checkbox", "radio", "switch"):
            ac = n.get("aria-checked")
            s.append({"true": "checked", "false": "not checked", "mixed": "half checked"}.get(ac, "state unknown"))
        if n.get("aria-pressed") in ("true", "false"):
            s.append("pressed" if n.get("aria-pressed") == "true" else "not pressed")
        if n.get("aria-expanded") in ("true", "false"):
            s.append("expanded" if n.get("aria-expanded") == "true" else "collapsed")
        if "required" in n.attrs or n.get("aria-required") == "true":
            s.append("required")
        if n.get("aria-invalid") == "true":
            s.append("invalid entry")
        return s

    def description(self, n):
        ids = ((n.get("aria-describedby") or "") + " " + (n.get("aria-errormessage") or "")).split()
        return squash(" ".join(self.text(self.by_id[i]) for i in ids if i in self.by_id and not self.hidden(self.by_id[i])))

    def focusable(self, n):
        if self.hidden(n) or "disabled" in n.attrs or n.get("inert") is not None:
            return False
        ti = n.get("tabindex")
        if ti is not None and re.fullmatch(r"-?\d+", ti.strip()):
            return int(ti) >= 0
        if n.tag == "a":
            return "href" in n.attrs
        if n.tag in ("button", "select", "textarea", "summary", "iframe"):
            return True
        if n.tag == "input":
            return n.get("type", "").lower() != "hidden"
        return n.get("contenteditable") in ("", "true")

    def clickable(self, n):
        if any(a in n.attrs for a in CLICK_ATTRS):
            return True
        return self.styles.own(n).get("cursor") == "pointer"

    def fallback(self, n):
        """What screen readers read instead when a control has no name: an image's file name."""
        img = n if n.tag == "img" else next((c for c in n.walk() if c.tag == "img" and c.get("alt") is None
                                             and not self.aria_hidden(c)), None)
        return file_name(img.get("src", "")) if img is not None and img.get("alt") is None else ""

    def speak(self, n):
        name, src = self.name(n)
        role, _ = self.role(n)
        parts = [name or "(no name)"]
        if role:
            parts.append(role)
        parts += self.states(n)
        d = self.description(n)
        if d:
            parts.append(d)
        return ", ".join(parts), name, src


def file_name(src):
    return os.path.basename(src.split("?")[0]) or src


def squash(s):
    return re.sub(r"\s+", " ", s or "").strip()


def where(n):
    a = n.attrs
    bits = [n.tag]
    if a.get("id"):
        bits.append("#" + a["id"])
    if a.get("class"):
        bits.append("." + ".".join(a["class"].split()[:2]))
    return "<" + "".join(bits) + f"> line {n.line}"


def analyse(page):
    nodes = page.nodes
    focus = [n for n in nodes if page.focusable(n)]
    pos = sorted([n for n in focus if int((n.get("tabindex") or "0").strip() or 0) > 0],
                 key=lambda n: int(n.get("tabindex")))
    order = pos + [n for n in focus if n not in pos]
    walk = []
    problems = []

    def problem(sev, n, msg, also=()):
        problems.append({"severity": sev, "where": where(n) if n is not None else "page", "problem": msg,
                         "line": n.line if n is not None else 0,
                         "_node": [id(x) for x in (n, *also) if x is not None]})

    for n in order:
        said, name, src = page.speak(n)
        role, is_control = page.role(n)
        if page.aria_hidden(n):
            said, name = "(silence: focus lands here but nothing is announced)", ""
        walk.append({"says": said, "name": name, "role": role, "where": where(n), "node": n})
        if page.aria_hidden(n):
            problem("blocker", n, "focusable but aria-hidden: Tab lands on it and the screen reader says nothing")
        elif not name and (is_control or role in ("link", "button")) and page.fallback(n):
            problem("blocker", n, f"no name: its only content is an image without alt, so screen readers "
                                  f"fall back to the file name or URL (\"{page.fallback(n)}\")")
        elif not name and (is_control or role in ("link", "button")):
            problem("blocker", n, f"announced as \"{said}\": no name, so nobody knows what it does")
        elif src == "placeholder":
            problem("serious", n, f"named only by its placeholder (\"{name}\"): no visible label once typing starts; use <label>")
        if not role and not is_control:
            problem("serious", n, "Tab stops here but it has no role: the user hears only text and doesn't know what it is")
        if role == "link" and name.lower().strip(" .!") in VAGUE_LINKS:
            problem("serious", n, f"link named \"{name}\": out of context (links list) it says nothing about where it goes")
        if n.get("role") in ("checkbox", "radio", "switch") and n.get("aria-checked") is None:
            problem("serious", n, "custom checkbox without aria-checked: checked or not is never announced")
        if n in pos:
            problem("serious", n, f"tabindex=\"{n.get('tabindex')}\" moves it to the front of the Tab order, away from where it sits on the page")

    mouse_only = []
    for n in nodes:
        if page.hidden(n) or page.focusable(n) or "disabled" in n.attrs:
            continue
        role, is_control = page.role(n)
        if page.clickable(n) or is_control:
            if any(page.focusable(a) for a in n.ancestors()):
                continue  # inside a focusable control (an icon in a button)
            text = page.text(n) or page.name(n)[0]
            how = "click handler" if any(a in n.attrs for a in CLICK_ATTRS) else (
                "cursor: pointer" if page.clickable(n) else f"role {n.get('role')}")
            mouse_only.append({"where": where(n), "text": text, "node": n, "how": how})
            problem("blocker", n, f"mouse only ({how}, no tabindex): \"{text or '(no text)'}\" can't be reached "
                                  f"or used with a keyboard, and isn't announced as a control")

    for n in nodes:
        if n.tag == "img" and n.get("alt") is None and n.get("role") not in ("presentation", "none") \
                and not page.hidden(n) and not page.aria_hidden(n) and not any(page.focusable(a) for a in n.ancestors()):
            problem("serious", n, f"image without alt: screen readers may read its file name "
                                  f"\"{file_name(n.get('src', ''))}\" (use alt=\"\" if decorative)")

    described = set()
    for n in nodes:
        for k in ("aria-describedby", "aria-errormessage", "aria-labelledby"):
            described.update((n.get(k) or "").split())
    for n in nodes:
        key = " ".join([n.get("id") or ""] + sorted(n.classes()))
        if re.search(r"error|invalid", key, re.I) and n.tag not in ("input", "select", "textarea", "form"):
            live = n.get("role") in ("alert", "status") or n.get("aria-live") in ("polite", "assertive") or \
                any(a.get("role") in ("alert", "status") or a.get("aria-live") in ("polite", "assertive") for a in n.ancestors())
            if not live and (n.get("id") or "") not in described:
                problem("serious", n, f"error message \"{page.text(n) or '(empty)'}\" is never announced: not linked "
                                      f"to its field (aria-describedby) and not in a live region")

    low = {}
    for n in nodes:
        own = squash("".join(c for c in n.children if isinstance(c, str)))
        if not re.search(r"\w", own) or page.hidden(n) or page.aria_hidden(n) or n.tag in ("title", "option", "style", "script"):
            continue
        fg = parse_color(page.styles.get(n, "color") or "") or (0, 0, 0)
        bg = None
        for x in [n] + list(n.ancestors()):
            if x.tag == "#root":
                break
            bg = parse_color(page.styles.own(x).get("background-color") or "")
            if bg:
                break
        bg = bg or (255, 255, 255)
        size = 16.0
        for x in reversed([n] + list(n.ancestors())):
            if x.tag != "#root":
                size = px(page.styles.own(x).get("font-size"), size)
        weight = page.styles.get(n, "font-weight") or ""
        bold = weight in ("bold", "bolder") or (weight.isdigit() and int(weight) >= 700) or \
            n.tag in ("b", "strong", "h1", "h2", "h3", "h4", "h5", "h6", "th")
        large = size >= 24 or (bold and size >= 18.66)
        need = 3.0 if large else 4.5
        ratio = contrast(fg, bg)
        if ratio < need and "disabled" not in n.attrs:
            low.setdefault((fg, bg, need), []).append((n, own, ratio))
    for (fg, bg, need), items in low.items():
        n, own, ratio = items[0]
        more = f" and {len(items) - 1} more with the same colours" if len(items) > 1 else ""
        problem("serious", n, f"low contrast {ratio:.1f}:1 (needs {need}:1): \"{own[:40]}\"{more}, "
                              f"#{'%02x%02x%02x' % fg} on #{'%02x%02x%02x' % bg}", also=[i[0] for i in items[1:]])

    html = next((n for n in nodes if n.tag == "html"), None)
    if html is None or not (html.get("lang") or "").strip():
        problem("minor", html, "no lang on <html>: the screen reader may read the page with the wrong voice")
    title = next((n for n in nodes if n.tag == "title"), None)
    if title is None or not page.text(title):
        problem("minor", None, "no <title>: the tab and window are announced without a name")
    heads = [(int(n.tag[1]), page.text(n), n) for n in nodes if re.fullmatch(r"h[1-6]", n.tag) and not page.hidden(n)]
    if not any(h[0] == 1 for h in heads):
        problem("minor", None, "no <h1>: nothing tells the user what the page is when they jump by heading")
    prev = 0
    for lvl, t, n in heads:
        if prev and lvl > prev + 1:
            problem("minor", n, f"heading jumps from h{prev} to h{lvl} (\"{t}\"): looks like a missing section")
        prev = lvl
    if not any(n.tag == "main" or n.get("role") == "main" for n in nodes):
        problem("minor", None, "no <main>: users can't jump straight to the content")
    hrefs = {}
    for w in walk:
        n = w["node"]
        if w["role"] == "link" and w["name"]:
            hrefs.setdefault(w["name"].lower(), set()).add(n.get("href"))
    for nm, hs in hrefs.items():
        if len(hs) > 1:
            problem("minor", None, f"{len(hs)} links all named \"{nm}\" go to different places")
    return walk, mouse_only, problems, heads


def run_task(page, walk, mouse_only, steps):
    """Tab forward through the walk for each step, like a user who can't see the screen."""
    results, i, stuck = [], 0, None
    for s in steps:
        want = s.lower()
        hit = next((k for k in range(i, len(walk)) if want in walk[k]["name"].lower()), None)
        if hit is None:
            hit_back = next((k for k in range(len(walk)) if want in walk[k]["name"].lower()), None)
            why = None
            m = next((m for m in mouse_only if want in (m["text"] or "").lower()), None)
            if m:
                why = f"it's {m['where']} with a {m['how']}: Tab never lands on it"
            elif hit_back is not None:
                why = f"it comes earlier in the Tab order (stop {hit_back + 1}) than the step before it"
            else:
                # visible text on the page: probably a control whose label isn't connected
                for n in page.nodes:
                    own = squash("".join(c for c in n.children if isinstance(c, str))).lower()
                    if want in own and not page.hidden(n):
                        box = n.parent
                        small = box is not None and sum(isinstance(c, Node) for c in box.children) <= 4
                        near = next((m for m in mouse_only if m["node"].parent is n or
                                     (small and m["node"].parent is box)), None)
                        if near:
                            why = (f"the control next to \"{s}\" is {near['where']} with a {near['how']}: "
                                   f"Tab never lands on it")
                            break
                        nxt = next((w for w in walk if w["node"].idx > n.idx), None)
                        if nxt:
                            why = (f"the text \"{s}\" is on screen, but it isn't connected to a control; the next "
                                   f"Tab stop is announced as \"{nxt['says']}\"")
                        else:
                            why = f"the text \"{s}\" is on screen, but no control after it can be reached"
                        break
                why = why or "nothing on the page is announced with that name"
            results.append({"step": s, "ok": False, "why": why})
            if stuck is None:
                stuck = len(results)
        else:
            presses = hit - i + 1
            results.append({"step": s, "ok": True, "stop": hit + 1, "says": walk[hit]["says"], "tabs": presses})
            i = hit + 1
    return results, stuck


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", help="HTML file or http(s) URL")
    ap.add_argument("--step", action="append", default=[], help="text of a control the task needs, in order")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        if re.match(r"https?://", a.page):
            html = urllib.request.urlopen(a.page, timeout=30).read().decode("utf-8", "replace")
        else:
            html = open(a.page, encoding="utf-8", errors="replace").read()
    except OSError as e:
        print(f"listen: can't read {a.page}: {e}", file=sys.stderr)
        sys.exit(2)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    def load_sheet(href):
        try:
            if re.match(r"https?://", a.page) or re.match(r"https?://", href):
                url = urllib.parse.urljoin(a.page, href)
                return urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace")
            path = os.path.join(os.path.dirname(os.path.abspath(a.page)), href.split("?")[0].lstrip("/"))
            return open(path, encoding="utf-8", errors="replace").read()
        except (OSError, ValueError):
            return None

    page = Page(html, load_sheet)
    walk, mouse_only, problems, heads = analyse(page)
    task, stuck = run_task(page, walk, mouse_only, a.step) if a.step else ([], None)
    blockers = sum(p["severity"] == "blocker" for p in problems)
    failed = blockers > 0 or stuck is not None

    if a.json:
        print(json.dumps({"tab_order": [{k: v for k, v in w.items() if k != "node"} for w in walk],
                          "mouse_only": [{k: v for k, v in m.items() if k != "node"} for m in mouse_only],
                          "problems": [{k: v for k, v in p.items() if k != "_node"} for p in problems], "task": task, "stuck_at_step": stuck,
                          "headings": [{"level": h[0], "text": h[1]} for h in heads]}, indent=2))
        sys.exit(1 if failed else 0)

    print(f"What a keyboard and screen reader user hears, in Tab order ({len(walk)} stops):\n")
    flagged = {i for p in problems if p["severity"] != "minor" for i in p["_node"]}
    for k, w in enumerate(walk, 1):
        mark = "  <--" if id(w["node"]) in flagged else ""
        print(f"  {k:>2}  {w['says']}{mark}")
    if mouse_only:
        print(f"\nNever reached with Tab ({len(mouse_only)}: they work with a mouse only):\n")
        for m in mouse_only:
            print(f"      \"{m['text'] or '(no text)'}\"  {m['where']}, {m['how']}")
    if heads:
        print("\nHeadings (what 'jump by heading' gives):  " + "  ".join(f"h{l} {t}" for l, t, _ in heads))
    if task:
        print(f"\nTask, without sight or mouse ({len(task)} steps):\n")
        for k, r in enumerate(task, 1):
            if r["ok"]:
                print(f"  {k}. {r['step']:<22} ok    Tab x{r['tabs']}: \"{r['says']}\"")
            else:
                print(f"  {k}. {r['step']:<22} STUCK {r['why']}")
    if problems:
        order = {"blocker": 0, "serious": 1, "minor": 2}
        print(f"\nProblems ({blockers} blockers, {sum(p['severity'] == 'serious' for p in problems)} serious, "
              f"{sum(p['severity'] == 'minor' for p in problems)} minor):\n")
        for p in sorted(problems, key=lambda p: (order[p["severity"]], p["line"])):
            print(f"  {p['severity']:<8} {p['where']}\n           {p['problem']}")
    print()
    if task:
        print(f"Task: {'completed' if stuck is None else f'stuck at step {stuck} of {len(task)}'}.", end=" ")
    print(f"{blockers} blockers, {len(problems)} problems in all." if problems else "No problems found.")
    if page.missing_css:
        print(f"Couldn't load {len(page.missing_css)} stylesheet(s) ({', '.join(page.missing_css[:3])}): "
              f"hidden elements and colours from them weren't seen.")
    print("(Static check of the HTML: no JavaScript is run. For pages built by JavaScript, render them first with "
          "render.mjs. Check focus moves, dialogs and live updates in a browser.)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
