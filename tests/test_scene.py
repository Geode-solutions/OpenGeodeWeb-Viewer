# Standard library imports

# Third party imports
from vtkmodules.vtkRenderingCore import vtkActor
from vtkmodules.vtkWebCore import vtkWebApplication

# Local application imports
from opengeodeweb_viewer.scene import Scene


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
