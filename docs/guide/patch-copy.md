# Patch copy

You can copy the retopology of an object onto other objects with the same shape.
This is useful for repeated parts.

1. In a retop session, click the object you already retopologized and press
   <kbd>Ctrl</kbd> + <kbd>C</kbd>.
2. Press <kbd>Esc</kbd> to leave the object.
3. Click the other object and press <kbd>Ctrl</kbd> + <kbd>V</kbd>.

<video autoplay loop muted playsinline poster="../../assets/img/patch-copy.jpg">
  <source src="../../assets/video/patch-copy.webm" type="video/webm">
</video>

The two objects can have a different position, rotation and scale. If several
objects are selected, the retopology is pasted onto all of them.

The **Copy** and **Paste** buttons in the **Output** tab do the same thing.

!!! warning "Limits"

    - Pasting replaces the patches already on the target object.
    - If the shapes are too different, the paste is refused.
    - Mirrored objects are not supported.
