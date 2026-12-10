from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import (
    VTK_HEXAHEDRON,
    vtkCellArray,
    vtkCompositeDataSet,
    vtkDataSet,
    vtkImageData,
    vtkMultiBlockDataSet,
    vtkPolyData,
    vtkUnstructuredGrid,
)
from vtkmodules.vtkCommonExecutionModel import vtkTrivialProducer
from vtkmodules.vtkFiltersGeneral import vtkShrinkFilter
from vtkmodules.vtkFiltersSources import vtkCubeSource
from vtkmodules.vtkRenderingCore import (
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
)

from opengeodeweb_viewer.vtk_pipeline import VtkPipeline


def box(bounds: list[float]) -> vtkPolyData:
    cube = vtkCubeSource()
    cube.SetBounds(bounds)
    cube.Update()
    return cube.GetOutput()


def quads(rectangles: list[list[float]]) -> vtkPolyData:
    """One surface made of horizontal quads at z 0, each given by its x and y bounds."""
    points = vtkPoints()
    polys = vtkCellArray()
    for x_min, x_max, y_min, y_max in rectangles:
        polys.InsertNextCell(4)
        for x, y in ((x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max)):
            polys.InsertCellPoint(points.InsertNextPoint(x, y, 0.0))
    surface = vtkPolyData()
    surface.SetPoints(points)
    surface.SetPolys(polys)
    return surface


def solid(bounds: list[float]) -> vtkImageData:
    image = vtkImageData()
    image.SetDimensions(2, 2, 2)
    image.SetOrigin(bounds[0], bounds[2], bounds[4])
    image.SetSpacing(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4])
    return image


def hexahedra(cells: list[list[tuple[float, float, float]]]) -> vtkUnstructuredGrid:
    """A block of hexahedra, each given by its bottom corners, then its top corners."""
    points = vtkPoints()
    grid = vtkUnstructuredGrid()
    for corners in cells:
        point_ids = [points.InsertNextPoint(corner) for corner in corners]
        grid.InsertNextCell(VTK_HEXAHEDRON, len(point_ids), point_ids)
    grid.SetPoints(points)
    return grid


def hexahedron(corners: list[tuple[float, float, float]]) -> vtkUnstructuredGrid:
    """A one-cell block: its bottom corners, then its top corners."""
    return hexahedra([corners])


def box_corners(bounds: list[float]) -> list[tuple[float, float, float]]:
    """The corners of an axis-aligned hexahedron, bottom then top."""
    x_min, x_max, y_min, y_max, z_min, z_max = bounds
    return [
        (x, y, z)
        for z in (z_min, z_max)
        for x, y in ((x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max))
    ]


def component_group(
    name: str, blocks: list[vtkPolyData] | list[vtkImageData] | list[vtkUnstructuredGrid]
) -> vtkMultiBlockDataSet:
    group = vtkMultiBlockDataSet()
    for index, block in enumerate(blocks):
        group.SetBlock(index, block)
    group.SetObjectName(name)
    return group


def model_of(*groups: vtkMultiBlockDataSet) -> vtkMultiBlockDataSet:
    model = vtkMultiBlockDataSet()
    for index, group in enumerate(groups):
        model.SetBlock(index, group)
        model.GetMetaData(index).Set(vtkCompositeDataSet.NAME(), group.GetObjectName())
    return model


def stacked_model() -> vtkMultiBlockDataSet:
    surfaces = component_group(
        "surfaces",
        [
            box([0, 10, 0, 10, 5, 5]),
            box([0, 10, 0, 10, 9, 9]),
            box([0, 0, 0, 10, 3, 10]),
        ],
    )
    blocks = component_group(
        "blocks",
        [
            solid([0, 10, 0, 10, 0, 7]),
            solid([0, 10, 0, 10, 3, 10]),
            solid([20, 30, 0, 10, 0, 10]),
        ],
    )
    return model_of(surfaces, blocks)


def explode(
    model: vtkMultiBlockDataSet,
    explode_factor: float,
    shrink_factor: float = 1.0,
    hidden_block_ids: tuple[int, ...] = (),
) -> tuple[list[vtkDataSet], list[vtkDataSet]]:
    model_source = vtkTrivialProducer()
    model_source.SetOutput(model)
    mapper = vtkCompositePolyDataMapper()
    mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
    pipeline = VtkPipeline(model_source, mapper)  # type: ignore[arg-type]
    shrink_filter = vtkShrinkFilter()
    shrink_filter.SetShrinkFactor(shrink_factor)
    shrink_filter.SetInputConnection(model_source.GetOutputPort())
    pipeline.filter.SetInputConnection(shrink_filter.GetOutputPort())
    pipeline.filter.Update()
    filtered_model = pipeline.filter.GetOutputDataObject(0)
    pipeline.block_data_sets = pipeline.extract_blocks(filtered_model)
    for block_id in hidden_block_ids:
        mapper.GetCompositeDataDisplayAttributes().SetBlockVisibility(
            pipeline.block_data_sets[block_id],
            False,  # noqa: FBT003 VTK API
        )
    pipeline.explode_factor = explode_factor
    exploded_model = pipeline.explode_blocks(filtered_model)
    return (
        [
            block
            for block in pipeline.extract_blocks(filtered_model)
            if isinstance(block, vtkDataSet)
        ],
        [
            block
            for block in pipeline.extract_blocks(exploded_model)
            if isinstance(block, vtkDataSet)
        ],
    )


def bounds_of(blocks: list[vtkDataSet]) -> list[tuple[float, ...]]:
    return [tuple(block.GetBounds()) for block in blocks]


def z_ranges(blocks: list[vtkDataSet]) -> list[tuple[float, float]]:
    return [(block.GetBounds()[4], block.GetBounds()[5]) for block in blocks]
