# Docs style guide

How the pages in `docs/` are written. Read it before you write or edit
one. It is for Claude and is not published.

When a manual edit is done on a page again, compare before and after, then update this file.

## Firm rules (seen in two or more edits)

### Cut what does not help the reader use the addon

Remove internal mechanics, side benefits and text about the docs themselves.
Do not reword them.

- Cut: "It reads what the bridge writes; it never talks to Plasticity itself."
- Cut: "After that the mesh carries everything this addon reads, and you can
  retop a file on a machine that has never seen Plasticity."
- Cut: "It is the reference for *why* the addon did what it did — which is what
  you need before changing a span, a corner threshold or a match and expecting
  a particular result."

### Do not justify how the addon behaves

Say what happens. Leave out why it was built that way, and how it resolves or
stores things. That belongs in `how-it-works/`. Link to it in one line.

- Before: "This page is the part you drive. For what happens underneath — the
  pool a side is allowed to see, the order the spans and the matches are
  resolved in — see..."
- After: "Explanation of the algorithm is in:" followed by the link.
- Cut: the note "Why not just copy the count".
- Cut: "It works because the **generator** each patch was built by is recorded
  at commit alongside its spans."

### Cut examples and reminders

If the sentence is clear without it, drop the example. Do not remind the reader
of something they can already do on any patch.

- Before: "This is useful for repeated parts, like screws."
- After: "This is useful for repeated parts."
- Cut: "like the rounded corners of a screw head"
- Cut: "You can still change the spans of any patch before you commit it."

### Put useful facts in their place

Say what the user must do, or what they will find in Blender.

- Added: "If you make edits to your model in Plasticity, you need to re-import
  it in Blender. This can be done using the "Refresh" button in the Plasticity
  Bridge plugin."
- Added: "Patches are committed using the original mesh name with the _Retop
  suffix -> `<Source>_Retop`"

### Condition first, then the action

- "If you make edits..., you need to..."
- "If a side refuses to match, even when manually selected, the most common
  issue is..."

### Give the benefit in one short sentence

- "This skips repeated span tweaking on the same elements."
- "This is useful when you want to apply the same density to different parts of
  a model."

### Use plain, literal words

No images, no storytelling.

- Before: "from the moment you hover a surface to the moment its quads land in
  `<Source>_Retop`"
- After: "from its creation to the commit step"

### Write short, complete sentences

- One fact per sentence, in the present tense.
- Do not join two ideas with a semicolon or a dash.
- Simple passive is fine: "This can be done using...", "Patches are committed
  using...".

## Tentative rules (seen in one edit)

- **Open a tool page with what the tool does.** The first sentence can start
  with the verb. "Remembers the last few patches you committed."
- **Do not describe in text what the video already shows.** Keep the steps when
  the reader needs a key or a button to follow them.
- **No heading for a single note.**
- **Avoid negative headings**, except when the section solves a problem. Then
  name the problem the user sees. "A side may only match the faces it actually
  borders" became "Missing matches on nearby patches".
- **Replace the theory of a problem with its fix.** Give the likely cause, what
  to do in Plasticity, then what to do in Blender.
- **Do not describe feedback the user sees on screen**, such as hover colours,
  outlines and tooltip text. Keep the colours that carry a status.
- **One gesture, one sentence.** "Ctrl+click again on the source patch to swap
  the U/V direction."
- **Put a short limit in a warning box.** "An n-gon has no spans to copy."
- **Name the exact button and where it is.** "the "Refresh" button in the
  Plasticity Bridge plugin".
- **Show a naming rule with its pattern.** Text first, then `<Source>_Retop`.

## Limits

- Untouched text is not proof of approval. Do not copy its style as a model.
- Fix typos in manually edited text, keep the wording, and say what you fixed.
- Apply these rules to the text you are asked to change. Do not rewrite other
  pages without being asked.
- Do not drop a step, a warning or a limit the user needs to make a page shorter.
