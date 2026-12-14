import logging

# Standard library imports
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, TypedDict, cast

# Third party imports
import numpy as np

# Local application imports
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import (
    vtkBoundingBox,
    vtkCompositeDataSet,
    vtkDataObject,
    vtkDataSet,
    vtkMultiBlockDataSet,
    vtkPlane,
    vtkPointSet,
    vtkPolyData,
    vtkSelection,
    vtkSelectionNode,
    vtkStaticPointLocator,
    vtkVector2d,
)
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkFiltersCore import (
    vtkAppendPolyData,
    vtkCellCenters,
    vtkCleanPolyData,
    vtkCutter,
)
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
from vtkmodules.vtkFiltersVerdict import vtkCellSizeFilter
from vtkmodules.vtkRenderingAnnotation import (
    vtkScalarBarActor,
)

# Third party imports
from vtkmodules.vtkRenderingCore import (
    VTK_GET_ARRAY_BY_NAME,
    VTK_SCALAR_MODE_USE_CELL_DATA,
    VTK_SCALAR_MODE_USE_POINT_DATA,
    VTK_SCALAR_MODE_USE_POINT_FIELD_DATA,
    vtkActor,
    vtkColorTransferFunction,
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkFollower,
    vtkMapper,
    vtkPolyDataMapper,
    vtkRenderer,
    vtkTexture,
)
from vtkmodules.vtkRenderingFreeType import vtkVectorText

