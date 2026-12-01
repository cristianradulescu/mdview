<a id="top"></a>

# mdview Markdown Showcase

A test document covering every Markdown element mdview renders: CommonMark,
plus tables and strikethrough. The last sections check link handling, raw HTML
safety and syntax the viewer does **not** support yet.

Jump to: [Headings](#headings) · [Text](#text) · [Lists](#lists) ·
[Code](#code) · [Tables](#tables) · [Links](#links) · [Images](#images) ·
[HTML](#html) · [Security](#security) · [Unsupported](#unsupported)

---

<a id="headings"></a>

## Headings

# Heading level 1
## Heading level 2
### Heading level 3
#### Heading level 4
##### Heading level 5
###### Heading level 6

Setext heading level 1
======================

Setext heading level 2
----------------------

### Heading with `inline code`, *emphasis* and a [link](https://commonmark.org)

<a id="text"></a>

## Text

### Paragraphs and line breaks

This is a paragraph. Lines that are next to each other in the source
are joined into one paragraph, like these two.

This line ends with two spaces,  
so it breaks here (hard line break with trailing spaces).

This line ends with a backslash,\
so it breaks here too.

### Emphasis

- *Italic with asterisks* and _italic with underscores_
- **Bold with asterisks** and __bold with underscores__
- ***Bold and italic*** and **bold with _nested italic_ inside**
- ~~Strikethrough~~ and ~~**bold strikethrough**~~
- `Inline code`, ``code with a ` backtick``, and `<html> is not parsed here`
- Intra-word: un*frigging*believable, but snake_case_words stay as they are

### Blockquotes

> A simple blockquote.

> A blockquote that spans
> several lines in the source.
>
> And has a second paragraph.

> Blockquotes can contain other elements:
>
> ## A heading
>
> - a list item
> - another one
>
> ```python
> print("code in a quote")
> ```
>
> > And nested blockquotes.
> >
> > > Three levels deep.

### Horizontal rules

Three ways to write one:

---

***

___

### Escapes and entities

\*Not italic\*, \`not code\`, \# not a heading, \[not a link\](url), 1\. not a list

Entities: &copy; &reg; &trade; &mdash; &hellip; &amp; &lt;tag&gt; &#9731; &#x1F600;

Unicode: café, naïve, Ελληνικά, Русский, 日本語, 中文, العربية, emoji 🚀✨

<a id="lists"></a>

## Lists

### Unordered

- Item with a dash
- Another item
  - Nested item
  - Another nested item
    - Third level
      - Fourth level

* Item with an asterisk
* Another item

+ Item with a plus
+ Another item

### Ordered

1. First
2. Second
3. Third
   1. Nested ordered
   2. Another
      - Mixed with unordered
      - Items

### Starting number

7. Starts at seven
8. Eight
9. Nine
10. Ten (check the alignment of two-digit numbers)

1) Parenthesis delimiter
2) Second

### Loose list (paragraphs between items)

- First item, with extra spacing between items.

- Second item.

  It has a second paragraph inside the same item.

- Third item.

### List items with other blocks

1. Install the dependencies:

   ```bash
   sudo apt install gir1.2-webkit-6.0
   ```

2. A quote inside a list:

   > Quoted text in item two.

3. An indented code block inside a list:

       indented code in a list item

<a id="code"></a>

## Code

Inline: run `make check` before committing.

### Fenced code with syntax highlighting

```python
from dataclasses import dataclass


@dataclass
class Note:
    title: str
    tags: list[str]

    def matches(self, query: str) -> bool:
        """Case-insensitive title search."""
        return query.lower() in self.title.lower()


notes = [Note("Shopping", ["home"]), Note("Release notes", ["work"])]
print([n.title for n in notes if n.matches("notes")])  # ['Release notes']
```

```javascript
const debounce = (fn, ms) => {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
};
```

```bash
#!/usr/bin/env bash
set -euo pipefail
for f in *.md; do
    echo "Rendering ${f}..."
done
```

```rust
fn main() {
    let words = vec!["markdown", "viewer"];
    for (i, w) in words.iter().enumerate() {
        println!("{i}: {w}");
    }
}
```

```json
{
  "name": "mdview",
  "version": "0.1.0",
  "features": ["live reload", "syntax highlighting"],
  "stable": false
}
```

```diff
- old line that was removed
+ new line that was added
  unchanged context
```

```html
<!doctype html>
<html lang="en">
  <body><p class="note">Hello</p></body>
</html>
```

```css
body { max-width: 52rem; margin: 2rem auto; }
```

```sql
SELECT title, COUNT(*) AS n FROM notes WHERE tag = 'work' GROUP BY title;
```

### Fenced code without highlighting

No language:

```
plain text block, no highlighting
    indentation is kept
```

Unknown language:

```not-a-real-language
falls back to a plain block
```

Tilde fence:

~~~
fenced with tildes instead of backticks
~~~

A very long line, to check horizontal scrolling inside the block:

```
This line is deliberately long so that it does not fit in the page width and the code block has to scroll sideways instead of wrapping or overflowing.
```

### Indented code block

    four spaces of indentation
    make an indented code block

<a id="tables"></a>

## Tables

| Left aligned | Centered | Right aligned |
|:-------------|:--------:|--------------:|
| apple        | 1        | 0.50          |
| banana       | 12       | 12.25         |
| cherry       | 123      | 1,234.00      |

Formatting inside cells:

| Element         | Example                          |
|-----------------|----------------------------------|
| Emphasis        | *italic*, **bold**, ~~strike~~   |
| Code            | `make install`                   |
| Link            | [GNOME](https://www.gnome.org)   |
| Escaped pipe    | a \| b                           |
| Empty cell      |                                  |

A wide table, to check how it fits the page:

| Column 1 | Column 2 | Column 3 | Column 4 | Column 5 | Column 6 | Column 7 | Column 8 |
|----------|----------|----------|----------|----------|----------|----------|----------|
| value    | value    | value    | value    | value    | value    | value    | value    |

<a id="links"></a>

## Links

Click each of these to check where it goes.

| Link | Expected |
|------|----------|
| [Inline link](https://commonmark.org) | Opens in the browser |
| [Link with title](https://www.gnome.org "GNOME website") | Shows a tooltip, opens in the browser |
| [Reference link][commonmark] | Opens in the browser |
| [Collapsed reference][] | Opens in the browser |
| [Shortcut reference] | Opens in the browser |
| <https://example.com> | Autolink, opens in the browser |
| <mailto:someone@example.com> | Opens the mail app |
| <someone@example.com> | Email autolink, opens the mail app |
| [README.md](README.md) | Relative Markdown link, opens in mdview |
| [Back to top](#top) | Scrolls within this page |
| [Makefile](Makefile) | Local non-Markdown file, shown in its folder |
| [Custom scheme](steam://run/1) | Ignored, nothing happens |

[commonmark]: https://spec.commonmark.org "CommonMark Spec"
[Collapsed reference]: https://github.com/executablebooks/markdown-it-py
[Shortcut reference]: https://pygments.org

<a id="images"></a>

## Images

Inline image (an embedded PNG; markdown-it rejects SVG data URIs as unsafe):

![mdview logo](data:image/png;base64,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 "Embedded PNG image")

Reference-style image:

![mdview logo, again][logo]

Linked image (click opens the browser):

[![mdview logo, linked][logo]](https://commonmark.org)

Broken image (WebKit shows a placeholder box):

![This image does not exist](missing-image.png)

[logo]: data:image/png;base64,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

<a id="html"></a>

## Raw HTML

Inline HTML: <kbd>Ctrl</kbd>+<kbd>O</kbd> opens a file, H<sub>2</sub>O,
E = mc<sup>2</sup>, <mark>highlighted text</mark>, <abbr title="HyperText Markup Language">HTML</abbr>.

<details>
<summary>Click to expand a <code>&lt;details&gt;</code> block</summary>

Hidden content, with **Markdown** inside (it needs blank lines around it).

- one
- two

</details>

<div align="center">
  A centered <code>&lt;div&gt;</code> block.
</div>

<!-- This HTML comment must not appear in the rendered page. -->

<a id="security"></a>

## Security checks

Each line below tries something a document should not be able to do. If the
viewer is working, nothing happens: the page and the window title stay as they
are, and no text says "SCRIPT RAN".

<script>document.title = "SCRIPT RAN"; document.body.insertAdjacentText("afterbegin", "SCRIPT RAN (script tag) ");</script>

- Inline event handler: <img src="does-not-exist.png" alt="(broken image with onerror)" onerror="document.title='SCRIPT RAN'; this.alt='SCRIPT RAN (onerror)'">
- `javascript:` link: [click me](javascript:document.title='SCRIPT RAN') (markdown-it drops it as unsafe)
- Raw HTML `javascript:` link: <a href="javascript:document.title='SCRIPT RAN'">click me too</a>
- Form: <form action="https://example.com/collect"><button>Submit a form</button></form> (does nothing)
- Link opening a new window: <a href="https://example.com" target="_blank">target=_blank</a> (opens in the browser)
- Meta refresh, below. If it worked, this page would be replaced by example.com.

<meta http-equiv="refresh" content="1;url=https://example.com">

<a id="unsupported"></a>

## Unsupported syntax

mdview enables CommonMark plus tables and strikethrough only. These GitHub-style
extensions show up as plain text:

- [ ] Task list item (unchecked)
- [x] Task list item (checked)

A sentence with a footnote.[^1]

[^1]: The footnote text.

Bare URL without angle brackets: https://example.com (not turned into a link)

A long unbroken string, which should wrap instead of widening the page:
https://example.com/a/very/long/path/that/keeps/going/and/going/without/any/spaces/to/break/on/so/the/viewer/must/wrap/it/somewhere/sensible

Heading IDs: `[Headings](#headings)` above only works because this file adds
`<a id="...">` anchors by hand; headings get no automatic IDs.

Definition list
: is not supported either

[Back to top](#top)
