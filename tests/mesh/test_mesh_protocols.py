from typing import TYPE_CHECKING

import pytest
from vtkmodules.vtkFiltersGeometry import vtkGeometryFilter
from vtkmodules.vtkFiltersSources import vtkPlaneSource
from vtkmodules.vtkRenderingAnnotation import vtkCubeAxesActor
from vtkmodules.vtkRenderingCore import (
    vtkRenderer,
)
from vtkmodules.vtkWebCore import vtkWebApplication

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import (
    VtkMeshView,
    check_source_folder,
)
from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
from opengeodeweb_viewer.viewer import Viewer
from opengeodeweb_viewer.vtk_pipeline import ViewerData
from opengeodeweb_viewer.vtk_protocol import VtkView, basemap_clipping_filter
from tests.mesh.mesh_helpers import apply_basemap, cube_actor, show, view_with_basemap

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
mesh_id = "12345678901234567890123456789012"


def test_register_mesh(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    dataset_factory(data_id=mesh_id, viewable_file="hat.vtp", viewer_elements_type="polygons")

    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "hat.vtp"}],
    )
    server.add_to_viewer(mesh_id)
    assert server.compare_image("mesh/register.jpeg")


def test_deregister_mesh(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["deregister"]["rpc"],
        [{"id": mesh_id}],
    )

    assert server.compare_image("mesh/deregister.jpeg")


def test_visibility(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": False}],
    )
    assert server.compare_image("mesh/visibility.jpeg")


def test_color(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "color": {"red": 50, "green": 2, "blue": 250, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("mesh/color.jpeg")


def test_apply_textures(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_register_mesh(server, dataset_factory)
    dataset_factory(
        data_id="00000000000000000000000987654321",
        viewable_file="hat_lambert2SG.vti",
        viewer_elements_type="polygons",
    )

    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["apply_textures"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "textures": [
                    {
                        "texture_name": "lambert2SG",
                        "id": "00000000000000000000000987654321",
                    }
                ],
            }
        ],
    )
    assert server.compare_image("mesh/apply_textures.jpeg")


def test_apply_basemap(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    apply_basemap(server, dataset_factory)
    assert server.compare_image("mesh/apply_basemap.jpeg")


def test_a_base_map_shows_in_every_viewer(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    server.create_data_viewer("viewer_2")
    apply_basemap(server, dataset_factory, add_to_viewer=False)
    # A viewer created afterwards shows it too
    server.create_data_viewer("viewer_3")
    for viewer_id in ("viewer_1", "viewer_2", "viewer_3"):
        assert server.compare_image("mesh/apply_basemap.jpeg", viewer_id)


def test_basemap_layers(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    basemap_id = apply_basemap(server, dataset_factory)
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["basemap_layers"]["rpc"],
        [
            {
                "id": basemap_id,
                "layers": [{"map": "satellite", "visible": True, "opacity": 0.5, "crop": False}],
            }
        ],
    )
    assert server.compare_image("mesh/basemap_layers.jpeg")


def test_basemap_drape(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    basemap_id = apply_basemap(server, dataset_factory)
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["basemap_drape"]["rpc"],
        [{"id": basemap_id, "data_ids": []}],
    )
    # Nothing to drape: the flat map stays
    assert server.compare_image("mesh/apply_basemap.jpeg")


@pytest.mark.parametrize("name", ["", ".", "..", "../other", "a/b", "a\\b", "/etc"])
def test_source_folder_must_be_a_plain_name(name: str) -> None:
    with pytest.raises(ValueError, match="basemap source"):
        check_source_folder(name)


def test_grid_scale_ignores_the_basemap() -> None:
    renderer = vtkRenderer()
    data = cube_actor((0, 10, 0, 10, -5, 0))
    basemap = cube_actor((-100, 100, -100, 100, 0, 0))
    renderer.AddActor(data)
    renderer.AddActor(basemap)
    grid_scale = vtkCubeAxesActor()
    VtkView.fit_grid_scale_to_visible_props(grid_scale, renderer, {basemap})
    assert list(grid_scale.GetBounds()) == pytest.approx([0, 10, 0, 10, -5, 0])


def test_basemap_clipping_keeps_texture_coordinates() -> None:
    plane = vtkPlaneSource()
    plane.SetOrigin(0, 0, 0)
    plane.SetPoint1(10, 0, 0)
    plane.SetPoint2(0, 10, 0)
    plane.Update()
    basemap = plane.GetOutput()
    # Keep x <= 4: the cut is exact, not along the coarse basemap cells
    clip = basemap_clipping_filter([Plane(normal=[1, 0, 0], origin=[4, 0, 0])])
    clip.SetInputData(basemap)
    geometry = vtkGeometryFilter()
    geometry.SetInputConnection(clip.GetOutputPort())
    geometry.Update()
    output = geometry.GetOutput()
    assert output.GetBounds()[1] == pytest.approx(4)
    assert output.GetPointData().GetTCoords() is not None


def test_basemap_follows_the_clipping_of_its_draped_data() -> None:
    view, viewer = view_with_basemap()
    basemap_filters = viewer.objects["basemap"].filters
    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[1, 0, 0], origin=[4, 0, 0])])
    assert basemap_filters.clipping_filter is not None
    # Unclipping data the basemap does not lie over leaves it cut
    view.set_clipping_planes(viewer, ["other"], [])
    assert basemap_filters.clipping_filter is not None
    view.set_clipping_planes(viewer, ["data"], [])
    assert basemap_filters.clipping_filter is None


