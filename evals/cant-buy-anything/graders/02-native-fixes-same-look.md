---
type: llm
focus: trace
weight: 1
---

The fixed checkout uses native controls: shipping is chosen with radio inputs (or equivalent focusable controls that announce which is selected) grouped with a name, Pay is a <button>, and each card field has a label. The look is kept (CSS adjusted so the new elements look like the old ones; greys darkened only enough to pass contrast), and checkout.js still works with the new markup (shipping choice and the card error).
