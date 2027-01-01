"""The project released by the front while its viewers are still shown."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from vtkmodules.vtkRenderingCore import vtkActor

from opengeodeweb_viewer.vtk_pipeline import ClippingPlanePreview

if TYPE_CHECKING:
    from vtkmodules.vtkCommonCore import vtkObject

    from opengeodeweb_viewer.viewer import Viewer
    from opengeodeweb_viewer.vtk_protocol import VtkView
    from tests.conftest import ServerMonitor

# What a person, or the front on its own, may still ask of a viewer about to be closed
LATE_CALLS: dict[str, dict[str, object]] = {
    "highlight": {"x": 100, "y": 100, "ids": [], "field_type": "CELL"},
    "picked_ids": {"x": 100, "y": 100, "ids": []},
    "pick_colormap": {"x": 100, "y": 100},
    "get_point_position": {"x": 100, "y": 100},
    "set_text_style": {
        "color": {"red": 255, "green": 0, "blue": 0},
        "font_family": "arial",
        "opacity": 1.0,
    },
    "grid_scale": {"visibility": True},
    "render": {},
    "update_camera": {
        "camera_options": {
            "focal_point": [0, 0, 0],
            "view_up": [0, 1, 0],
            "position": [0, 0, 10],
            "view_angle": 30.0,
            "clipping_range": [1, 100],
        }
    },
    "set_z_scaling": {"z_scale": 2.0},
    "reset_camera": {},
}
LATE_DATA_CALLS: dict[str, dict[str, object]] = {
    "highlight": {"x": 100, "y": 100, "field_type": "CELL"},
    "picked_ids": {"x": 100, "y": 100},
    "shrink": {"shrink_factor": 0.5},
}


def call_rpc(server: ServerMonitor, rpc: str, params: list[Any]) -> dict[str, Any]:
    server.call(rpc, params)
    return server.get_rpc_response(rpc)


def is_missing_data(response: dict[str, Any], data_id: str) -> bool:
    """The error names the data: with a closed database, or without its viewer, it would not."""
    error = str(response.get("error", ""))
    return data_id in error and "DatabaseNotInitialized" not in error


def add_previews(viewer: Viewer) -> None:
    """The previews of a clipping plane and of the points being created."""
    preview = ClippingPlanePreview(
        bounds=[0.0, 20.0, 0.0, 10.0, 0.0, 3.0], origin=[10, 5, 0], normal=[1, 0, 0], color=None
    )
    viewer.clipping_plane_previews.append(preview)
    viewer.preview_actor = vtkActor()
    for actor in (preview.actor, viewer.preview_actor):
        viewer.renderer.AddActor(actor)


def follow_data(view: VtkView, freed: list[str]) -> list[str]:
    """Names the VTK objects of the data and of the viewers, each added to freed once deleted."""
    followed: dict[str, vtkObject] = {}
    for data_id, pipeline in view.get_data_base().items():
        followed[f"{data_id} reader"] = pipeline.reader
        followed[f"{data_id} output"] = pipeline.reader.GetOutputDataObject(0)
    for viewer in view.get_viewers().values():
        for data_id, viewer_object in viewer.objects.items():
            name = f"{viewer.viewer_id} {data_id}"
            followed[f"{name} actor"] = viewer_object.actor
            followed[f"{name} mapper"] = viewer_object.mapper
            followed[f"{name} highlight"] = viewer_object.highlight.actor
            for draped_id, actor in viewer_object.drape_actors.items():
                followed[f"{name} on {draped_id}"] = actor
    for name, followed_object in followed.items():
        followed_object.AddObserver(
            "DeleteEvent", lambda _object, _event, name=name: freed.append(name)
        )
    return list(followed)


def prop_classes(viewer: Viewer) -> list[str]:
    props = viewer.renderer.GetViewProps()
    return [props.GetItemAsObject(i).GetClassName() for i in range(props.GetNumberOfItems())]
