import os
from pathlib import Path
from typing import TYPE_CHECKING

from vtkmodules.vtkCommonCore import vtkDoubleArray
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader, vtkXMLPolyDataWriter

from opengeodeweb_viewer.rpc.model.model_protocols import VtkModelView

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


# Local constants
model_id = "12345678901234567890123456789012"


def add_polygon_attribute_to_cube(model_id: str) -> None:
    data_folder = Path(os.environ["DATA_FOLDER_PATH"]) / model_id
    for path in data_folder.rglob("Surface_*.vtp"):
        filepath = str(path)
        reader = vtkXMLPolyDataReader()
        reader.SetFileName(filepath)
        reader.Update()
        polydata = reader.GetOutput()

        num_cells = polydata.GetNumberOfCells()
        cell_array = vtkDoubleArray()
        cell_array.SetName("triangle_vertices")
        cell_array.SetNumberOfComponents(1)
        for i in range(num_cells):
            cell_array.InsertNextValue(float(i))

        polydata.GetCellData().AddArray(cell_array)

        writer = vtkXMLPolyDataWriter()
        writer.SetFileName(filepath)
        writer.SetInputData(polydata)
        writer.Write()


def register_model_cube_with_polygon_attribute(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    dataset_factory(data_id=model_id, viewable_file="cube.vtm")
    add_polygon_attribute_to_cube(model_id)
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "cube.vtm"}],
    )
    server.add_to_viewer(model_id)
    assert server.compare_image("model/cube_register.jpeg")
