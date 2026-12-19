<img src="plugins/chapter-deck/.claude-plugin/icon.png" alt="" width="96" align="right">

# chapter-deck marketplace

A Claude Code plugin marketplace with one plugin, [`chapter-deck`](plugins/chapter-deck/README.md).
It summarises a book chapter's main concepts as a slide deck for non-native English readers, with
**Jargon buster** side boxes and an appendix of phrasal verbs and idioms.

## Install

In Claude Code:

```
/plugin marketplace add samirinux/chapter-deck
/plugin install chapter-deck@chapter-deck-marketplace
```

Or in one step, on Claude Code 2.1.275 or later:

```
/plugin install chapter-deck --marketplace samirinux/chapter-deck
```

From a local checkout, use `/plugin marketplace add ./path/to/chapter-deck` instead of the first line.

## Develop

```bash
python3 -m unittest discover -s tests -v      # renderer tests
claude plugin validate plugins/chapter-deck   # manifest + skill checks
claude plugin validate .                      # marketplace checks
```

## Icon

`plugins/chapter-deck/.claude-plugin/icon.png` (1024×1024) is rendered from `assets/icon.svg`.
Edit the SVG, then export it as a square PNG between 512 and 2048 px.

## License

[MIT](LICENSE)
