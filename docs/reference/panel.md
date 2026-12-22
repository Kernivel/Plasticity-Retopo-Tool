# The N-panel

`View3D > N-panel > Retop`.

The top block is always there: session state, the active patch, the generator
that ran, warnings. Below it is a row of five tabs, the most used first:
**Patch**, **Display**, **Output**, **Bridge** and **Settings**.

<!-- media: screenshot of the panel with a patch open, all five tab icons
     visible. 2x scale, cropped to the panel. -->

Distances are shown in the scene's own units (`Scene > Units`). Type `2mm` or
`0.1in` in any distance field and Blender converts it.

## The active patch

While a patch is open, its controls sit in the top block, above the tabs, so
switching tabs never hides them.

| Setting | Default | |
|---|---|---|
| **Span U / V / Span** | 4 | The live density of the open patch |
| **Reproject** | on | Snap interior grid vertices onto the CAD surface |
| **Relax** | 8 | Passes that even out the interior cells. The boundary never moves. Needs Reproject |
| **N-gon** | off | Fill the patch with [one n-gon](../guide/ngon.md). Greyed out on a face that is not flat, and the button says why |

## Patch

How a new patch is cut and filled. Three sections: **Patch Settings**,
**Neighbour Matching** and **N-gon Mode**.

| Setting | Default | |
|---|---|---|
| **Resolution** | Mid | Scales the span count a new patch starts at: Very Low ¼ · Low ½ · Mid 1 · High 2 · Extreme 4. Only the starting point: a neighbour's span still wins |
| **Corners (Grid)** | Angle | *Developer Mode only.* How a boundary is split into sides for the span generators. See [How it works](../how-it-works/generators.md#corners-then-sides) |
| **Corners (N-gon)** | Both | *Developer Mode only.* The same question for [n-gon mode](../guide/ngon.md) |
| **Corner Angle Threshold** | 135° | Boundary turns sharper than this are corners |
| **Small Side Tolerance** | 0 | Merge a side shorter than this into the next one, so a tessellation sliver does not cost a whole extra side. 0 = never |
| **Boundary Weld Distance** | 0.1 mm | How close two boundary points must be to weld. Only boundary-flagged vertices are considered |
| **Match Committed Neighbours** | on | Apply [side matching](../guide/matching.md) automatically |
| **Match Margin** | 2% | Extra reach for a side you *pointed at*. Automatic matching never uses it |
| **Reuse Recent Spans** | on | Start a new patch with the spans of a similar recent one. See [patch caching](../guide/patch-caching.md) |
| **Start Patches as N-gons** | off | Open every new patch in n-gon mode |
| **N-gon Detail Angle** | 20° | Turn accumulated between kept boundary vertices |
| **N-gon Flatness Tolerance** | 5° | How far from flat a patch may be and still take an n-gon |
| **Vertex Dots / Size** | on, 11 | A dot on every boundary vertex of the n-gon being adjusted |

## Display

How the preview, the result and the CAD overlays look.

**Appearance** opens with a palette: one small swatch per colour (Preview,
Result, CAD Edges, Surface Flow, Cracks). Click a swatch to open Blender's
colour picker. The Preview and Result swatches carry their own alpha.

| Setting | Default | |
|---|---|---|
| **Preview** | orange, alpha 0.33 | |
| **Result** | blue, alpha 1.0 | |
| **Surface Offset** | 1.00 | How far the result is pushed off the CAD surface, as a share of the model's size. 1 is 0.1% of its diagonal, 0 turns it off. The same value drags the same on any model. The distance it gives is shown beside it. The preview sits a little higher, so a hovered patch never hides under a committed neighbour |
| **Draw Retopo In Front** | on | <kbd>V</kbd>. Turn it **off** to check the retopology sits on the surface rather than floating off it |
| **Show Wireframe / Opacity** | on, 0.5 | Scoped to in-session result meshes. Blender has no per-object wireframe opacity, so the opacity applies to every 3D viewport |
| **Show All Retopo / Alpha** | on, 0.25 | Draw other objects' retopology too, dimmed |

**Plasticity Structure** holds the [CAD structure](../guide/cad-structure.md)
overlays: **Show CAD Edges** and their width, **Show CAD Vertices**, **Show
Surface Flow** and its density, **Show Cracked Borders**, **Draw Through the
Mesh**, and whether they cover the whole object or the active patch.

## Output

The committed mesh: symmetry, shading, collections.

| Setting | Default | |
|---|---|---|
| **Mirror axes** | none | Which of X/Y/Z the [Mirror modifier](../guide/symmetry.md) uses. Stored on the modifier, not the scene |
| **Clip at the Plane** | on | |
| **Mirror Merge Distance** | 1 mm | |
| **Apply Mirror** | | Bakes it, keeping re-editing safe |
| **Shade Smooth** | on | |
| **Sharp Edge Angle** | 30° | An edge is creased only when its two faces belong to **different patches** *and* their normals differ by more than this. One patch is one CAD surface, so an angle-only rule would crease a curved patch's own interior |
| **Mirror Inbox Collections** | on | File `<Object>_Retop` under a `Retop` tree mirroring the bridge's Inbox hierarchy |
| **Re-read Patches** | | For faces made outside the addon, by an applied modifier or a duplicate |
| **Relink Retopologies** | | Rename every `<Object>_Retop` after the Plasticity object it belongs to. This is done automatically after a Refresh |
| **Copy / Paste** | | [Copy the retopology](../guide/patch-copy.md) of an object onto others with the same shape |

Shading is re-applied after **every** commit and every delete, not just the
first. Sharpness is a property of the border *between* patches, so a new
neighbour changes the shading of an edge that already existed.

Edges you mark or clear sharp yourself are kept. Re-shading only changes the
edges you have not touched. **Reset Hand-Set Sharp Edges** forgets your
changes, so every crease follows the angle again.

## Bridge

The Plasticity bridge's own panel, drawn here so **Refresh** is at hand
without leaving the Retop tab. These are the bridge's own rows, not a copy.

A note appears when the installed bridge is newer than the version Retop was
tested with. It only informs: nothing is blocked. If the bridge is not
installed, the tab says so and links to it.

## Settings

The rarely changed settings, and the addon itself.

| Setting | Default | |
|---|---|---|
| **Edit Keybinds…** | | Opens the addon preferences page, where Blender's own keymap rows edit every binding. The [keymap page](keymap.md#not-remappable) lists what is not remappable |
| **Hint Size** | 1.0 | Size of the keybind hints at the bottom of the viewport. They are drawn in pixels, so they shrink on a 4K screen and crowd a small one |
| **Keep Retopo in Isolate** | on | <kbd>/</kbd> pulls the preview and the result in. Off makes <kbd>/</kbd> behave like stock Blender |
| **Hover Hold Depth** | 0 | Keeps the hovered surface when another one lies this close in front. Raise it only if the hover flickers between stacked surfaces. 0 = automatic |
| **Pick Range** | 0 | Ignores surfaces farther than this from the view. 0 = no limit |

The hand-edit setup (Auto Merge, snapping, In Front) is shown in the session
block while you [hand-edit](../guide/hand-editing.md), where it applies.

The tab ends with the version and build string. With **Developer Mode** on,
the same string also sits at the top of the panel, with **Reload Addon Only**
and the **Patch Data** display, which writes each patch's face id and group
range over its surface.

Developer Mode lives in the addon's own preferences
(`Preferences > Add-ons > Plasticity Retop`) and is off by default. Installed
from a release zip there is nothing to reload against: one copy of the code,
replaced when you install the next zip. The rest of this section is the
development loop.

!!! danger "Read the red line first"

    The panel compares the constants Python holds **in memory** against what
    `version.py` reads **on disk**, and says so in red when they differ. That is
    the "I deployed and nothing changed" state, and its tracebacks cite line
    numbers that do not match the file you are reading. Diagnose it before
    anything else.

Use **Reload Addon Only** rather than Blender's global *Reload Scripts*. The
latter can quietly half-fail when another installed addon errors during its own
reload.

## Warnings you may see

| | |
|---|---|
| *Corners look uniform* | Every boundary vertex bends the same and every one is flagged — a coarsely tessellated circle and a real octagon are the same polyline. Raise the corner threshold |
| *N-gon: not a flat face* | On the greyed-out N-gon button. The patch is a bevel or a fillet: one face would be a flat lid over it |
| *N boundary loops* | More than two. A flat face is filled as an [n-gon](../guide/ngon.md) so its holes survive; one that is not flat gets its outer boundary alone, and the warning names the reason |
| *N matches outvoted* | Two sides wanted different counts along the same span. See [matching](../guide/matching.md#a-grid-cannot-honour-two-counts-in-one-direction) |
| *Retopology with no source object* | The CAD object is hidden or deleted in Plasticity. The retopology is linked again when a Refresh brings the object back |
| *Session active with no modal* | A reload or a crash left the state set. The panel offers a reset |
