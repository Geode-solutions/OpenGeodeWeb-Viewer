RGB_MAX = 255


def rgb(red: int, green: int, blue: int) -> tuple[float, float, float]:
    """A color from its 0-255 channels, as VTK takes it."""
    return (red / RGB_MAX, green / RGB_MAX, blue / RGB_MAX)
