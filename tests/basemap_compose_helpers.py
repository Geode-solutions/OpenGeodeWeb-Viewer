from __future__ import annotations

import numpy as np

from opengeodeweb_viewer.rpc.mesh.schemas import MapState

SHAPE = (2, 2)


def color_image(color: tuple[int, int, int, int]) -> np.ndarray:
    return np.full((*SHAPE, 4), color, np.uint8)


def map_state(name: str, *, visible: bool = True, crop: bool = False) -> MapState:
    return MapState(crop=crop, map=name, opacity=1.0, visible=visible)