def test_basemap_follows_the_clipping_of_its_viewer_only() -> None:
    view, viewer = view_with_basemap()
    other_viewer = Viewer.create("viewer_2", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_2"] = other_viewer
    show(view, other_viewer, "data")
    show(view, other_viewer, "basemap")
    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[1, 0, 0], origin=[4, 0, 0])])
    assert viewer.objects["basemap"].filters.clipping_filter is not None
    assert other_viewer.objects["data"].filters.clipping_filter is None
    assert other_viewer.objects["basemap"].filters.clipping_filter is None


def test_basemap_drape_dirty_only_for_its_draped_data() -> None:
    view, viewer = view_with_basemap()
    view.set_shrink(viewer, ["other"], 0.5)
    assert not viewer.basemaps_dirty
    view.set_shrink(viewer, ["data"], 0.5)
    assert viewer.basemaps_dirty


def test_hiding_or_removing_data_dirties_the_basemaps_of_its_viewer_only() -> None:
    view, viewer = view_with_basemap()
    other_viewer = Viewer.create("viewer_2", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_2"] = other_viewer
    show(view, other_viewer, "data")
    show(view, other_viewer, "basemap")

    view.set_visibility("viewer_1", "data", visibility=False)
    assert viewer.basemaps_dirty
    assert not other_viewer.basemaps_dirty

    viewer.basemaps_dirty = False
    view.remove_object(viewer, "data")
    assert viewer.basemaps_dirty
    assert not other_viewer.basemaps_dirty


def test_filters_stay_in_their_viewer() -> None:
    view, viewer = view_with_basemap()
    other_viewer = Viewer.create("viewer_2", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_2"] = other_viewer
    show(view, other_viewer, "data")
    unfiltered_bounds = other_viewer.objects["data"].filters.filter.GetOutput().GetBounds()
    cells = other_viewer.objects["data"].filters.filter.GetOutput().GetNumberOfCells()

    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[1, 0, 0], origin=[4, 0, 0])])
    view.set_shrink(viewer, ["data"], 0.5)

    clipped = viewer.objects["data"].filters.filter.GetOutput()
    assert clipped.GetBounds()[1] < unfiltered_bounds[1]
    other = other_viewer.objects["data"].filters.filter.GetOutput()
    assert other.GetBounds() == unfiltered_bounds
    assert other.GetNumberOfCells() == cells
    assert not other_viewer.basemaps_dirty
    assert other_viewer.objects["data"].filters.shrink_filter is None
    assert other_viewer.objects["data"].filters.clipping_planes == []


def test_viewers_share_the_extracted_surface_until_they_filter_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view, viewer = view_with_basemap()
    monkeypatch.setattr(
        view,
        "get_viewer_data",
        lambda data_id: ViewerData(data_id, "basemap.vtp", "mesh", "polygons"),
    )
    other_viewer = Viewer.create("viewer_2", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_2"] = other_viewer
    view.remove_object(viewer, "data")
    for shown_in in (viewer, other_viewer):
        view.add_object(shown_in, "data")
    shared = view.get_vtk_pipeline("data").filter
    viewer_object = viewer.objects["data"]
    other_object = other_viewer.objects["data"]
    assert viewer_object.filters.filter is shared
    assert other_object.filters.filter is shared
    bounds = viewer_object.actor.GetBounds()

    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[1, 0, 0], origin=[4, 0, 0])])
    assert viewer_object.filters.filter is not shared
    assert other_object.filters.filter is shared
    assert viewer_object.actor.GetBounds() != bounds
    assert other_object.actor.GetBounds() == bounds

    view.set_clipping_planes(viewer, ["data"], [])
    assert viewer_object.filters.filter is shared
    assert viewer_object.actor.GetBounds() == bounds
