# Standard library imports

# Third party imports
from vtkmodules.vtkCommonCore import vtkFloatArray
from vtkmodules.vtkCommonDataModel import vtkPolyData
from vtkmodules.vtkCommonExecutionModel import vtkTrivialProducer
from vtkmodules.vtkRenderingCore import (
    VTK_SCALAR_MODE_USE_POINT_FIELD_DATA,
    vtkActor,
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
)
from vtkmodules.vtkWebCore import vtkWebApplication

# Local application imports
from opengeodeweb_viewer.scene import Scene, SceneObject
from opengeodeweb_viewer.vtk_pipeline import BlockStyle, VtkPipeline


def test_scenes_have_distinct_render_windows() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    a = Scene.create("scene_1", object_id_map)
    b = Scene.create("scene_2", object_id_map)
    assert a.render_window is not b.render_window
    assert a.view_id != b.view_id
    assert a.renderer.GetActiveCamera() is not b.renderer.GetActiveCamera()
    a.dispose()
    b.dispose()


def test_dispose_removes_props() -> None:
    object_id_map = vtkWebApplication().GetObjectIdMap()
    scene = Scene.create("scene_1", object_id_map)
    scene.renderer.AddActor(vtkActor())
    scene.dispose()
    assert scene.renderer.GetViewProps().GetNumberOfItems() == 0


def block_with_arrays(names: list[str]) -> vtkPolyData:
    block = vtkPolyData()
    for name in names:
        array = vtkFloatArray()
        array.SetName(name)
        block.GetPointData().AddArray(array)
    return block


def composite_scene_object() -> SceneObject:
    mapper = vtkCompositePolyDataMapper()
    mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
    return SceneObject(mapper)


def test_scenes_colour_shared_block_by_their_own_array() -> None:
    block = block_with_arrays(["first", "second"])
    pipeline = VtkPipeline(vtkTrivialProducer())  # type: ignore[arg-type]
    pipeline.block_data_sets = [block]
    scene_objects = {name: composite_scene_object() for name in ("first", "second")}
    for name, scene_object in scene_objects.items():
        scene_object.block_styles[0] = BlockStyle(
            name=name,
            attribute_location="point",
            points=[],
            minimum=0.0,
            maximum=1.0,
            item=0,
            no_data_color=None,
        )
        scene_object.update_block_colors(pipeline, 0)

    for name, scene_object in scene_objects.items():
        mapper = scene_object.mapper
        assert isinstance(mapper, vtkCompositePolyDataMapper)
        attributes = mapper.GetCompositeDataDisplayAttributes()
        assert attributes.GetBlockArrayName(block) == name
        assert attributes.GetBlockScalarMode(block) == VTK_SCALAR_MODE_USE_POINT_FIELD_DATA
    assert block.GetPointData().GetScalars() is None


def test_scenes_colour_shared_mesh_by_their_own_array() -> None:
    mesh = block_with_arrays(["first", "second"])
    scene_objects = {name: SceneObject(vtkDataSetMapper()) for name in ("first", "second")}
    for name, scene_object in scene_objects.items():
        scene_object.mapper.SetInputDataObject(mesh)
        scene_object.color_by_array(name, 0, is_point=True)

    for name, scene_object in scene_objects.items():
        assert scene_object.mapper.GetArrayName() == name
        assert scene_object.mapper.GetScalarMode() == VTK_SCALAR_MODE_USE_POINT_FIELD_DATA
    assert mesh.GetPointData().GetScalars() is None
