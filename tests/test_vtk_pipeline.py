# Standard library imports

# Third party imports
import pytest
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkCommonCore import vtkPoints, vtkStringArray
from vtkmodules.vtkCommonDataModel import (
    vtkPolyData,
)
from vtkmodules.vtkCommonExecutionModel import vtkTrivialProducer
from vtkmodules.vtkFiltersSources import vtkLineSource
from vtkmodules.vtkRenderingCore import (
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
)

# Local application imports
from opengeodeweb_viewer.viewer import ViewerObject
from opengeodeweb_viewer.vtk_pipeline import NATIVE_CRS_FIELD, VtkPipeline, crs_points
from tests.vtk_pipeline_helpers import (
    bounds_of,
    box,
    box_corners,
    component_group,
    explode,
    hexahedra,
    hexahedron,
    model_of,
    quads,
    solid,
    stacked_model,
    z_ranges,
)


def test_sync_block_display_attributes_drops_replaced_blocks() -> None:
    mapper = vtkCompositePolyDataMapper()
    mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
    viewer_object = ViewerObject(mapper)
    source_block = vtkPolyData()
    destination_block = vtkPolyData()
    attributes = mapper.GetCompositeDataDisplayAttributes()
    attributes.SetBlockVisibility(source_block, False)  # noqa: FBT003 VTK API
    attributes.SetBlockOpacity(source_block, 0.5)
    attributes.SetBlockColor(source_block, [1.0, 0.0, 0.0])

    viewer_object.sync_block_display_attributes([source_block], [destination_block])

    attributes = mapper.GetCompositeDataDisplayAttributes()
    assert not attributes.GetBlockVisibility(destination_block)
    assert attributes.GetBlockOpacity(destination_block) == 0.5
    assert attributes.HasBlockColor(destination_block)
    assert not attributes.HasBlockVisibility(source_block)
    assert not attributes.HasBlockOpacity(source_block)
    assert not attributes.HasBlockColor(source_block)


def test_block_centroid_weights_cells_by_volume() -> None:
    # Cell centers x 0.5 and 2.5, volumes 1 and 3
    block = hexahedra([box_corners([0, 1, 0, 1, 0, 1]), box_corners([1, 4, 0, 1, 0, 1])])
    centroid, weight = VtkPipeline.block_centroid(block)
    assert centroid == pytest.approx([2.0, 0.5, 0.5])
    assert weight == pytest.approx(4.0)


def test_block_centroid_weights_cells_by_area_without_volume() -> None:
    # Quad centers (2, 2, 0) and (11, 1, 0), areas 16 and 4: x (32 + 44) / 20, y (32 + 4) / 20,
    # away from the bounding box center (6, 2, 0)
    surface = quads([[0, 4, 0, 4], [10, 12, 0, 2]])
    centroid, weight = VtkPipeline.block_centroid(surface)
    assert centroid == pytest.approx([3.8, 1.8, 0.0])
    assert weight == pytest.approx(20.0)


def test_block_centroid_falls_back_to_bounding_box_center() -> None:
    line = vtkLineSource()
    line.SetPoint1(0, 0, 0)
    line.SetPoint2(4, 0, 0)
    line.Update()
    centroid, weight = VtkPipeline.block_centroid(line.GetOutput())
    assert centroid == pytest.approx([2, 0, 0])
    assert weight == 0.0


UPPER_BLOCK_ID = 7
# Displacements of the stacked model blocks at full explosion: their centroids,
# (5, 5, 3.5), (5, 5, 6.5) and (25, 5, 5), minus their mass center. Their volumes are
# 700, 700 and 1000, so the mass center is at x (3500 + 3500 + 25000) / 2400 = 40 / 3,
# z (2450 + 4550 + 5000) / 2400 = 5, i.e. (40 / 3, 5, 5)
LOWER_DISPLACEMENT = (5 - 40 / 3, 0.0, -1.5)
UPPER_DISPLACEMENT = (5 - 40 / 3, 0.0, 1.5)
SIDE_DISPLACEMENT = (25 - 40 / 3, 0.0, 0.0)


