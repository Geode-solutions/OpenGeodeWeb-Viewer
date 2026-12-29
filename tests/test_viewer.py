# Standard library imports
from unittest.mock import Mock

# Third party imports
import pytest
from vtkmodules.vtkCommonCore import vtkFloatArray, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkFiltersSources import vtkCubeSource
from vtkmodules.vtkRenderingCore import (
    VTK_SCALAR_MODE_USE_POINT_FIELD_DATA,
    vtkActor,
    vtkCellPicker,
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkWindowToImageFilter,
)
from vtkmodules.vtkWebCore import vtkWebApplication

# Local application imports
from opengeodeweb_viewer.image_delivery import ViewerImageDelivery
from opengeodeweb_viewer.viewer import Viewer, ViewerObject, detect_render_window_class
from opengeodeweb_viewer.viewer import viewer as viewer_module
from opengeodeweb_viewer.vtk_pipeline import BlockStyle
from opengeodeweb_viewer.vtk_protocol import VtkView, pick_under

# The position and intensity of the head, key, fill and back lights. light_kit.ts of
# OpenGeodeWeb-Front lights the light view with the same values: change them together
LIGHT_KIT = [
    ((0.0, 0.0, 1.0), 0.25),
    ((0.1116, 0.766, 0.633), 0.75),
    ((-0.0449, -0.9659, 0.2549), 0.25),
    ((0.9397, 0.0, -0.342), 0.2143),
    ((-0.9397, 0.0, -0.342), 0.2143),
]
WHITE = (0.9998, 0.9998, 0.9998)


def test_viewers_have_distinct_render_windows() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    a = Viewer.create("viewer_1", object_id_map)
    b = Viewer.create("viewer_2", object_id_map)
    assert a.render_window is not b.render_window
    assert a.view_id != b.view_id
    assert a.renderer.GetActiveCamera() is not b.renderer.GetActiveCamera()
    a.dispose()
    b.dispose()


def test_a_new_viewer_does_not_probe_the_render_window_backend_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(viewer_module, "_render_window_class", [])
    render_window_class = detect_render_window_class()
    # On Windows, the probe of the GPU window resets the OpenGL functions the viewers already use
    probe = Mock(side_effect=AssertionError("the render window backend is probed again"))
    monkeypatch.setattr(viewer_module, "vtkRenderWindow", probe)
    object_id_map = vtkWebApplication().GetObjectIdMap()
    first = Viewer.create("viewer_1", object_id_map)
    second = Viewer.create("viewer_2", object_id_map)
    assert type(first.render_window) is render_window_class
    assert type(second.render_window) is render_window_class
    first.dispose()
    second.dispose()


def test_dispose_removes_props() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    viewer = Viewer.create("viewer_1", object_id_map)
    viewer.renderer.AddActor(vtkActor())
    viewer.dispose()
    assert viewer.renderer.GetViewProps().GetNumberOfItems() == 0


def test_viewer_lights_the_scene_with_a_neutral_light_kit() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    viewer = Viewer.create("viewer_1", object_id_map)
    light_collection = viewer.renderer.GetLights()
    light_collection.InitTraversal()
    lights = []
    while (light := light_collection.GetNextItem()) is not None:
        lights.append(light)
    # They follow the camera that the front moves
    assert not any(light.LightTypeIsSceneLight() for light in lights)
    assert not any(light.GetPositional() for light in lights)
    kit_lights = [
        (light.GetPosition(), light.GetIntensity(), light.GetDiffuseColor()) for light in lights
    ]
    assert len(kit_lights) == len(LIGHT_KIT)
    for (position, intensity, color), (kit_position, kit_intensity) in zip(
        kit_lights, LIGHT_KIT, strict=True
    ):
        assert position == pytest.approx(kit_position, abs=1e-4)
        assert intensity == pytest.approx(kit_intensity, abs=1e-4)
        assert color == pytest.approx(WHITE, abs=1e-4)
    viewer.dispose()


