# One patch, several surfaces

<kbd>Shift</kbd>+click, while adjusting a patch.

One Plasticity face is one patch.
In case the Retopology should produce a lower poly mesh, it can be useful to combine patches together.

## Adding surfaces

Click a surface to open it, as usual. That first surface is the reference
the patch grows from.

<kbd>Shift</kbd>+click another surface to add it to the open patch. The
preview updates straight away. <kbd>Shift</kbd>+click a surface of the patch
to drop it again.

Holding <kbd>Shift</kbd> shows what the click will do before you click. The
preview turns to wire, the patch's surfaces are tinted cyan, and the surface
under the cursor is lit up:

- lighter cyan: it will be added
- magenta: it will be added as a detail (see below)
- darker: it will be dropped
- red: it can't be taken, and the note by the cursor says why

A surface that doesn't touch the patch brings the few surfaces between them
with it. Clicking the top of a screw head also adds the wall under it.

There is no limit on how many surfaces a patch can cover. It stays a normal
patch: it chooses a generator from its own outline, takes spans, matches its
neighbours, and commits like any other.

<kbd>Esc</kbd> discards the patch and everything you added to it. Only a
commit keeps the added surfaces.

!!! warning "The patch has to stay in one piece"

    Every surface added must connect to the patch, directly or through a few
    surfaces in between. A surface that holds the patch together can't be
    dropped.

## Flattening small details

Some surfaces are too small to be worth following: a screw head, a
button, a shallow engraving. A normal map will carry them, so the patch
can pass over them as if they were not there.

Press <kbd>D</kbd> while picking to switch **Flatten Details** on. From then
on, <kbd>Shift</kbd>+click adds a surface as a detail, tinted magenta instead
of cyan. <kbd>D</kbd> again goes back to ordinary surfaces. The same toggle is
in the panel.

A detail is still part of the patch: its outline dissolves into the
surrounding surface like any other added surface. The difference is where the
grid lands. Instead of climbing onto the detail, it spans the rim where the
detail meets the rest of the patch, flat across it.

<kbd>Shift</kbd>+click a surface of the patch in the other mode to switch it between
detail and followed. <kbd>Shift</kbd>+click it in its own mode to take it out.

A flat plate with details on it counts as flat, so it can still be filled as
an n-gon (<kbd>N</kbd>).

!!! note "Across the rim, not along the surface"

    The detail is replaced by a flat cap stretched across its rim. On a curved
    surface that cap cuts slightly inside the curve, which is why this is
    meant for small details.

## Splitting it back

A patch covering several surfaces carries a **Split Into Surfaces** button in
the panel while it is open. Its surfaces become patches again.

Deleting it (<kbd>X</kbd> while re-editing it) takes it apart too. Its
retopology goes and its surfaces become patches of their own again, which is
what deleting a patch means everywhere else.

A patch that has been committed refuses to split, and says so. The retopology
names that patch, and those faces would be left pointing at something that no
longer exists. Delete the patch first
(<kbd>X</kbd> while re-editing it), then split.

!!! note "No data is modified"

    The Plasticity model stays untouched in case the grouping was a mistake,
    you can always go back to the original surfaces.


!!! warning "Issues when refreshing the mesh"

    Re-exporting the mesh breaks the grouping so you will need to rebuild it.
