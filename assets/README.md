# Drawing style guide

The profile's figures follow one visual system, called "Schematic": the language of an engineering drawing. Keep new figures consistent with it.

## Regenerate

```sh
python tools/render_assets.py
```

The script writes `banner-{light,dark}.svg` and `system-map-{light,dark}.svg`. It refuses to write anything if a text colour falls below 4.5:1 contrast on a GitHub background, or if a label would overflow its box. Edit the script, never the SVGs by hand.

## Colour tokens

| Token | Light | Dark | Use |
|---|---|---|---|
| `ink` | `#1f2328` | `#e6edf3` | Names, titles, node outlines |
| `muted` | `#59636e` | `#9198a1` | Body text, edges, legends |
| `hair` | `#d1d9e0` | `#3d444d` | Frames, rules, inner boxes, the banner motif. Decorative only, never text |
| `accent` | `#c2410c` | `#fb923c` | The redline: figure labels, numbered balloons, the trust boundary. Nothing else |

Backgrounds stay transparent. The dark variant is checked against both GitHub dark (`#0d1117`) and dark dimmed (`#212830`).

## Type

One monospace system stack for everything, so widths are predictable (0.6 em per character). Web fonts can't load inside SVGs shown through `<img>`.

| Role | Size | Weight |
|---|---|---|
| Banner name | 64 | 600 |
| Banner role | 26 | 400 |
| Repository name | 14 | 600 |
| Component name, body | 13 | 600 / 400 |
| Type tag, legend, labels | 11–12 | 400–600, letter-spaced, uppercase |

## Line semantics

- **Solid edge:** the connection exists on `main`.
- **Dashed edge or box section:** in progress. Labelled `next:` inside a node.
- **Dotted redline:** a trust boundary.
- **Numbered balloon:** matches a row in the table under the figure, which holds the evidence link.

## Rules

- A drawing shows only what the repositories contain. When an interface changes, update the figure and the evidence table together.
- Every fact in a figure must also exist as text in the README, because figures are unreadable on phones and to screen readers.
- Ship each figure as a light/dark pair inside `<picture>`, with `alt` text that states what the figure shows.
- Keep each SVG under 30 KB, with no external references, scripts or animation.
