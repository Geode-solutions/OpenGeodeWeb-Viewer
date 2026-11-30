import logging

# Standard library imports
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, TypedDict, cast

# Local application imports
from vtkmodules.vtkCommonDataModel import (
    vtkBoundingBox,
    vtkCompositeDataSet,
    vtkDataObject,
    vtkDataSet,
    vtkMultiBlockDataSet,
    vtkPlane,
    vtkPolyData,
    vtkSelection,
    vtkSelectionNode,
    vtkStaticPointLocator,
)
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkFiltersCore import vtkAppendPolyData, vtkCleanPolyData, vtkCutter
from vtkmodules.vtkFiltersExtraction import (
    vtkExtractGeometry,
    vtkExtractSelection,
)
from vtkmodules.vtkFiltersGeneral import (
    vtkContourTriangulator,
    vtkShrinkFilter,
    vtkTableBasedClipDataSet,
    vtkTransformFilter,
)
from vtkmodules.vtkFiltersGeometry import vtkGeometryFilter
from vtkmodules.vtkFiltersSources import vtkCubeSource, vtkLineSource, vtkSphereSource
from vtkmodules.vtkRenderingAnnotation import (
    vtkScalarBarActor,
)

# Third party imports
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkFollower,
    vtkPolyDataMapper,
    vtkRenderer,
    vtkTexture,
)
from vtkmodules.vtkRenderingFreeType import vtkVectorText

if TYPE_CHECKING:
    from collections.abc import Mapping

    import numpy as np
    from opengeodeweb_microservice.database.data_types import (
        ViewerElementsType,
        ViewerObjectType,
    )
    from vtkmodules.vtkCommonExecutionModel import vtkAlgorithm
    from vtkmodules.vtkFiltersCore import vtkAppendFilter, vtkThreshold
    from vtkmodules.vtkIOXML import vtkXMLReader

    from opengeodeweb_viewer.basemap_compose import LayerState
    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
    from opengeodeweb_viewer.utils_functions import (
        ColorClassProtocol,
    )

logger = logging.getLogger(__name__)


STACKING_GAP_RATIO = 0.05
# A component lies on a block when its sampled points are block points,
# within this ratio of the blocks diagonal
BLOCK_POINT_TOLERANCE_RATIO = 1e-7
COMPONENT_SAMPLE_COUNT = 16


@dataclass
class SourceComponent:
    component_type: str
    bbox: vtkBoundingBox
    dataset: vtkDataSet


@dataclass
class ViewerData:
    id: str
    viewable_file: str | None
    viewer_object_type: ViewerObjectType
    viewer_elements_type: ViewerElementsType


@dataclass
class HighlightPipeline:
    actor: vtkActor = field(default_factory=vtkActor)
    mapper: vtkDataSetMapper = field(default_factory=vtkDataSetMapper)
    selection_node: vtkSelectionNode = field(default_factory=vtkSelectionNode)
    selection: vtkSelection = field(default_factory=vtkSelection)
    extract_selection: vtkExtractSelection = field(default_factory=vtkExtractSelection)


@dataclass
class ClippingPlanePreview:
    _DEFAULT_OPACITY = 0.1
    _DEFAULT_COLOR = (0.12, 0.53, 0.9)
    _RGB_MAX = 255

    bounds: list[float]
    origin: list[float]
    normal: list[float]
    color: ColorClassProtocol | None = None
    actor: vtkActor = field(default_factory=vtkActor)

    def __post_init__(self) -> None:
        # Section of the targets bounding box by the plane, filled as a polygon
        box = vtkCubeSource()
        box.SetBounds(self.bounds)
        clean = vtkCleanPolyData()
        clean.SetInputConnection(box.GetOutputPort())
        plane = vtkPlane()
        plane.SetOrigin(self.origin)
        plane.SetNormal(self.normal)
        cutter = vtkCutter()
        cutter.SetCutFunction(plane)
        cutter.SetInputConnection(clean.GetOutputPort())
        triangulator = vtkContourTriangulator()
        triangulator.SetInputConnection(cutter.GetOutputPort())
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(triangulator.GetOutputPort())
        self.actor.SetMapper(mapper)
        self.actor.PickableOff()
        actor_property = self.actor.GetProperty()
        if self.color is None:
            actor_property.SetColor(*self._DEFAULT_COLOR)
            actor_property.SetOpacity(self._DEFAULT_OPACITY)
        else:
            actor_property.SetColor(
                self.color.red / self._RGB_MAX,
                self.color.green / self._RGB_MAX,
                self.color.blue / self._RGB_MAX,
            )
            actor_property.SetOpacity(self.color.alpha)
        actor_property.SetAmbient(1.0)
        actor_property.SetDiffuse(0.0)