from opengeodeweb_viewer.utils_functions import (
    ColorClassProtocol,
    create_color_transfer_function,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from opengeodeweb_microservice.database.data_types import (
        ViewerElementsType,
        ViewerObjectType,
    )
    from vtkmodules.vtkCommonExecutionModel import vtkAlgorithm
    from vtkmodules.vtkFiltersCore import vtkAppendFilter, vtkThreshold
    from vtkmodules.vtkIOXML import vtkXMLReader

    from opengeodeweb_viewer.basemap_compose import LayerState
    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane

logger = logging.getLogger(__name__)


# Spatial dimension of the volume cells, as tetrahedra or hexahedra
VOLUME_DIMENSION = 3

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
    # Its drape and the georeferenced data it drapes
    drape_ids: list[str] = field(default_factory=list)
    drape_actor: vtkActor | None = None
    # Base only: the top surfaces it drapes, for its detail
    draped_surfaces: list[vtkPolyData] = field(default_factory=list)
    # Every visible map (drape), and the visible maps not cropped (flat map around)
    full_texture: vtkTexture | None = None
    around_texture: vtkTexture | None = None


@dataclass
class VtkPipeline:
    reader: vtkXMLReader
    mapper: vtkMapper
    filter: vtkGeometryFilter = field(default_factory=vtkGeometryFilter)
    actor: vtkActor = field(default_factory=vtkActor)
    slice_filter: vtkAppendFilter | None = None
    clipping_filter: vtkExtractGeometry | vtkTableBasedClipDataSet | None = None
    # The planes of clipping_filter, followed by the basemaps lying over this data
    clipping_planes: list[Plane] = field(default_factory=list)
    threshold_filters: list[vtkThreshold] = field(default_factory=list)
    shrink_filter: vtkShrinkFilter | None = None
    explode_factor: float = 0.0
    # The displacements of each source component at full explosion,
    # with the source time they were computed at
    explode_shifts: tuple[int, dict[int, list[list[float]]]] | None = None
    # Set by set_visibility: the basemap actors also hide on their own, without forgetting it
    visibility: bool = True
    # Set by apply_basemap: the data is a map under the other data
    basemap: BasemapState | None = None
    highlight: HighlightPipeline = field(default_factory=HighlightPipeline)
    block_data_sets: list[vtkDataObject | None] = field(default_factory=list)
    block_geode_ids: list[str] = field(default_factory=list)
    scalar_bar: vtkScalarBarActor = field(default_factory=vtkScalarBarActor)
    scalar_bars: dict[str, ModelScalarBar] = field(default_factory=dict)
    block_styles: dict[int, BlockStyle] = field(default_factory=dict)
    # One lookup table per block, refilled in place: the composite mapper keys its
    # per-block state on the table address, which a freed table could hand to a new one
    block_lookup_tables: dict[int, vtkColorTransferFunction] = field(default_factory=dict)
    pick_mapper: vtkMapper | None = None
    points_mapper: vtkDataSetMapper | None = None
    points_actor: vtkActor | None = None
    points_scalar_bar: vtkScalarBarActor | None = None
    points_visibility: bool = False
    color_map_points: list[float] = field(default_factory=list)
    # One points actor per distinct size, since point size is an actor property
    points_size_actors: dict[float, PointsSizeActor] = field(default_factory=dict)
    points_block_styles: dict[int, ModelPointsStyle] = field(default_factory=dict)
    edges_mapper: vtkDataSetMapper | None = None
    edges_actor: vtkActor | None = None
    edges_scalar_bar: vtkScalarBarActor | None = None
    edges_visibility: bool = False
    # Attribute shown by the points and edges dedicated scalar bars, None when they have none
    points_color_map_key: ColorMapKey | None = None
    edges_color_map_key: ColorMapKey | None = None
    # One edges actor per distinct width, since line width is an actor property
    edges_width_actors: dict[float, EdgesWidthActor] = field(default_factory=dict)
    edges_block_styles: dict[int, ModelEdgesStyle] = field(default_factory=dict)

    def connect_mappers(self) -> None:
        self.mapper.SetInputConnection(self.filter.GetOutputPort())
        if self.points_mapper is not None:
            self.points_mapper.SetInputConnection(self.filter.GetOutputPort())
        if self.edges_mapper is not None:
            self.edges_mapper.SetInputConnection(self.filter.GetOutputPort())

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
    def block_centroid(dataset: vtkDataSet) -> tuple[list[float], float]:
        """The cell centers weighted by cell volume, or by area without 3D cells, and that weight.

        Without cell volume nor area, it is the bounding box center, of weight 0.
        """
        cell_sizes = vtkCellSizeFilter()
        cell_sizes.SetInputData(dataset)
        cell_sizes.ComputeVertexCountOff()
        cell_sizes.ComputeLengthOff()
        cell_sizes.ComputeSumOff()
        # Volumes weigh 3D cells; areas are only needed without them
        if dataset.GetMaxSpatialDimension() == VOLUME_DIMENSION:
            cell_sizes.ComputeAreaOff()
        # The cell sizes become the data of the cell centers, which skip empty cells
        cell_centers = vtkCellCenters()
        cell_centers.SetInputConnection(cell_sizes.GetOutputPort())
        cell_centers.Update()
        centers = cell_centers.GetOutput()
        if centers.GetNumberOfPoints() > 0:
            center_coordinates = np.asarray(centers.GetPoints().GetData())
            for size_name in ("Volume", "Area"):
                sizes = centers.GetPointData().GetArray(size_name)
                if sizes is None:
                    continue
                weights = np.abs(np.asarray(sizes))
                total_weight = float(weights.sum())
                if total_weight > 0:
                    return [
                        float(coordinate)
                        for coordinate in weights @ center_coordinates / total_weight
                    ], total_weight
        center = [0.0, 0.0, 0.0]
        vtkBoundingBox(dataset.GetBounds()).GetCenter(center)
        return center, 0.0

    @staticmethod
    def radial_displacements(block_datasets: dict[int, vtkDataSet]) -> dict[int, list[float]]:
        """The displacement of each block at full explosion: from the mass center to its centroid.

        The mass center is the mean of the block centroids weighted by their volume, or area,
        so a lone block, or a model whose blocks balance around it, stays in place.
        Exploded at any factor, convex blocks never intersect: two blocks separated by a plane
        move apart along its normal, by the factor times the gap between their centroids.
        """
        centroids = {
            flat_index: VtkPipeline.block_centroid(dataset)
            for flat_index, dataset in block_datasets.items()
        }
        if not centroids:
            return {}
        weights = np.array([weight for _, weight in centroids.values()])
        # Blocks without volume nor area have no mass: they weigh nothing next to the others,
        # and all weigh the same when no block has any
        if weights.sum() <= 0:
            weights = np.ones(len(weights))
        mass_center = weights @ np.array([centroid for centroid, _ in centroids.values()])
        mass_center /= weights.sum()
        return {
            flat_index: [
                coordinate - float(center_coordinate)
                for coordinate, center_coordinate in zip(centroid, mass_center, strict=True)
            ]
            for flat_index, (centroid, _) in centroids.items()
        }

    @staticmethod
    def followed_shift(
        component_bbox: vtkBoundingBox,
        block_bboxes: dict[int, vtkBoundingBox],
        block_displacements: dict[int, list[float]],
    ) -> list[float]:
        center = [0.0, 0.0, 0.0]
        component_bbox.GetCenter(center)
        containing_ids = [
            flat_index for flat_index, bbox in block_bboxes.items() if bbox.Contains(component_bbox)
        ] or [flat_index for flat_index, bbox in block_bboxes.items() if bbox.ContainsPoint(center)]
        if not containing_ids:
            return [0.0, 0.0, 0.0]
        # Any containing block would do: the lowest one only makes the choice stable
        lowest_id = min(
            containing_ids,
            key=lambda flat_index: block_bboxes[flat_index].GetBound(4),
        )
        return list(block_displacements[lowest_id])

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
        block_bboxes: dict[int, vtkBoundingBox],
        block_locators: dict[int, vtkStaticPointLocator],
        tolerance: float,
    ) -> list[int]:
        """The blocks the component bounds: its points are points of their mesh."""
        points = self.sampled_points(component.dataset)
        if not points:
            return []
        adjacent_ids: list[int] = []
        for flat_index, bbox in block_bboxes.items():
            padded_bbox = vtkBoundingBox(bbox)
            padded_bbox.Inflate(tolerance)
            if padded_bbox.Contains(component.bbox) and self.lies_on_block(
                points, block_locators[flat_index], tolerance
            ):
                adjacent_ids.append(flat_index)
        return adjacent_ids

    def component_shifts(self) -> dict[int, list[list[float]]]:
        """The displacements of each component at full explosion.

        A component bounding blocks moved apart, as a line along two adjacent blocks,
        is shown along each of them, so that each block keeps all its boundary.
        """
        source = self.reader.GetOutputDataObject(0)
        source_time = source.GetMTime()
        if self.explode_shifts is not None and self.explode_shifts[0] == source_time:
            return self.explode_shifts[1]
        components = self.source_components()
        block_bboxes = {
            flat_index: component.bbox
            for flat_index, component in components.items()
            if component.component_type == "blocks"
        }
        blocks_bbox = vtkBoundingBox()
        for bbox in block_bboxes.values():
            blocks_bbox.AddBox(bbox)
        block_displacements = self.radial_displacements(
            {flat_index: components[flat_index].dataset for flat_index in block_bboxes}
        )
        tolerance = BLOCK_POINT_TOLERANCE_RATIO * blocks_bbox.GetDiagonalLength()
        block_locators: dict[int, vtkStaticPointLocator] = {}
        for flat_index in block_bboxes:
            locator = vtkStaticPointLocator()
            locator.SetDataSet(components[flat_index].dataset)
            locator.BuildLocator()
            block_locators[flat_index] = locator
        shifts: dict[int, list[list[float]]] = {}
        for flat_index, component in components.items():
            if flat_index in block_displacements:
                shifts[flat_index] = [block_displacements[flat_index]]
                continue
            adjacent_ids = self.adjacent_blocks(component, block_bboxes, block_locators, tolerance)
            # Adjacent blocks sharing an exact displacement draw the component once;
            # nearly equal ones draw it twice, overlapping, which shows the same
            shifts[flat_index] = (
                [
                    list(displacement)
                    for displacement in sorted(
                        {tuple(block_displacements[block_id]) for block_id in adjacent_ids}
                    )
                ]
                if adjacent_ids
                else [self.followed_shift(component.bbox, block_bboxes, block_displacements)]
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
            for displacement in shifts.get(flat_index, [[0.0, 0.0, 0.0]]):
                exploded_bbox.AddBounds(
                    [
                        component.bbox.GetBound(index)
                        + displacement[index // 2] * self.explode_factor
                        for index in range(6)
                    ]
                )
        if not exploded_bbox.IsValid():
            return None
        return [exploded_bbox.GetBound(index) for index in range(6)]

    def use_crs_points(self, array_name: str) -> bool:
        """Move the source blocks holding the point data array onto its coordinates.

        Blocks without the array keep their points. True when at least one block moved.
        """
        source = self.reader.GetOutputDataObject(0)
        if not isinstance(source, vtkMultiBlockDataSet):
            return False
        changed = False
        iterator = source.NewTreeIterator()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            block = iterator.GetCurrentDataObject()
            if isinstance(block, vtkPointSet) and (
                array := block.GetPointData().GetArray(array_name)
            ):
                points = vtkPoints()
                points.SetData(array)
                block.SetPoints(points)
                changed = True
            iterator.GoToNextItem()
        if changed:
            # Cached explode shifts follow the source modification time. Filters do not re-run
            # on their input data changing in place, and a modified reader would read the file
            # again, undoing the new points, so each filter after the reader is marked modified.
            source.Modified()
            for filter_obj in (
                self.slice_filter,
                self.clipping_filter,
                *self.threshold_filters,
                self.shrink_filter,
                self.filter,
            ):
                if filter_obj is not None:
                    filter_obj.Modified()
        return changed

    @staticmethod
    def translated(block: vtkDataSet, displacement: list[float]) -> vtkDataSet:
        if not any(displacement):
            return block
        translation = vtkTransform()
        translation.Translate(*displacement)
        transform_filter = vtkTransformFilter()
        transform_filter.SetInputData(block)
        transform_filter.SetTransform(translation)
        transform_filter.Update()
        return cast("vtkDataSet", transform_filter.GetOutput())

    def scaled(self, displacement: list[float]) -> list[float]:
        return [coordinate * self.explode_factor for coordinate in displacement]

    def translated_copies(self, block: vtkDataSet, displacements: list[list[float]]) -> vtkDataSet:
        """The block translated by each displacement, all in one dataset to keep its styles."""
        if len(displacements) == 1 or not isinstance(block, vtkPolyData):
            return self.translated(block, self.scaled(displacements[0]))
        copies = vtkAppendPolyData()
        for displacement in displacements:
            copies.AddInputData(self.translated(block, self.scaled(displacement)))
        copies.Update()
        return cast("vtkPolyData", copies.GetOutput())

    def translate_blocks(
        self, dataset: vtkMultiBlockDataSet, displacements: dict[int, list[list[float]]]
    ) -> vtkMultiBlockDataSet:
        translated_dataset = vtkMultiBlockDataSet()
        translated_dataset.CopyStructure(dataset)
        iterator = dataset.NewTreeIterator()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            block = iterator.GetCurrentDataObject()
            if isinstance(block, vtkDataSet):
                block_displacements = displacements.get(
                    iterator.GetCurrentFlatIndex(), [[0.0, 0.0, 0.0]]
                )
                translated_dataset.SetDataSet(
                    iterator, self.translated_copies(block, block_displacements)
                )
            elif block is not None:
                translated_dataset.SetDataSet(iterator, block)
            iterator.GoToNextItem()
        translated_dataset.SetObjectName(dataset.GetObjectName())
        return translated_dataset

    def get_block_style(self, block_id: int) -> BlockStyle:
        if block_id not in self.block_styles:
            style = BlockStyle(
                name="",
                attribute_location="point",
                points=[],
                minimum=0.0,
                maximum=1.0,
                item=0,
                no_data_color=None,
            )
            self.block_styles[block_id] = style
        return self.block_styles[block_id]

    def clear_block_scalars(self, block_id: int) -> None:
        if block_id in self.block_styles:
            self.block_styles[block_id]["name"] = ""
        if block_id >= len(self.block_data_sets):
            return
        block = self.block_data_sets[block_id]
        if not isinstance(block, vtkDataSet):
            return
        block.GetPointData().SetActiveScalars("")
        block.GetCellData().SetActiveScalars("")
        if isinstance(self.mapper, vtkCompositePolyDataMapper):
            attributes = self.mapper.GetCompositeDataDisplayAttributes()
            attributes.SetBlockScalarVisibility(block, False)  # noqa: FBT003 VTK API
            attributes.RemoveBlockLookupTable(block)
            attributes.RemoveBlockArrayName(block)
            attributes.RemoveBlockArrayComponent(block)
            attributes.RemoveBlockScalarRange(block)
            attributes.RemoveBlockScalarMode(block)
            attributes.RemoveBlockInterpolateScalarsBeforeMapping(block)

    def clear_blocks_scalars(self) -> None:
        self.block_styles.clear()
        for block_id in range(len(self.block_data_sets)):
            self.clear_block_scalars(block_id)

    def update_block_colors(self, block_id: int) -> None:
        if block_id >= len(self.block_data_sets):
            return
        block = self.block_data_sets[block_id]
        if not isinstance(block, vtkDataSet):
            return
        style = self.get_block_style(block_id)
        if not style["name"]:
            self.clear_block_scalars(block_id)
            return
        is_point = style["attribute_location"] == "point"
        field_data = block.GetPointData() if is_point else block.GetCellData()
        other_field_data = block.GetCellData() if is_point else block.GetPointData()
        scalar_array = field_data.GetArray(style["name"])
        if not scalar_array:
            return
        item = style.get("item", 0)
        no_data_color = style.get("no_data_color")
        if block_id not in self.block_lookup_tables:
            self.block_lookup_tables[block_id] = vtkColorTransferFunction()
        lut = self.block_lookup_tables[block_id]
        source_lut = create_color_transfer_function(
            style["points"], style["minimum"], style["maximum"], item, no_data_color
        )
        lut.DeepCopy(source_lut)
        # DeepCopy leaves the no data color behind
        lut.SetNanColor(source_lut.GetNanColor())
        lut.SetNanOpacity(source_lut.GetNanOpacity())
        field_data.SetActiveScalars(style["name"])
        other_field_data.SetActiveScalars("")
        if isinstance(self.mapper, vtkCompositePolyDataMapper):
            attributes = self.mapper.GetCompositeDataDisplayAttributes()
            attributes.RemoveBlockColor(block)
            attributes.SetBlockLookupTable(block, lut)
            attributes.SetBlockArrayName(block, style["name"])
            attributes.SetBlockArrayComponent(block, item)
            attributes.SetBlockScalarRange(block, vtkVector2d(style["minimum"], style["maximum"]))
            attributes.SetBlockScalarMode(
                block,
                (VTK_SCALAR_MODE_USE_POINT_DATA if is_point else VTK_SCALAR_MODE_USE_CELL_DATA),
            )
            attributes.SetBlockInterpolateScalarsBeforeMapping(block, is_point)
            attributes.SetBlockScalarVisibility(block, True)  # noqa: FBT003 VTK API
        self.mapper.ScalarVisibilityOn()
        self.mapper.SetColorModeToMapScalars()
        self.mapper.InterpolateScalarsBeforeMappingOn()
        self.mapper.Modified()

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

    def update_style_actor_attributes(
        self,
        mapper: vtkCompositePolyDataMapper,
        styles: Mapping[int, ModelPointsStyle | ModelEdgesStyle],
        actor_key: float,
    ) -> None:
        # A block shows in a style actor only when it is visible and its style matches the actor
        main_mapper = cast("vtkCompositePolyDataMapper", self.mapper)
        attributes = main_mapper.GetCompositeDataDisplayAttributes()
        actor_attributes = vtkCompositeDataDisplayAttributes()
        for block_id, block in enumerate(self.block_data_sets):
            if not isinstance(block, vtkDataSet):
                continue
            style = styles.get(block_id)
            block_visibility = not attributes.HasBlockVisibility(
                block
            ) or attributes.GetBlockVisibility(block)
            visible = (
                style is not None
                and style_actor_key(style) == actor_key
                and style.visibility
                and block_visibility
            )
            actor_attributes.SetBlockVisibility(block, visible)
            if not visible or style is None:
                continue
            if style.color is not None:
                actor_attributes.SetBlockColor(block, list(style.color))
            actor_attributes.SetBlockOpacity(block, style.opacity)
            self.set_block_point_attribute(actor_attributes, block, style.attribute)
        mapper.SetCompositeDataDisplayAttributes(actor_attributes)
        mapper.Modified()

    def update_points_size_actors(self) -> None:
        for size, size_actor in self.points_size_actors.items():
            self.update_style_actor_attributes(size_actor.mapper, self.points_block_styles, size)

    def update_edges_width_actors(self) -> None:
        for width, width_actor in self.edges_width_actors.items():
            self.update_style_actor_attributes(width_actor.mapper, self.edges_block_styles, width)

    @staticmethod
    def set_block_point_attribute(
        attributes: vtkCompositeDataDisplayAttributes,
        block: vtkDataSet,
        attribute: BlockStyle | None,
    ) -> None:
        if attribute is None or not block.GetPointData().GetArray(attribute["name"]):
            attributes.SetBlockScalarVisibility(block, False)  # noqa: FBT003 VTK API
            return
        lut = create_color_transfer_function(
            attribute["points"],
            attribute["minimum"],
            attribute["maximum"],
            attribute["item"],
            attribute["no_data_color"],
        )
        # Field data mode keeps the active scalars shared with the polygons untouched
        attributes.SetBlockScalarMode(block, VTK_SCALAR_MODE_USE_POINT_FIELD_DATA)
        attributes.SetBlockArrayAccessMode(block, VTK_GET_ARRAY_BY_NAME)
        attributes.SetBlockArrayName(block, attribute["name"])
        attributes.SetBlockArrayComponent(block, attribute["item"])
        attributes.SetBlockLookupTable(block, lut)
        attributes.SetBlockScalarRange(
            block, vtkVector2d(attribute["minimum"], attribute["maximum"])
        )
        attributes.SetBlockInterpolateScalarsBeforeMapping(block, True)  # noqa: FBT003 VTK API
        attributes.SetBlockScalarVisibility(block, True)  # noqa: FBT003 VTK API

    @staticmethod
    def sync_mapper_display_attributes(
        mapper: vtkCompositePolyDataMapper,
        source_blocks: list[vtkDataObject | None],
        new_blocks: list[vtkDataObject | None],
    ) -> None:
        attributes = mapper.GetCompositeDataDisplayAttributes()
        synced_attributes = vtkCompositeDataDisplayAttributes()
        color_rgb = [0.0, 0.0, 0.0]
        for source_block, destination_block in zip(source_blocks, new_blocks, strict=False):
            if source_block and destination_block:
                if attributes.HasBlockColor(source_block):
                    attributes.GetBlockColor(source_block, color_rgb)
                    synced_attributes.SetBlockColor(destination_block, color_rgb)
                if attributes.HasBlockVisibility(source_block):
                    synced_attributes.SetBlockVisibility(
                        destination_block, attributes.GetBlockVisibility(source_block)
                    )
                if attributes.HasBlockOpacity(source_block):
                    synced_attributes.SetBlockOpacity(
                        destination_block, attributes.GetBlockOpacity(source_block)
                    )
        mapper.SetCompositeDataDisplayAttributes(synced_attributes)

    def sync_block_display_attributes(self, new_blocks: list[vtkDataObject | None]) -> None:
        mapper = cast("vtkCompositePolyDataMapper", self.mapper)
        self.sync_mapper_display_attributes(mapper, self.block_data_sets, new_blocks)
        self.block_data_sets = new_blocks
        self.update_points_size_actors()
        self.update_edges_width_actors()
        for block_id in self.block_styles:
            self.update_block_colors(block_id)

    def restore_active_scalars(self, target: vtkDataSet) -> None:
        source = self.reader.GetOutputAsDataSet()
        if active_points := source.GetPointData().GetScalars():
            target.GetPointData().SetActiveScalars(active_points.GetName())
        if active_cells := source.GetCellData().GetScalars():
            target.GetCellData().SetActiveScalars(active_cells.GetName())

    def sync_composite_pipeline(self, dataset: vtkDataObject) -> None:
        new_blocks = self.extract_blocks(dataset)
        self.sync_block_display_attributes(new_blocks)
        self.mapper.SetInputDataObject(dataset)
        for size_actor in self.points_size_actors.values():
            size_actor.mapper.SetInputDataObject(dataset)
        for width_actor in self.edges_width_actors.values():
            width_actor.mapper.SetInputDataObject(dataset)
        if self.pick_mapper and isinstance(dataset, vtkMultiBlockDataSet):
            mapper = cast("vtkCompositePolyDataMapper", self.mapper)
            attributes = mapper.GetCompositeDataDisplayAttributes()
            self.pick_mapper.SetInputDataObject(self.prune_hidden_blocks(dataset, attributes))
