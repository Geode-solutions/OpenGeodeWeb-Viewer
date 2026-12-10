from opengeodeweb_viewer.colors import RGB_MAX, Rgb


def rgb(red: int, green: int, blue: int) -> Rgb:
    """A color from its 0-255 channels, as VTK takes it."""
    return (red / RGB_MAX, green / RGB_MAX, blue / RGB_MAX)
