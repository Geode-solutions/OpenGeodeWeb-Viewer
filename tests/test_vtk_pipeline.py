# Standard library imports

# Third party imports
import pytest
from vtkmodules.vtkCommonDataModel import (
    vtkPolyData,
)
from vtkmodules.vtkCommonExecutionModel import vtkTrivialProducer
from vtkmodules.vtkFiltersSources import vtkLineSource
from vtkmodules.vtkIOXML import vtkXMLMultiBlockDataReader
from vtkmodules.vtkRenderingCore import (
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
)

# Local application imports
from opengeodeweb_viewer.vtk_pipeline import STACKING_GAP_RATIO, VtkPipeline
from tests.vtk_pipeline_helpers import (
    component_group,
    explode,
    model_of,
    solid,
    stacked_model,
    z_ranges,
)


def test_sync_block_display_attributes_drops_replaced_blocks() -> None:
    mapper = vtkCompositePolyDataMapper()
    mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), mapper)
    source_block = vtkPolyData()
    destination_block = vtkPolyData()
    pipeline.block_data_sets = [source_block]
    attributes = mapper.GetCompositeDataDisplayAttributes()
    attributes.SetBlockVisibility(source_block, False)  # noqa: FBT003 VTK API
    attributes.SetBlockOpacity(source_block, 0.5)
    attributes.SetBlockColor(source_block, [1.0, 0.0, 0.0])

    pipeline.sync_block_display_attributes([destination_block])

    attributes = mapper.GetCompositeDataDisplayAttributes()
    assert not attributes.GetBlockVisibility(destination_block)
    assert attributes.GetBlockOpacity(destination_block) == 0.5
    assert attributes.HasBlockColor(destination_block)
    assert not attributes.HasBlockVisibility(source_block)
    assert not attributes.HasBlockOpacity(source_block)
    assert not attributes.HasBlockColor(source_block)


UPPER_BLOCK_ID = 7
STACKED_HEIGHT = 10
GAP = STACKING_GAP_RATIO * STACKED_HEIGHT


def test_explode_blocks_stacks_overlapping_blocks_along_z() -> None:
    (
        interface,
        upper_surface,
        upper_side_surface,
        lower_block,
        upper_block,
        side_block,
    ) = z_ranges(explode(stacked_model(), 1.0)[1])
    assert lower_block == pytest.approx((0, 7))
    assert upper_block == pytest.approx((7 + GAP, 14 + GAP))
    assert side_block == pytest.approx((0, 10))
    assert interface == pytest.approx((5, 5))
    assert upper_surface == pytest.approx((13 + GAP, 13 + GAP))
    assert upper_side_surface == pytest.approx((7 + GAP, 14 + GAP))


def test_explode_blocks_interpolates_with_factor() -> None:
    upper_block = z_ranges(explode(stacked_model(), 0.5)[1])[4]
    assert upper_block == pytest.approx((3 + (4 + GAP) / 2, 10 + (4 + GAP) / 2))


def test_explode_blocks_keeps_components_on_their_block_after_shrink() -> None:
    filtered_blocks, exploded_blocks = explode(stacked_model(), 1.0, shrink_factor=0.8)
    shifts = [
        exploded[0] - filtered[0]
        for filtered, exploded in zip(
            z_ranges(filtered_blocks), z_ranges(exploded_blocks), strict=True
        )
    ]
    upper_side_surface, upper_block = shifts[2], shifts[4]
    assert upper_block == pytest.approx(4 + GAP)
    assert upper_side_surface == pytest.approx(4 + GAP)


def test_explode_blocks_stacks_hidden_blocks() -> None:
    upper_block = z_ranges(explode(stacked_model(), 1.0, hidden_block_ids=(UPPER_BLOCK_ID,))[1])[4]
    assert upper_block == pytest.approx((7 + GAP, 14 + GAP))


def test_explode_blocks_reuses_unshifted_blocks() -> None:
    filtered_blocks, exploded_blocks = explode(stacked_model(), 1.0)
    lower_block, upper_block = 3, 4
    assert exploded_blocks[lower_block] is filtered_blocks[lower_block]
    assert exploded_blocks[upper_block] is not filtered_blocks[upper_block]


def test_explode_blocks_stacks_block_nested_in_another() -> None:
    blocks = component_group(
        "blocks",
        [solid([0, 10, 0, 10, 0, 10]), solid([0, 10, 0, 10, 0, 4])],
    )
    outer_block, inner_block = z_ranges(explode(model_of(blocks), 1.0)[1])
    assert outer_block[0] == pytest.approx(0)
    assert inner_block[0] == pytest.approx(10 + GAP)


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
    interface_range, upper_range, inner_range = z_ranges([interface_line, upper_line, inner_line])
    assert interface_range == pytest.approx((5, 5 + GAP))
    assert upper_range == pytest.approx((10 + GAP, 10 + GAP))
    assert inner_range == pytest.approx((2, 2))
    assert interface_line.GetNumberOfCells() == 2 * filtered_blocks[0].GetNumberOfCells()
    assert upper_line.GetNumberOfCells() == filtered_blocks[1].GetNumberOfCells()


def test_exploded_bounds_follow_explode_factor() -> None:
    model_source = vtkTrivialProducer()
    model_source.SetOutput(stacked_model())
    pipeline = VtkPipeline(model_source, vtkCompositePolyDataMapper())  # type: ignore[arg-type]
    assert pipeline.exploded_bounds() == pytest.approx([0, 30, 0, 10, 0, 10])
    pipeline.explode_factor = 0.5
    assert pipeline.exploded_bounds() == pytest.approx([0, 30, 0, 10, 0, 10 + (4 + GAP) / 2])
