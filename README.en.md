[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Books

A library and reader for EPUB and PDF: collections, reading themes, highlights with notes, bookmarks and search, all on your own computer.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Livros**).

![Books](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/livros.webp)

## What it does

- A library with Reading Now, Want to Read, Finished, Books, PDFs and your own collections; covers with progress underneath
- Sort by recent, title or author; search without worrying about accents
- Real pages, two side by side in a wide window; arrow keys and the trackpad turn pages; a page slider
- Original, Sepia, Gray and Night themes, fonts and size in the Aa button
- Table of contents, bookmarks, highlights in five colours or underline, notes and the Notes & Highlights panel
- Add from the menu, by dragging or with “Open With”; removing sends the copy to the Trash

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⇧⌘A | add to library |
| ⌘N | new collection |
| ⌘F | find |
| ⇧⌘T | table of contents |
| ⇧⌘N | notes and highlights |
| ⌘D | bookmark |
| ⌘+ / ⌘- / ⌘0 | font size |
| ← / → | turn the page |
| ⌘[ | back |
| ⌃⌘F | full screen |
| ⌘⌫ | remove from library |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

