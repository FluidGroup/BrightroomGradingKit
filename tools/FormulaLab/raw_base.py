"""Optional RAW base study. Input is the configured decoder's linear P3 output."""

from functools import lru_cache

import numpy as np

from common import chord, coefficients, p3, romm
from scene import Scene


def lightness(ev, model):
    """Reuse the normalized rational-quadratic basis from the color pass."""
    left, right = model["domain"]
    return 100.0 * Scene(model)((np.asarray(ev) - left) / (right - left))


@lru_cache
def models():
    return coefficients("raw")


def develop(scene, ev, *, apple_embedded):
    """A scalar EV or a co-registered field may include the local light adjustment."""
    if not np.isfinite(scene).all() or not np.isfinite(ev).all():
        raise ValueError("The scene and exposure must be finite")
    model = models()["apple" if apple_embedded else "default"]

    def display(x):
        lstar = lightness(np.log2(np.maximum(x, 1e-20)) + ev, model)
        return np.where(lstar > 8, ((lstar + 16) / 116) ** 3, lstar / 903.296296)

    return p3(chord(romm(scene), display, inset=False))
