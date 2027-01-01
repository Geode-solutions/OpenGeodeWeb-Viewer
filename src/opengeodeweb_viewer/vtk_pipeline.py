import logging

# Standard library imports
import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, TypedDict, cast

# Third party imports
import numpy as np

# Local application imports
from vtkmodules.vtkCommonCore import vtkPoints, vtkStringArray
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
)
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkFiltersCore import (
    vtkAppendPolyData,
    vtkCellCenters,
    vtkCleanPolyData,
    vtkCutter,
)
from vtkmodules.vtkFiltersExtraction import (
    vtkExtractSelection,
)
from vtkmodules.vtkFiltersGeneral import (
    vtkContourTriangulator,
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

    from opengeodeweb_microservice.database.data_types import (
        ViewerElementsType,
        ViewerObjectType,
    )
    from vtkmodules.vtkCommonExecutionModel import vtkAlgorithm
    from vtkmodules.vtkIOXML import vtkXMLReader

    from opengeodeweb_viewer.basemap_compose import LayerState
    from opengeodeweb_viewer.utils_functions import (
        ColorClassProtocol,
    )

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
    # The georeferenced data it drapes, its drape actor is per viewer
    drape_ids: list[str] = field(default_factory=list)
    # Every visible map (drape), and the visible maps not cropped (flat map around)
    full_texture: vtkTexture | None = None
    around_texture: vtkTexture | None = None
    # Whether each of these textures shows anything: set by compose
    has_pixels: bool = False
    around_has_pixels: bool = False
    # Whether the first one has no empty pixel, and whether nothing is seen through it
    is_full: bool = False
    is_opaque: bool = False
    # The credit of its sources, drawn in the screenshots
    attribution: str = ""


# The field data the viewables name the CRS of their points in
NATIVE_CRS_FIELD = "OpenGeode_active_CRS"


def _native_crs_dimension(piece: vtkPointSet) -> int | None:
    # The viewables name the CRS of the points they are written in, as CRS<dimension>D_<name>
    names = piece.GetFieldData().GetAbstractArray(NATIVE_CRS_FIELD)
    if not isinstance(names, vtkStringArray) or names.GetNumberOfValues() == 0:
        return None
    match = re.match(r"CRS(\d)D_", names.GetValue(0))
    return int(match.group(1)) if match else None


def crs_points(
    piece: vtkPointSet, native: vtkPoints, dimension: int, crs_name: str
) -> vtkPoints | None:
    """The points of a piece in a CRS, None when the piece has no CRS of that name and dimension.

    The other CRSs are point data arrays with one component per dimension: missing axes are 0.
    The native points stand for the active CRS of their dimension, which assigning may rename.
    """
    array = piece.GetPointData().GetArray(f"CRS{dimension}D_{crs_name}")
    if array is None:
        return native if _native_crs_dimension(piece) == dimension else None
    points = vtkPoints()
    if array.GetNumberOfComponents() == 3:  # noqa: PLR2004 the dimension of the scene
        points.SetData(array)
        return points
    padding = (0.0,) * (3 - array.GetNumberOfComponents())
    points.SetNumberOfPoints(array.GetNumberOfTuples())
    for index in range(array.GetNumberOfTuples()):
        points.SetPoint(index, (*array.GetTuple(index), *padding))
    return points


@dataclass
class VtkPipeline:
    """The data side of a data, shared by every viewer showing it."""

    reader: vtkXMLReader
    filter: vtkGeometryFilter = field(default_factory=vtkGeometryFilter)
    # The displacements of each source component at full explosion,
    # with the source time they were computed at
    explode_shifts: tuple[int, dict[int, list[list[float]]]] | None = None
    # Set by apply_basemap: the data is a map under the other data
    basemap: BasemapState | None = None
    block_geode_ids: list[str] = field(default_factory=list)
    # The points each source piece was read with, by piece id: a displayed CRS replaces them
    native_points: dict[int, tuple[vtkPointSet, vtkPoints]] = field(default_factory=dict)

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

    def explode_blocks(
        self, dataset: vtkMultiBlockDataSet, explode_factor: float
    ) -> vtkMultiBlockDataSet:
        return self.translate_blocks(dataset, self.component_shifts(), explode_factor)

    def exploded_bounds(self, explode_factor: float) -> list[float] | None:
        """The bounds of the whole data, unfiltered, at an explode factor."""
        shifts = self.component_shifts() if explode_factor > 0 else {}
        exploded_bbox = vtkBoundingBox()
        for flat_index, component in self.source_components().items():
            for displacement in shifts.get(flat_index, [[0.0, 0.0, 0.0]]):
                exploded_bbox.AddBounds(
                    [
                        component.bbox.GetBound(index) + displacement[index // 2] * explode_factor
                        for index in range(6)
                    ]
                )
        if not exploded_bbox.IsValid():
            return None
        return [exploded_bbox.GetBound(index) for index in range(6)]

    def display_crs(self, dimension: int, crs_name: str) -> bool:
        """Show the source points in a CRS: the native ones, or the point data array of the CRS.

        Pieces without that CRS keep their points. True when at least one piece changed.
        """
        changed = False
        for piece in self._point_set_pieces():
            native = self.native_points.setdefault(id(piece), (piece, piece.GetPoints()))[1]
            points = crs_points(piece, native, dimension, crs_name)
            if points is not None and points is not piece.GetPoints():
                piece.SetPoints(points)
                changed = True
        if changed:
            # Cached explode shifts follow the source modification time
            self.reader.GetOutputDataObject(0).Modified()
        return changed

    def _point_set_pieces(self) -> list[vtkPointSet]:
        source = self.reader.GetOutputDataObject(0)
        if isinstance(source, vtkPointSet):
            return [source]
        if not isinstance(source, vtkMultiBlockDataSet):
            return []
        pieces: list[vtkPointSet] = []
        iterator = source.NewTreeIterator()
        iterator.InitTraversal()
        while not iterator.IsDoneWithTraversal():
            block = iterator.GetCurrentDataObject()
            if isinstance(block, vtkPointSet):
                pieces.append(block)
            iterator.GoToNextItem()
        return pieces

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

    @staticmethod
    def scaled(displacement: list[float], explode_factor: float) -> list[float]:
        return [coordinate * explode_factor for coordinate in displacement]

    def translated_copies(
        self, block: vtkDataSet, displacements: list[list[float]], explode_factor: float
    ) -> vtkDataSet:
        """The block translated by each displacement, all in one dataset to keep its styles."""
        if len(displacements) == 1 or not isinstance(block, vtkPolyData):
            return self.translated(block, self.scaled(displacements[0], explode_factor))
        copies = vtkAppendPolyData()
        for displacement in displacements:
            copies.AddInputData(self.translated(block, self.scaled(displacement, explode_factor)))
        copies.Update()
        return cast("vtkPolyData", copies.GetOutput())

    def translate_blocks(
        self,
        dataset: vtkMultiBlockDataSet,
        displacements: dict[int, list[list[float]]],
        explode_factor: float,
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
                    iterator, self.translated_copies(block, block_displacements, explode_factor)
                )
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
