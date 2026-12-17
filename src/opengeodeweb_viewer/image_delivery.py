# Standard library imports
import base64
import time
from typing import Any, override

# Third party imports
from vtkmodules.web import protocols as vtk_protocols
from wslink import schedule_callback  # type: ignore[import-untyped]


class ViewerImageDelivery(vtk_protocols.vtkWebPublishImageDelivery):
    """Image publisher tracking the stale state of each view independently.

    The base class keeps a single stale timestamp and a single re-push slot for
    all views: when two viewers render back to back, only the first one gets its
    final image.
    """

    def __init__(self, decode: bool = True) -> None:  # noqa: FBT001, FBT002 vtkWeb API
        super().__init__(decode=decode)  # type: ignore[no-untyped-call]
        self.last_stale_time: dict[str, float] = {}
        self.stale_handler_count: dict[str, int] = {}

    def forget_view(self, vId: str) -> None:  # noqa: N803 vtkWeb API
        """Drop everything tracked for a view: its render window is gone, a callback that is
        still scheduled for it must not push a freed view.
        """
        self.trackingViews.pop(vId, None)
        self.last_stale_time.pop(vId, None)
        self.stale_handler_count.pop(vId, None)
        if vId in self.viewsInAnimations:
            self.viewsInAnimations.remove(vId)

    @override
    def pushRender(
        self,
        vId: str,
        ignoreAnimation: bool = False,
    ) -> None:
        if vId not in self.trackingViews or not self.trackingViews[vId]["enabled"]:
            return
        # An animation pushes the images of its own view: the other viewers keep theirs
        if not ignoreAnimation and vId in self.viewsInAnimations:
            return

        tracking = self.trackingViews[vId]
        if "originalSize" not in tracking:
            tracking["originalSize"] = list(self.getView(vId).GetSize())  # type: ignore[no-untyped-call]
        if "ratio" not in tracking:
            tracking["ratio"] = 1
        size = [int(s * tracking["ratio"]) for s in tracking["originalSize"]]

        reply: dict[str, Any] = self.stillRender(  # type: ignore[no-untyped-call]
            {"view": vId, "mtime": tracking["mtime"], "quality": tracking["quality"], "size": size}
        )
        if reply["image"]:
            if self.decode:
                reply["image"] = base64.standard_b64decode(reply["image"])
            reply["image"] = self.addAttachment(reply["image"])
            reply["format"] = "jpeg"
            tracking["mtime"] = reply["mtime"]
            reply["id"] = vId
            self.publish("viewport.image.push.subscription", reply)
        if reply["stale"]:
            self.last_stale_time[vId] = time.time()
            if self.stale_handler_count.get(vId, 0) == 0:
                self.stale_handler_count[vId] = 1
                schedule_callback(
                    self.deltaStaleTimeBeforeRender, lambda: self.renderStaleImage(vId)
                )
        else:
            self.last_stale_time[vId] = 0

    @override
    def renderStaleImage(self, vId: str) -> None:
        if vId not in self.trackingViews:
            return
        self.stale_handler_count[vId] = self.stale_handler_count.get(vId, 0) - 1
        last_stale_time = self.last_stale_time.get(vId, 0)
        if last_stale_time == 0:
            return
        delta = time.time() - last_stale_time
        if delta >= self.deltaStaleTimeBeforeRender:
            self.pushRender(vId)
        else:
            self.stale_handler_count[vId] += 1
            schedule_callback(
                self.deltaStaleTimeBeforeRender - delta + 0.001,
                lambda: self.renderStaleImage(vId),
            )
