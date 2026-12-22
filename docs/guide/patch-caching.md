# Patch caching

Remembers the last few patches you committed. When you pick a surface
similar to one of them, the new patch will match the spans used before.

This skips repeated span tweaking on the same elements.

<video autoplay loop muted playsinline poster="../../assets/img/patch-caching.jpg">
  <source src="../../assets/video/patch-caching.webm" type="video/webm">
</video>

To turn patch caching off, uncheck **Reuse Recent Spans** in the **Patch** tab,
under **Neighbour Matching**.