@dataclass
class RulerPipeline:
    _SPHERE_RESOLUTION = 32
    _PRIMARY_COLOR = (60 / 255, 153 / 255, 131 / 255)
    _TEXT_COLOR = (0.05, 0.05, 0.05)

    _point1: list[float] | None = field(default=None, init=False)
    _point2: list[float] | None = field(default=None, init=False)
    _line_source: vtkLineSource = field(default_factory=vtkLineSource)
    line_actor: vtkActor = field(init=False)
    _point1_source: vtkSphereSource = field(init=False)
    point1_actor: vtkActor = field(init=False)
    _point2_source: vtkSphereSource = field(init=False)
    point2_actor: vtkActor = field(init=False)
    _text_source: vtkVectorText = field(default_factory=vtkVectorText)
    text_follower: vtkFollower = field(init=False)

    def __post_init__(self) -> None:
        self.line_actor = vtkActor()
        self._setup_actor(self.line_actor, self._line_source, self._PRIMARY_COLOR, line_width=3.0)
        self._point1_source, self.point1_actor = self._make_sphere()
        self._point2_source, self.point2_actor = self._make_sphere()
        self.text_follower = vtkFollower()
        self._setup_actor(self.text_follower, self._text_source, self._TEXT_COLOR, offset=-50000.0)

    def add_to_renderer(self, renderer: vtkRenderer) -> None:
        self.text_follower.SetCamera(renderer.GetActiveCamera())
        for actor in (
            self.line_actor,
            self.point1_actor,
            self.point2_actor,
            self.text_follower,
        ):
            actor.VisibilityOff()
            renderer.AddActor(actor)

    def set_text_color(self, rgb: tuple[float, float, float] | None, opacity: float = 1.0) -> None:
        # None restores the ruler's own text color
        text_property = self.text_follower.GetProperty()
        text_property.SetColor(*(self._TEXT_COLOR if rgb is None else rgb))
        text_property.SetOpacity(opacity)

    def _setup_actor(
        self,
        actor: vtkActor,
        source: vtkAlgorithm,
        color: tuple[float, float, float],
        line_width: float | None = None,
        offset: float = -10000.0,
    ) -> None:
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(source.GetOutputPort())
        mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(offset, offset)
        mapper.SetRelativeCoincidentTopologyLineOffsetParameters(offset, offset)
        mapper.SetRelativeCoincidentTopologyPointOffsetParameter(offset)
        actor.SetMapper(mapper)
        actor.PickableOff()
        actor_property = actor.GetProperty()
        actor_property.SetColor(*color)
        actor_property.SetAmbient(1.0)
        actor_property.SetDiffuse(0.0)
        if line_width is not None:
            actor_property.SetLineWidth(line_width)

    def _make_sphere(self) -> tuple[vtkSphereSource, vtkActor]:
        source = vtkSphereSource()
        source.SetPhiResolution(self._SPHERE_RESOLUTION)
        source.SetThetaResolution(self._SPHERE_RESOLUTION)
        actor = vtkActor()
        self._setup_actor(actor, source, self._PRIMARY_COLOR)
        return source, actor

    def update_scale(self, renderer: vtkRenderer | None = None) -> None:
        if self._point1 is None or renderer is None:
            return
        camera_position = renderer.GetActiveCamera().GetPosition()
        self._point1_source.SetRadius(max(math.dist(self._point1, camera_position) * 0.003, 0.0001))
        if self._point2 is None:
            return
        self._point2_source.SetRadius(max(math.dist(self._point2, camera_position) * 0.003, 0.0001))
        midpoint = tuple(
            (coord1 + coord2) / 2 for coord1, coord2 in zip(self._point1, self._point2, strict=True)
        )
        text_scale = max(math.dist(midpoint, camera_position) * 0.008, 0.001)
        self.text_follower.SetPosition(midpoint[0], midpoint[1] + text_scale * 1.2, midpoint[2])
        self.text_follower.SetScale(text_scale, text_scale, text_scale)

    def reset(self) -> None:
        self._point1 = None
        self._point2 = None
        self.point1_actor.VisibilityOff()
        self.point2_actor.VisibilityOff()
        self.line_actor.VisibilityOff()
        self.text_follower.VisibilityOff()

    def set_endpoints(
        self,
        point1: list[float],
        point2: list[float] | None,
        renderer: vtkRenderer | None = None,
    ) -> float:
        self._point1 = point1
        self._point2 = point2
        self.point1_actor.VisibilityOn()
        self._point1_source.SetCenter(*point1)
        if point2 is None:
            self.point2_actor.VisibilityOff()
            self.line_actor.VisibilityOff()
            self.text_follower.VisibilityOff()
            self.update_scale(renderer)
            return 0.0
        self.point2_actor.VisibilityOn()
        self.line_actor.VisibilityOn()
        self.text_follower.VisibilityOn()
        self._line_source.SetPoint1(*point1)
        self._line_source.SetPoint2(*point2)
        self._point2_source.SetCenter(*point2)
        distance = math.dist(point1, point2)
        self._text_source.SetText(f"{distance:.2f}")
        self.update_scale(renderer)
        return distance


