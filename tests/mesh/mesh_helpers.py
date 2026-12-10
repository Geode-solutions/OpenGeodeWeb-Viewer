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

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import (
    TILES_FOLDER,
    VtkMeshView,
)
from opengeodeweb_viewer.vtk_pipeline import BasemapState, VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


def apply_basemap(server: ServerMonitor, dataset_factory: Callable[..., str]) -> str:
    basemap_id = "0000000000000000000000000basemap"
    dataset_factory(
        data_id=basemap_id, viewable_file="basemap.vtp", viewer_elements_type="polygons"
    )
    shutil.copytree(
        Path(__file__).parent.parent / "data" / "basemap_tiles",
        Path(os.environ["DATA_FOLDER_PATH"]) / basemap_id / TILES_FOLDER,
        dirs_exist_ok=True,
    )
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": basemap_id, "name": "basemap"}],
    )
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["apply_basemap"]["rpc"],
        [
            {
                "id": basemap_id,
                "columns": 2,
                "rows": 2,
                "maps": [{"map": "satellite", "sources": ["base"]}],
                "layers": [{"map": "satellite", "visible": True, "opacity": 1.0, "crop": False}],
            }
        ],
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
        self.objects: dict[str, object] = {"db": {}}

    def getSharedObject(self, key: str) -> object:  # noqa: N802 wslink API
        return self.objects.get(key)

    def setSharedObject(self, key: str, value: object) -> None:  # noqa: N802 wslink API
        self.objects[key] = value


def view_with_basemap() -> tuple[VtkView, VtkPipeline]:
    """A view holding a basemap draped on "data", and an "other" data."""
    view = VtkView()
    view.coreServer = SharedObjects()
    database = view.get_data_base()
    for data_id in ("data", "other", "basemap"):
        reader = vtkXMLPolyDataReader()
        reader.SetFileName(str(Path(__file__).parent.parent / "data" / "basemap.vtp"))
        reader.Update()
        database[data_id] = VtkPipeline(reader, vtkDataSetMapper())
    basemap = database["basemap"]
    basemap.basemap = BasemapState(maps=[], images={}, layers={}, drape_ids=["data"])
    return view, basemap