def block_with_arrays(names: list[str]) -> vtkPolyData:
    block = vtkPolyData()
    for name in names:
        array = vtkFloatArray()
        array.SetName(name)
        block.GetPointData().AddArray(array)
    return block


def composite_viewer_object() -> ViewerObject:
    mapper = vtkCompositePolyDataMapper()
    mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
    return ViewerObject(mapper)


def test_viewers_colour_shared_block_by_their_own_array() -> None:
    block = block_with_arrays(["first", "second"])
    viewer_objects = {name: composite_viewer_object() for name in ("first", "second")}
    for name, viewer_object in viewer_objects.items():
        viewer_object.filters.block_data_sets = [block]
        viewer_object.block_styles[0] = BlockStyle(
            name=name,
            attribute_location="point",
            points=[],
            minimum=0.0,
            maximum=1.0,
            item=0,
            no_data_color=None,
        )
        viewer_object.update_block_colors(0)

    for name, viewer_object in viewer_objects.items():
        mapper = viewer_object.mapper
        assert isinstance(mapper, vtkCompositePolyDataMapper)
        attributes = mapper.GetCompositeDataDisplayAttributes()
        assert attributes.GetBlockArrayName(block) == name
        assert attributes.GetBlockScalarMode(block) == VTK_SCALAR_MODE_USE_POINT_FIELD_DATA
    assert block.GetPointData().GetScalars() is None


def test_viewers_colour_shared_mesh_by_their_own_array() -> None:
    mesh = block_with_arrays(["first", "second"])
    viewer_objects = {name: ViewerObject(vtkDataSetMapper()) for name in ("first", "second")}
    for name, viewer_object in viewer_objects.items():
        viewer_object.mapper.SetInputDataObject(mesh)
        viewer_object.color_by_array(name, 0, is_point=True)

    for name, viewer_object in viewer_objects.items():
        assert viewer_object.mapper.GetArrayName() == name
        assert viewer_object.mapper.GetScalarMode() == VTK_SCALAR_MODE_USE_POINT_FIELD_DATA
    assert mesh.GetPointData().GetScalars() is None


def textured_mesh(names: list[str]) -> vtkPolyData:
    mesh = vtkPolyData()
    points = vtkPoints()
    points.InsertNextPoint(0.0, 0.0, 0.0)
    mesh.SetPoints(points)
    vertices = vtkCellArray()
    vertices.InsertNextCell(1)
    vertices.InsertCellPoint(0)
    mesh.SetVerts(vertices)
    for name in names:
        array = vtkFloatArray()
        array.SetName(name)
        array.SetNumberOfComponents(2)
        array.InsertNextTuple2(0.0, 0.0)
        mesh.GetPointData().AddArray(array)
    return mesh


def test_viewers_map_their_texture_with_their_own_array() -> None:
    mesh = textured_mesh(["first", "second"])
    viewer_objects = {name: ViewerObject(vtkDataSetMapper()) for name in ("first", "second")}
    for name, viewer_object in viewer_objects.items():
        viewer_object.filters.filter.SetInputDataObject(mesh)
        viewer_object.set_texture_coordinates(name)

    for name, viewer_object in viewer_objects.items():
        viewer_object.mapper.GetInputAlgorithm().Update()
        mapped = viewer_object.mapper.GetInputAsDataSet()
        assert mapped.GetPointData().GetTCoords().GetName() == name
    assert mesh.GetPointData().GetTCoords() is None


def test_an_animation_holds_back_the_images_of_its_view_only() -> None:
    publisher = ViewerImageDelivery()
    publisher.trackingViews = {
        view_id: {"enabled": True, "originalSize": [1, 1], "mtime": 0, "quality": 100}
        for view_id in ("animated", "still")
    }
    publisher.viewsInAnimations.append("animated")
    publisher.stillRender = Mock(return_value={"image": "", "stale": False})  # type: ignore[method-assign]
    publisher.pushRender("animated")
    publisher.pushRender("still")
    publisher.stillRender.assert_called_once()
    assert publisher.stillRender.call_args.args[0]["view"] == "still"


