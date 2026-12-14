# ruff: noqa: INP001 standalone script, run by hand to regenerate the data
"""Write tests/data/wire.vtm and tests/data/wire/, a Wire model viewable.

This data imitates the output of the viewables library for a Wire, which it does not
support yet: regenerate it from that library once it does.

Layout, as in cube.vtm: a multiblock holding a "corners" and a "lines" multiblock, each
block named by its component uuid. Block points are the native 1D coordinates of the
Wire padded with zeros (x = curvilinear abscissa, y = z = 0). Each stored CRS of the
model is a point data array "CRS3D_<crs name>" holding the 3D trajectory in that CRS.

Usage: python tests/data/make_wire_vtm.py
"""

import itertools
import math
from pathlib import Path

from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkIOXML import vtkXMLPolyDataWriter

DATA_FOLDER = Path(__file__).parent
FOLDER_NAME = "wire"
TRAJECTORY = [(0.0, 0.0, 0.0), (0.0, 0.0, -100.0), (10.0, 0.0, -200.0), (20.0, 0.0, -300.0)]
LAMBERT_SHIFT = (700000.0, 6600000.0, 0.0)
CORNER_UUIDS = [f"00000000-0000-4000-8000-00000000000{index}" for index in range(4)]
LINE_UUIDS = [f"00000000-0000-4000-8000-00000000010{index}" for index in range(3)]


def abscissas() -> list[float]:
    values = [0.0]
    for start, end in itertools.pairwise(TRAJECTORY):
        values.append(values[-1] + math.dist(start, end))
    return values


def crs_array(name: str, positions: list[tuple[float, float, float]]) -> vtkDoubleArray:
    array = vtkDoubleArray()
    array.SetName(f"CRS3D_{name}")
    array.SetNumberOfComponents(3)
    for position in positions:
        array.InsertNextTuple3(*position)
    return array


def polydata(vertex_ids: list[int], native: list[float]) -> vtkPolyData:
    points = vtkPoints()
    points.SetDataTypeToDouble()
    for vertex_id in vertex_ids:
        points.InsertNextPoint(native[vertex_id], 0.0, 0.0)
    cells = vtkCellArray()
    cells.InsertNextCell(len(vertex_ids), list(range(len(vertex_ids))))
    data = vtkPolyData()
    data.SetPoints(points)
    if len(vertex_ids) == 1:
        data.SetVerts(cells)
    else:
        data.SetLines(cells)
    trajectory = [TRAJECTORY[vertex_id] for vertex_id in vertex_ids]
    lambert = [
        (x + LAMBERT_SHIFT[0], y + LAMBERT_SHIFT[1], z + LAMBERT_SHIFT[2]) for x, y, z in trajectory
    ]
    data.GetPointData().AddArray(crs_array("position_3D", trajectory))
    data.GetPointData().AddArray(crs_array("EPSG:2154", lambert))
    return data


def write(data: vtkPolyData, file_name: str) -> None:
    writer = vtkXMLPolyDataWriter()
    writer.SetDataModeToAscii()
    writer.SetFileName(str(DATA_FOLDER / FOLDER_NAME / file_name))
    writer.SetInputData(data)
    writer.Write()


def dataset_line(index: int, uuid: str, file_name: str) -> str:
    return (
        f'\t\t\t<DataSet index="{index}" name="{uuid}" uuid="{uuid}" '
        f'file="{FOLDER_NAME}/{file_name}" />'
    )


def main() -> None:
    (DATA_FOLDER / FOLDER_NAME).mkdir(exist_ok=True)
    native = abscissas()
    corner_lines = []
    for index, uuid in enumerate(CORNER_UUIDS):
        file_name = f"Corner_{uuid}.vtp"
        write(polydata([index], native), file_name)
        corner_lines.append(dataset_line(index, uuid, file_name))
    line_lines = []
    for index, uuid in enumerate(LINE_UUIDS):
        file_name = f"Line_{uuid}.vtp"
        write(polydata([index, index + 1], native), file_name)
        line_lines.append(dataset_line(index, uuid, file_name))
    vtm = "\n".join(
        [
            '<?xml version="1.0"?>',
            (
                '<VTKFile type="vtkMultiBlockDataSet" version="1.0" byte_order="LittleEndian"'
                ' header_type="UInt32" compressor="vtkZLibDataCompressor">'
            ),
            "\t<vtkMultiBlockDataSet>",
            '\t\t<Block name="corners" index="0">',
            *corner_lines,
            "\t\t</Block>",
            '\t\t<Block name="lines" index="1">',
            *line_lines,
            "\t\t</Block>",
            "\t</vtkMultiBlockDataSet>",
            "</VTKFile>",
            "",
        ]
    )
    (DATA_FOLDER / f"{FOLDER_NAME}.vtm").write_text(vtm)


if __name__ == "__main__":
    main()