class BlockStyle(TypedDict):
    name: str
    attribute_location: Literal["point", "cell"]
    points: list[float]
    minimum: float
    maximum: float
    item: int
    no_data_color: ColorClassProtocol | None


# Attribute name, item, range and color map points: equal keys mean identical scalar bars
ColorMapKey = tuple[str, int, float, float, tuple[float, ...]]


@dataclass
class ModelScalarBar:
    actor: vtkScalarBarActor = field(default_factory=vtkScalarBarActor)
    # Blocks colored by this scalar bar
    block_ids: list[int] = field(default_factory=list)


@dataclass
class PointsSizeActor:
    mapper: vtkCompositePolyDataMapper
    actor: vtkActor


@dataclass
class ModelPointsStyle:
    size: float
    visibility: bool
    color: tuple[float, float, float] | None = None
    opacity: float = 1.0
    attribute: BlockStyle | None = None


@dataclass
class EdgesWidthActor:
    mapper: vtkCompositePolyDataMapper
    actor: vtkActor


@dataclass
class ModelEdgesStyle:
    width: float
    visibility: bool
    color: tuple[float, float, float] | None = None
    opacity: float = 1.0
    attribute: BlockStyle | None = None


def style_actor_key(style: ModelPointsStyle | ModelEdgesStyle) -> float:
    # Points actors are split by size, edges actors by width
    return style.size if isinstance(style, ModelPointsStyle) else style.width


@dataclass
class BasemapState:
    """A map under the data: excluded from the data bounds, follows the data clipping."""

    # Its maps and their sources, the source mosaics and the state of each map
    maps: list[tuple[str, list[str]]]
    images: dict[str, np.ndarray]
    layers: Mapping[str, LayerState]
    # Detail only: the base basemap it lies on
    detail_of: str | None = None
    # The georeferenced data it drapes, its drape actor is per scene
    drape_ids: list[str] = field(default_factory=list)
    # Base only: the top surfaces it drapes, for its detail
    draped_surfaces: list[vtkPolyData] = field(default_factory=list)
    # Every visible map (drape), and the visible maps not cropped (flat map around)
    full_texture: vtkTexture | None = None
    around_texture: vtkTexture | None = None