def test_disposing_a_viewer_forgets_its_view_in_the_publisher() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    viewer = Viewer.create("viewer_1", object_id_map)
    publisher = ViewerImageDelivery()
    publisher.trackingViews[viewer.view_id] = {"enabled": True}
    view = VtkView()
    view.getSharedObject = Mock(return_value=publisher)  # type: ignore[method-assign]
    view.dispose_viewer(viewer)
    assert publisher.trackingViews == {}


def test_disposing_every_viewer_empties_the_viewers_and_the_publisher() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    viewers = {name: Viewer.create(name, object_id_map) for name in ("viewer_1", "viewer_2")}
    publisher = ViewerImageDelivery()
    publisher.trackingViews = {viewer.view_id: {"enabled": True} for viewer in viewers.values()}
    view = VtkView()
    view.getSharedObject = Mock(  # type: ignore[method-assign]
        side_effect=lambda name: viewers if name == "viewers" else publisher
    )
    view.dispose_viewers()
    assert viewers == {}
    assert publisher.trackingViews == {}


def test_a_filter_change_refits_the_grid_scale_of_its_viewer_once() -> None:
    view = VtkView()
    viewer = Mock(objects={"a": Mock(), "b": Mock()})
    view.get_vtk_pipeline = Mock()  # type: ignore[method-assign]
    view.update_viewer_filter = Mock()  # type: ignore[method-assign]
    view.mark_basemaps_dirty = Mock()  # type: ignore[method-assign]
    view.fit_grid_scale = Mock()  # type: ignore[method-assign]
    view.set_shrink(viewer, ["a", "b"], 0.5)
    assert view.update_viewer_filter.call_count == 2
    view.fit_grid_scale.assert_called_once_with(viewer)


def show_cube(z_scale: float) -> Viewer:
    """A cube drawn with the same height whatever the Z scaling."""
    viewer = Viewer.create("viewer_1", vtkWebApplication().GetObjectIdMap())
    cube = vtkCubeSource()
    cube.SetZLength(1 / z_scale)
    mapper = vtkDataSetMapper()
    mapper.SetInputConnection(cube.GetOutputPort())
    actor = vtkActor()
    actor.SetMapper(mapper)
    viewer.renderer.AddActor(actor)
    camera = viewer.renderer.GetActiveCamera()
    transform = vtkTransform()
    transform.Scale(1, 1, z_scale)
    camera.SetModelTransformMatrix(transform.GetMatrix())
    camera.SetFocalPoint(0, 0, 0)
    camera.SetPosition(1, -3, 3)
    camera.SetViewUp(0, 0, 1)
    camera.SetClippingRange(1, 10)
    viewer.render_window.SetSize(100, 100)
    viewer.render_window.Render()
    return viewer


def pixels_of_cube(z_scale: float) -> list[int]:
    viewer = show_cube(z_scale)
    window_to_image = vtkWindowToImageFilter()
    window_to_image.SetInput(viewer.render_window)
    window_to_image.ReadFrontBufferOff()
    window_to_image.Update()
    pixels = window_to_image.GetOutput().GetPointData().GetScalars()
    values = [int(pixels.GetTuple(index)[0]) for index in range(pixels.GetNumberOfTuples())]
    viewer.dispose()
    return values


def faces_of_cube(z_scale: float) -> list[int]:
    """The face picked under each pixel of a grid."""
    viewer = show_cube(z_scale)
    picker = vtkCellPicker()
    faces = []
    for x in range(5, 100, 10):
        for y in range(5, 100, 10):
            pick_under(picker, x, y, viewer.renderer)
            faces.append(picker.GetCellId())
    viewer.dispose()
    return faces


def test_the_z_scaling_does_not_change_the_light() -> None:
    plain = pixels_of_cube(1)
    scaled = pixels_of_cube(5)
    # The rounding of the vertices, on the pixels of the edges
    assert max(abs(a - b) for a, b in zip(plain, scaled, strict=True)) <= 2


def test_the_z_scaling_does_not_change_what_is_picked() -> None:
    faces = faces_of_cube(1)
    assert len(set(faces)) > 2
    assert faces_of_cube(5) == faces
