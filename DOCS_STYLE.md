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
- **Give the benefit in one short sentence.** "This skips repeated span tweaking
  on the same elements."
- **Do not describe in text what the video already shows.** Keep the steps when
  the reader needs a key or a button to follow them.
- **No heading for a single note.**
- **Avoid negative headings.**
- **Condition first, then the action.** "If you make edits..., you need to...".
- **Name the exact button and where it is.** "the "Refresh" button in the
  Plasticity Bridge plugin".
- **Show a naming rule with its pattern.** Text first, then `<Source>_Retop`.

## Limits

- Untouched text is not proof of approval. Do not copy its style as a model.
- Fix typos in manually edited text, keep the wording, and say what you fixed.
- Apply these rules to the text you are asked to change. Do not rewrite other
  pages without being asked.
- Do not drop a step, a warning or a limit the user needs to make a page shorter.