@dataclass
class VtkPipeline:
    """The data side of a data, shared by every scene showing it."""

    reader: vtkXMLReader
    filter: vtkGeometryFilter = field(default_factory=vtkGeometryFilter)
    slice_filter: vtkAppendFilter | None = None
    clipping_filter: vtkExtractGeometry | vtkTableBasedClipDataSet | None = None
    # The planes of clipping_filter, followed by the basemaps lying over this data
    clipping_planes: list[Plane] = field(default_factory=list)
    threshold_filters: list[vtkThreshold] = field(default_factory=list)
    shrink_filter: vtkShrinkFilter | None = None
    explode_factor: float = 0.0
    # The z shifts of each source component at full explosion,
    # with the source time they were computed at
    explode_shifts: tuple[int, dict[int, list[float]]] | None = None
    # Set by apply_basemap: the data is a map under the other data
    basemap: BasemapState | None = None
    block_data_sets: list[vtkDataObject | None] = field(default_factory=list)
    block_geode_ids: list[str] = field(default_factory=list)

    def extract_blocks(self, multiblock: vtkDataObject | None) -> list[vtkDataObject | None]:
        if not isinstance(multiblock, vtkMultiBlockDataSet):
            return []
        blocks: list[vtkDataObject | None] = []
        iterator = multiblock.NewTreeIterator()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            flat_index = iterator.GetCurrentFlatIndex()
            blocks.extend([None] * (flat_index + 1 - len(blocks)))
            blocks[flat_index] = iterator.GetCurrentDataObject()
            iterator.GoToNextItem()
        logger.debug(
            "[extract_blocks] Total slots=%s (None count=%s): %s",
            len(blocks),
            blocks.count(None),
            [(index, type(obj).__name__ if obj else None) for index, obj in enumerate(blocks)],
        )
        return blocks

    def prune_hidden_blocks(
        self,
        dataset: vtkMultiBlockDataSet,
        attributes: vtkCompositeDataDisplayAttributes,
    ) -> vtkMultiBlockDataSet:
        pruned = vtkMultiBlockDataSet()
        pruned.SetNumberOfBlocks(dataset.GetNumberOfBlocks())
        for index in range(dataset.GetNumberOfBlocks()):
            block = dataset.GetBlock(index)
            if block is None:
                continue
            if attributes.GetBlockVisibility(block):
                child = (
                    self.prune_hidden_blocks(block, attributes)
                    if isinstance(block, vtkMultiBlockDataSet)
                    else block
                )
                pruned.SetBlock(index, child)
        return pruned

    def source_components(self) -> dict[int, SourceComponent]:
        components: dict[int, SourceComponent] = {}
        component_type = ""
        iterator = self.reader.GetOutputDataObject(0).NewTreeIterator()
        iterator.VisitOnlyLeavesOff()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            component = iterator.GetCurrentDataObject()
            if isinstance(component, vtkMultiBlockDataSet):
                component_type = iterator.GetCurrentMetaData().Get(vtkCompositeDataSet.NAME())
            elif isinstance(component, vtkDataSet):
                bbox = vtkBoundingBox(component.GetBounds())
                if bbox.IsValid():
                    components[iterator.GetCurrentFlatIndex()] = SourceComponent(
                        component_type, bbox, component
                    )
            iterator.GoToNextItem()
        return components

    @staticmethod
    def overlaps_in_xy(bbox: vtkBoundingBox, other_bbox: vtkBoundingBox) -> bool:
        return all(
            bbox.GetBound(2 * axis) < other_bbox.GetBound(2 * axis + 1)
            and other_bbox.GetBound(2 * axis) < bbox.GetBound(2 * axis + 1)
            for axis in (0, 1)
        )

    @staticmethod
    def stacking_shifts(
        stacked_blocks: dict[int, vtkBoundingBox],
    ) -> dict[int, float]:
        stacked_bbox = vtkBoundingBox()
        for bbox in stacked_blocks.values():
            stacked_bbox.AddBox(bbox)
        vertical_gap = STACKING_GAP_RATIO * stacked_bbox.GetLength(2)
        shifts: dict[int, float] = {}
        for flat_index, bbox in sorted(
            stacked_blocks.items(), key=lambda item: item[1].GetBound(4)
        ):
            shifts[flat_index] = max(
                [0.0]
                + [
                    placed_bbox.GetBound(5) + shifts[placed_index] + vertical_gap - bbox.GetBound(4)
                    for placed_index, placed_bbox in stacked_blocks.items()
                    if placed_index in shifts and VtkPipeline.overlaps_in_xy(bbox, placed_bbox)
                ]
            )
        return shifts

    @staticmethod
    def followed_shift(
        component_bbox: vtkBoundingBox,
        stacked_blocks: dict[int, vtkBoundingBox],
        stacked_shifts: dict[int, float],
    ) -> float:
        center = [0.0, 0.0, 0.0]
        component_bbox.GetCenter(center)
        containing_ids = [
            flat_index
            for flat_index, bbox in stacked_blocks.items()
            if bbox.Contains(component_bbox)
        ] or [
            flat_index for flat_index, bbox in stacked_blocks.items() if bbox.ContainsPoint(center)
        ]
        if not containing_ids:
            return 0.0
        lowest_id = min(
            containing_ids,
            key=lambda flat_index: stacked_blocks[flat_index].GetBound(4),
        )
        return stacked_shifts[lowest_id]

    @staticmethod
    def sampled_points(dataset: vtkDataSet) -> list[tuple[float, float, float]]:
        nb_points = dataset.GetNumberOfPoints()
        if nb_points == 0:
            return []
        step = max(1, nb_points // COMPONENT_SAMPLE_COUNT)
        point_ids = sorted({*range(0, nb_points, step), nb_points - 1})
        return [dataset.GetPoint(point_id) for point_id in point_ids]

    @staticmethod
    def lies_on_block(
        points: list[tuple[float, float, float]],
        locator: vtkStaticPointLocator,
        tolerance: float,
    ) -> bool:
        block = locator.GetDataSet()
        for point in points:
            block_point_id = locator.FindClosestPoint(point)
            if block_point_id < 0 or math.dist(point, block.GetPoint(block_point_id)) > tolerance:
                return False
        return True

    def adjacent_blocks(
        self,
        component: SourceComponent,
        stacked_blocks: dict[int, vtkBoundingBox],
        block_locators: dict[int, vtkStaticPointLocator],
        tolerance: float,
    ) -> list[int]:
        """The blocks the component bounds: its points are points of their mesh."""
        points = self.sampled_points(component.dataset)
        if not points:
            return []
        adjacent_ids: list[int] = []
        for flat_index, bbox in stacked_blocks.items():
            padded_bbox = vtkBoundingBox(bbox)
            padded_bbox.Inflate(tolerance)
            if padded_bbox.Contains(component.bbox) and self.lies_on_block(
                points, block_locators[flat_index], tolerance
            ):
                adjacent_ids.append(flat_index)
        return adjacent_ids

    def component_shifts(self) -> dict[int, list[float]]:
        """The z shifts of each component at full explosion.

        A component bounding blocks moved apart, as a line along two stacked blocks,
        is shown along each of them, so that each block keeps all its boundary.
        """
        source = self.reader.GetOutputDataObject(0)
        source_time = source.GetMTime()
        if self.explode_shifts is not None and self.explode_shifts[0] == source_time:
            return self.explode_shifts[1]
        components = self.source_components()
        stacked_blocks = {
            flat_index: component.bbox
            for flat_index, component in components.items()
            if component.component_type == "blocks"
        }
        stacked_shifts = self.stacking_shifts(stacked_blocks)
        stacked_bbox = vtkBoundingBox()
        for bbox in stacked_blocks.values():
            stacked_bbox.AddBox(bbox)
        tolerance = BLOCK_POINT_TOLERANCE_RATIO * stacked_bbox.GetDiagonalLength()
        block_locators: dict[int, vtkStaticPointLocator] = {}
        for flat_index in stacked_blocks:
            locator = vtkStaticPointLocator()
            locator.SetDataSet(components[flat_index].dataset)
            locator.BuildLocator()
            block_locators[flat_index] = locator
        shifts: dict[int, list[float]] = {}
        for flat_index, component in components.items():
            if flat_index in stacked_shifts:
                shifts[flat_index] = [stacked_shifts[flat_index]]
                continue
            adjacent_ids = self.adjacent_blocks(
                component, stacked_blocks, block_locators, tolerance
            )
            shifts[flat_index] = (
                sorted({stacked_shifts[block_id] for block_id in adjacent_ids})
                if adjacent_ids
                else [self.followed_shift(component.bbox, stacked_blocks, stacked_shifts)]
            )
        self.explode_shifts = (source_time, shifts)
        return shifts

    def explode_blocks(self, dataset: vtkMultiBlockDataSet) -> vtkMultiBlockDataSet:
        return self.translate_blocks(dataset, self.component_shifts())

    def exploded_bounds(self) -> list[float] | None:
        """The bounds of the whole data, unfiltered, at the current explode factor."""
        shifts = self.component_shifts() if self.explode_factor > 0 else {}
        exploded_bbox = vtkBoundingBox()
        for flat_index, component in self.source_components().items():
            for z_shift in shifts.get(flat_index, [0.0]):
                bounds = [component.bbox.GetBound(index) for index in range(6)]
                bounds[4] += z_shift * self.explode_factor
                bounds[5] += z_shift * self.explode_factor
                exploded_bbox.AddBounds(bounds)
        if not exploded_bbox.IsValid():
            return None
        return [exploded_bbox.GetBound(index) for index in range(6)]

    @staticmethod
    def translated(block: vtkDataSet, z_shift: float) -> vtkDataSet:
        if z_shift == 0.0:
            return block
        translation = vtkTransform()
        translation.Translate(0.0, 0.0, z_shift)
        transform_filter = vtkTransformFilter()
        transform_filter.SetInputData(block)
        transform_filter.SetTransform(translation)
        transform_filter.Update()
        return cast("vtkDataSet", transform_filter.GetOutput())

    def translated_copies(self, block: vtkDataSet, z_shifts: list[float]) -> vtkDataSet:
        """The block translated by each shift, all in one dataset to keep its styles."""
        if len(z_shifts) == 1 or not isinstance(block, vtkPolyData):
            return self.translated(block, z_shifts[0] * self.explode_factor)
        copies = vtkAppendPolyData()
        for z_shift in z_shifts:
            copies.AddInputData(self.translated(block, z_shift * self.explode_factor))
        copies.Update()
        return cast("vtkPolyData", copies.GetOutput())

    def translate_blocks(
        self, dataset: vtkMultiBlockDataSet, z_shifts: dict[int, list[float]]
    ) -> vtkMultiBlockDataSet:
        translated_dataset = vtkMultiBlockDataSet()
        translated_dataset.CopyStructure(dataset)
        iterator = dataset.NewTreeIterator()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            block = iterator.GetCurrentDataObject()
            if isinstance(block, vtkDataSet):
                block_shifts = z_shifts.get(iterator.GetCurrentFlatIndex(), [0.0])
                translated_dataset.SetDataSet(iterator, self.translated_copies(block, block_shifts))
            elif block is not None:
                translated_dataset.SetDataSet(iterator, block)
            iterator.GoToNextItem()
        translated_dataset.SetObjectName(dataset.GetObjectName())
        return translated_dataset

    def block_component_types(self) -> dict[int, str]:
        component_types: dict[int, str] = {}
        component_type = ""
        iterator = self.reader.GetOutputDataObject(0).NewTreeIterator()
        iterator.VisitOnlyLeavesOff()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            component = iterator.GetCurrentDataObject()
            if isinstance(component, vtkMultiBlockDataSet):
                component_type = iterator.GetCurrentMetaData().Get(vtkCompositeDataSet.NAME())
            elif component is not None:
                component_types[iterator.GetCurrentFlatIndex()] = component_type
            iterator.GoToNextItem()
        return component_types

    def restore_active_scalars(self, target: vtkDataSet) -> None:
        source = self.reader.GetOutputAsDataSet()
        if active_points := source.GetPointData().GetScalars():
            target.GetPointData().SetActiveScalars(active_points.GetName())
        if active_cells := source.GetCellData().GetScalars():
            target.GetCellData().SetActiveScalars(active_cells.GetName())
