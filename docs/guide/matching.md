# Matching a neighbour

To speed up the process of retopologizing, matching happens to conform to the
committed neighbour's spans by using the same span count and welding the vertices.

This works for both spans and N-gons.
For N-gons it will put vertices following the boundary.

Explanation of the algorithm is in:
[How it works: matching a neighbour](../how-it-works/matching.md).

<video autoplay loop muted playsinline poster="../../assets/img/matching-crack.jpg">
  <source src="../../assets/video/matching-crack.webm" type="video/webm">
</video>

**Match Committed Neighbours** is on by default and applies to *every*
generator.


## Pointing at a side

Press <kbd>M</kbd> to toggle the side highlight. Every side of the patch is drawn on the
surface:

Color of the edges shows the **status** of the side:

| | |
|---|---|
| <span class="side-swatch" style="background:#3ddc84"></span> **Green** | matched: the preview is reproducing the neighbour's vertices |
| <span class="side-swatch" style="background:#e6473d"></span> **Red** | there **is** a committed patch across this side and it is not being matched |
| <span class="side-swatch" style="background:#8a8a8a"></span> **Grey** | nothing committed across it yet: normal, nothing to fix |

**Click a side** to match it to the committed neighbour across it. **Click a
matched side again** to turn the match off.

The overlay also draws **which vertices the match will take** using green dots.

<video autoplay loop muted playsinline poster="../../assets/img/matching-side-colours.jpg">
  <source src="../../assets/video/matching-side-colours.webm" type="video/webm">
</video>

## Missing matches on nearby patches

If a side refuses to match, even when manually selected,
the most common issue is Plasticity topology hiding a very thin surface that is the actual neighbour of the picked surface.
You need to rebuild the topology in Plasticity, by dissolving edges when possible, or deleting the surface and rebuilding it using the patch or loft tool.
Afterward, refresh the meshes in Blender, and the matching should work.

## A grid cannot honour two counts in one direction

A quad grid has one span per *direction*. Two sides wanting different counts
along the same axis cannot both be honoured, so:

1. a manual **match** beats an automatic match;
2. then the **denser** one wins;
3. only the winner's vertices are substituted.

The panel reports how many sides were outvoted.


## Changing a span releases a match

Changing the span can break the match between two sides and will be shown in
red.

## Copying a patch's density

You can copy a patch's density to another patch even if they are not adjacent.
This is useful when you want to apply the same density to different parts of a model.

<kbd>Ctrl</kbd>+**click** on a committed retopology while adjusting the current patch,
and it will copy the U/V density to the other patch.
<kbd>Ctrl</kbd>+**click** again on the source patch to swap the U/V direction.

The copy only works between two patches of the same type, such as Quad to Quad.

!!! warning "N-gons"

    An n-gon has no spans to copy.

## After the commit: cracked borders

**Cracked borders** allow you to visualise non-manifold geometry. Any CAD edge with a
committed patch on both sides that the retopology failed to close is dashed in
red.

<video autoplay loop muted playsinline poster="../../assets/img/cracked-borders.jpg">
  <source src="../../assets/video/cracked-borders.webm" type="video/webm">
</video>

## Reasons

Every refusal carries a reason, shown in the click warning, in the tooltip by the
cursor, and in the panel. The common ones:

| Reason | What it means |
|---|---|
| *no committed neighbour* | the face across this side has not been retopped yet |
| *one point only* | this side is shorter than the neighbour's vertex spacing, so there is nothing to follow |
| *does not cover the side* | the neighbour touches only part of it — matching a count there **is** the half-cell offset |
| *outvoted* | another side won the span this one drives |
