from typing import TYPE_CHECKING, Any
from unittest.mock import Mock

from vtkmodules.web import protocols as vtk_protocols

from opengeodeweb_viewer import image_delivery
from opengeodeweb_viewer.image_delivery import ViewerImageDelivery

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest


def push_two_stale_views(monkeypatch: pytest.MonkeyPatch, delivery_class: type) -> list[str]:
    callbacks: list[Callable[[], None]] = []

    def schedule(_delay: float, callback: Callable[[], None]) -> None:
        callbacks.append(callback)

    monkeypatch.setattr(image_delivery, "schedule_callback", schedule)
    monkeypatch.setattr(vtk_protocols, "schedule_callback", schedule)

    delivery: Any = delivery_class(decode=False)
    delivery.deltaStaleTimeBeforeRender = 0
    delivery.trackingViews = {
        view_id: {
            "enabled": True,
            "mtime": 0,
            "quality": 100,
            "originalSize": [10, 10],
            "ratio": 1,
        }
        for view_id in ("1", "3")
    }
    pushed: list[str] = []
    stale = {"1": True, "3": True}

    def still_render(options: dict[str, Any]) -> dict[str, Any]:
        view_id = options["view"]
        pushed.append(view_id)
        is_stale = stale[view_id]
        stale[view_id] = False
        return {"image": None, "stale": is_stale, "mtime": 1}

    delivery.stillRender = still_render
    delivery.pushRender("1")
    delivery.pushRender("3")
    while callbacks:
        callbacks.pop(0)()
    return pushed


def test_every_stale_view_is_pushed_again(monkeypatch: pytest.MonkeyPatch) -> None:
    pushed = push_two_stale_views(monkeypatch, ViewerImageDelivery)
    assert sorted(pushed) == ["1", "1", "3", "3"]


def test_base_publisher_drops_second_view(monkeypatch: pytest.MonkeyPatch) -> None:
    pushed = push_two_stale_views(monkeypatch, vtk_protocols.vtkWebPublishImageDelivery)
    assert pushed.count("3") == 1


def stale_delivery(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, list[Callable[[], None]]]:
    callbacks: list[Callable[[], None]] = []
    monkeypatch.setattr(image_delivery, "schedule_callback", lambda _d, cb: callbacks.append(cb))
    delivery: Any = ViewerImageDelivery(decode=False)
    delivery.trackingViews = {
        "1": {"enabled": True, "mtime": 0, "quality": 100, "originalSize": [10, 10], "ratio": 1}
    }
    delivery.stillRender = lambda _options: {"image": None, "stale": True, "mtime": 1}
    delivery.pushRender("1")
    return delivery, callbacks


def test_forgotten_view_leaves_no_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    delivery, _callbacks = stale_delivery(monkeypatch)
    delivery.viewsInAnimations.append("1")
    delivery.forget_view("1")
    assert delivery.trackingViews == {}
    assert delivery.last_stale_time == {}
    assert delivery.stale_handler_count == {}
    assert delivery.viewsInAnimations == []


def test_stale_callback_of_forgotten_view_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    delivery, callbacks = stale_delivery(monkeypatch)
    delivery.forget_view("1")
    delivery.stillRender = Mock(side_effect=AssertionError("a forgotten view is rendered"))
    callbacks.pop()()
    assert delivery.stale_handler_count == {}