def displaced(
    bounds: list[float], displacement: tuple[float, float, float], explode_factor: float = 1.0
) -> list[float]:
    return [bound + explode_factor * displacement[index // 2] for index, bound in enumerate(bounds)]


def test_explode_blocks_moves_blocks_radially_from_their_centroids() -> None:
    (
        interface,
        upper_surface,
        upper_side_surface,
        lower_block,
        upper_block,
        side_block,
    ) = bounds_of(explode(stacked_model(), 1.0)[1])
    assert lower_block == pytest.approx(displaced([0, 10, 0, 10, 0, 7], LOWER_DISPLACEMENT))
    assert upper_block == pytest.approx(displaced([0, 10, 0, 10, 3, 10], UPPER_DISPLACEMENT))
    assert side_block == pytest.approx(displaced([20, 30, 0, 10, 0, 10], SIDE_DISPLACEMENT))
    assert interface == pytest.approx(displaced([0, 10, 0, 10, 5, 5], LOWER_DISPLACEMENT))
    assert upper_surface == pytest.approx(displaced([0, 10, 0, 10, 9, 9], UPPER_DISPLACEMENT))
    assert upper_side_surface == pytest.approx(displaced([0, 0, 0, 10, 3, 10], UPPER_DISPLACEMENT))


def test_explode_blocks_interpolates_with_factor() -> None:
    upper_block = bounds_of(explode(stacked_model(), 0.5)[1])[4]
    assert upper_block == pytest.approx(displaced([0, 10, 0, 10, 3, 10], UPPER_DISPLACEMENT, 0.5))


WEDGE_CORNERS = [
    (0.0, 0.0, 0.0),
    (5.0, 0.0, 0.0),
    (5.0, 10.0, 0.0),
    (0.0, 10.0, 0.0),
    (0.0, 0.0, 10.0),
    (10.0, 0.0, 10.0),
    (10.0, 10.0, 10.0),
    (0.0, 10.0, 10.0),
]


@pytest.mark.parametrize("explode_factor", [0.5, 1.0, 2.0])
def test_explode_blocks_keeps_a_lone_asymmetric_block_in_place(explode_factor: float) -> None:
    # The wedge centroid x 3.75 is away from its bounding box center x 5
    (wedge,) = explode(
        model_of(component_group("blocks", [hexahedron(WEDGE_CORNERS)])), explode_factor
    )[1]
    assert wedge.GetBounds() == pytest.approx((0, 10, 0, 10, 0, 10))


def test_explode_blocks_keeps_a_model_without_blocks_in_place() -> None:
    surfaces = component_group("surfaces", [box([0, 10, 0, 10, 5, 5]), box([0, 0, 0, 10, 3, 10])])
    horizontal_surface, vertical_surface = bounds_of(explode(model_of(surfaces), 1.0)[1])
    assert horizontal_surface == pytest.approx((0, 10, 0, 10, 5, 5))
    assert vertical_surface == pytest.approx((0, 0, 0, 10, 3, 10))


FAULT_DIP = 0.5
FAULT_OFFSET = 5.0


def fault_side(point: tuple[float, float, float]) -> float:
    """Signed offset of the point from the fault plane x = FAULT_OFFSET + FAULT_DIP * z."""
    return point[0] - FAULT_OFFSET - FAULT_DIP * point[2]


def test_explode_blocks_separates_blocks_along_a_dipping_fault() -> None:
    blocks = component_group(
        "blocks",
        [
            hexahedron(
                [
                    (0, 0, 0),
                    (5, 0, 0),
                    (5, 10, 0),
                    (0, 10, 0),
                    (0, 0, 10),
                    (10, 0, 10),
                    (10, 10, 10),
                    (0, 10, 10),
                ]
            ),
            hexahedron(
                [
                    (5, 0, 0),
                    (20, 0, 0),
                    (20, 10, 0),
                    (5, 10, 0),
                    (10, 0, 10),
                    (20, 0, 10),
                    (20, 10, 10),
                    (10, 10, 10),
                ]
            ),
        ],
    )
    footwall, hanging_wall = explode(model_of(blocks), 0.2)[1]
    # Centroids x 3.75 and 13.75, volumes 750 and 1250, around their mass center
    # x (2812.5 + 17187.5) / 2000 = 10: moved by -1.25 and 0.75 at 0.2
    assert max(
        fault_side(footwall.GetPoint(point_id)) for point_id in range(footwall.GetNumberOfPoints())
    ) == pytest.approx(-1.25)
    assert min(
        fault_side(hanging_wall.GetPoint(point_id))
        for point_id in range(hanging_wall.GetNumberOfPoints())
    ) == pytest.approx(0.75)


def test_explode_blocks_separates_stacked_layers() -> None:
    blocks = component_group(
        "blocks",
        [
            solid([0, 10, 0, 10, 0, 3]),
            solid([0, 10, 0, 10, 3, 5]),
            solid([0, 10, 0, 10, 5, 10]),
        ],
    )
    lower_layer, middle_layer, upper_layer = z_ranges(explode(model_of(blocks), 0.2)[1])
    # Centroids z 1.5, 4 and 7.5, volumes 300, 200 and 500, around their mass center
    # z (450 + 800 + 3750) / 1000 = 5: moved by -0.7, -0.2 and 0.5 at 0.2
    assert middle_layer[0] - lower_layer[1] == pytest.approx(0.5)
    assert upper_layer[0] - middle_layer[1] == pytest.approx(0.7)


def test_explode_blocks_keeps_components_on_their_block_after_shrink() -> None:
    filtered_blocks, exploded_blocks = explode(stacked_model(), 1.0, shrink_factor=0.8)
    displacements = [
        tuple(exploded[axis] - filtered[axis] for axis in (0, 2, 4))
        for filtered, exploded in zip(
            bounds_of(filtered_blocks), bounds_of(exploded_blocks), strict=True
        )
    ]
    upper_side_surface, upper_block = displacements[2], displacements[4]
    assert upper_block == pytest.approx(UPPER_DISPLACEMENT)
    assert upper_side_surface == pytest.approx(UPPER_DISPLACEMENT)


def test_explode_blocks_displaces_hidden_blocks() -> None:
    upper_block = bounds_of(explode(stacked_model(), 1.0, hidden_block_ids=(UPPER_BLOCK_ID,))[1])[4]
    assert upper_block == pytest.approx(displaced([0, 10, 0, 10, 3, 10], UPPER_DISPLACEMENT))


def test_explode_blocks_reuses_undisplaced_blocks() -> None:
    blocks = component_group(
        "blocks",
        [
            solid([0, 10, 0, 10, 0, 10]),
            solid([10, 20, 0, 10, 0, 10]),
            solid([20, 30, 0, 10, 0, 10]),
        ],
    )
    # Integer bounds make the mass center exactly the central block centroid,
    # whose displacement is then exactly zero
    filtered_blocks, exploded_blocks = explode(model_of(blocks), 1.0)
    left_block, central_block = 0, 1
    assert exploded_blocks[central_block] is filtered_blocks[central_block]
    assert exploded_blocks[left_block] is not filtered_blocks[left_block]


def test_explode_blocks_shows_shared_lines_along_each_block() -> None:
    line_polys: list[vtkPolyData] = []
    for z in (5.0, 10.0, 2.0):
        line = vtkLineSource()
        line.SetPoint1(0, 0, z)
        line.SetPoint2(10, 0, z)
        line.Update()
        line_polys.append(line.GetOutput())
    lines = component_group("lines", line_polys)
    blocks = component_group(
        "blocks",
        [solid([0, 10, 0, 10, 0, 5]), solid([0, 10, 0, 10, 5, 10])],
    )
    filtered_blocks, exploded_blocks = explode(model_of(lines, blocks), 1.0)
    interface_line, upper_line, inner_line = exploded_blocks[:3]
    # Centroids z 2.5 and 7.5 around the center z 5: moved by -2.5 and 2.5
    interface_range, upper_range, inner_range = z_ranges([interface_line, upper_line, inner_line])
    assert interface_range == pytest.approx((2.5, 7.5))
    assert upper_range == pytest.approx((12.5, 12.5))
    assert inner_range == pytest.approx((-0.5, -0.5))
    assert interface_line.GetNumberOfCells() == 2 * filtered_blocks[0].GetNumberOfCells()
    assert upper_line.GetNumberOfCells() == filtered_blocks[1].GetNumberOfCells()


def test_exploded_bounds_follow_explode_factor() -> None:
    model_source = vtkTrivialProducer()
    model_source.SetOutput(stacked_model())
    pipeline = VtkPipeline(model_source)  # type: ignore[arg-type]
    assert pipeline.exploded_bounds(0.0) == pytest.approx([0, 30, 0, 10, 0, 10])
    # The lower and upper blocks go to x 0 + 0.5 * (5 - 40 / 3) = -25 / 6, the side one to
    # x 30 + 0.5 * (25 - 40 / 3) = 215 / 6, the lower one down by 0.75 and the upper one up by 0.75
    assert pipeline.exploded_bounds(0.5) == pytest.approx([-25 / 6, 215 / 6, 0, 10, -0.75, 10.75])


def test_crs_points_pads_a_2d_crs_and_keeps_the_native_points() -> None:
    piece = vtkPolyData()
    native = vtkPoints()
    native.InsertNextPoint(1.0, 2.0, 3.0)
    piece.SetPoints(native)
    names = vtkStringArray()
    names.SetName(NATIVE_CRS_FIELD)
    names.InsertNextValue("CRS3D_points")
    piece.GetFieldData().AddArray(names)
    map_coordinates = numpy_to_vtk([[10.0, 20.0]], deep=True)
    map_coordinates.SetName("CRS2D_map")
    piece.GetPointData().AddArray(map_coordinates)

    map_points = crs_points(piece, native, 2, "map")
    assert map_points is not None
    assert map_points.GetPoint(0) == (10.0, 20.0, 0.0)
    # The native points stand for the active CRS of their dimension, even renamed
    assert crs_points(piece, native, 3, "EPSG:2154") is native
    assert crs_points(piece, native, 1, "points") is None
