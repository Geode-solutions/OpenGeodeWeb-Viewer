from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from opengeodeweb_viewer.egl_device import EglDevice


def failing_enumeration() -> list[EglDevice]:
    msg = "libEGL.so.1: cannot open shared object file"
    raise OSError(msg)
