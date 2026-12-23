import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from vtkmodules.vtkFiltersSources import vtkCubeSource
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkDataSetMapper,
    vtkPolyDataMapper,
)
from vtkmodules.vtkWebCore import vtkWebApplication

from opengeodeweb_viewer.object.object_methods import VtkObjectView
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import (
    TILES_FOLDER,
    VtkMeshView,
)
from opengeodeweb_viewer.viewer import Viewer, ViewerObject
from opengeodeweb_viewer.vtk_pipeline import BasemapState, VtkPipeline

if TYPE_CHECKING:
    from collections.abc import Callable

    from opengeodeweb_viewer.vtk_protocol import VtkView
    from tests.conftest import ServerMonitor


def send_basemap(server: ServerMonitor, basemap_id: str, **params: object) -> None:
    """The apply_basemap call of a registered basemap; params add to its parameters."""
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["apply_basemap"]["rpc"],
        [
            {
                "id": basemap_id,
                "columns": 2,
                "rows": 2,
                "maps": [{"map": "satellite", "sources": ["base"]}],
                "layers": [{"map": "satellite", "visible": True, "opacity": 1.0, "crop": False}],
                **params,
            }
        ],
    )


def apply_basemap(
    server: ServerMonitor,
    dataset_factory: Callable[..., str],
    *,
    add_to_viewer: bool = True,
    attribution: str | None = None,
) -> str:
    basemap_id = "0000000000000000000000000basemap"
    dataset_factory(
        data_id=basemap_id, viewable_file="basemap.vtp", viewer_elements_type="polygons"
    )
    shutil.copytree(
        Path(__file__).parent.parent / "data" / "basemap_tiles",
        Path(os.environ["DATA_FOLDER_PATH"]) / basemap_id / TILES_FOLDER,
        dirs_exist_ok=True,
    )
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": basemap_id, "name": "basemap"}],
    )
    if add_to_viewer:
        server.add_to_viewer(basemap_id)
    send_basemap(
        server, basemap_id, **({} if attribution is None else {"attribution": attribution})
    )
    return basemap_id


def cube_actor(bounds: tuple[float, float, float, float, float, float]) -> vtkActor:
    cube = vtkCubeSource()
    cube.SetBounds(bounds)
    mapper = vtkPolyDataMapper()
    mapper.SetInputConnection(cube.GetOutputPort())
    actor = vtkActor()
    actor.SetMapper(mapper)
    return actor


class SharedObjects:
    def __init__(self) -> None:
        self.objects: dict[str, object] = {"db": {}, "viewers": {}}

    def getSharedObject(self, key: str) -> object:  # noqa: N802 wslink API
        return self.objects.get(key)

    def setSharedObject(self, key: str, value: object) -> None:  # noqa: N802 wslink API
        self.objects[key] = value


def view_with_basemap() -> tuple[VtkObjectView, Viewer]:
    """A view holding a basemap draped on "data", and an "other" data, all in "viewer_1"."""
    view = VtkObjectView()
    view.coreServer = SharedObjects()
    database = view.get_data_base()
    for data_id in ("data", "other", "basemap"):
        reader = vtkXMLPolyDataReader()
        reader.SetFileName(str(Path(__file__).parent.parent / "data" / "basemap.vtp"))
        reader.Update()
        database[data_id] = VtkPipeline(reader)
        view.setup_pipeline(database[data_id], data_id)
    database["basemap"].basemap = BasemapState(maps=[], images={}, layers={}, drape_ids=["data"])
    viewer = Viewer.create("viewer_1", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_1"] = viewer
    for data_id in database:
        show(view, viewer, data_id)
    return view, viewer


def show(view: VtkView, viewer: Viewer, data_id: str) -> ViewerObject:
    """The data in a viewer, without filter."""
    viewer_object = ViewerObject(vtkDataSetMapper())
    pipeline = view.get_vtk_pipeline(data_id)
    viewer_object.filters.filter = pipeline.filter
    viewer_object.connect_mappers()
    viewer.objects[data_id] = viewer_object
    return viewer_object
