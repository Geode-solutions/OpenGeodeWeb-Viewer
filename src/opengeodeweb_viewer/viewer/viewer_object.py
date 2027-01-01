# Standard library imports
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

# Third party imports
from vtkmodules.vtkCommonDataModel import (
    vtkDataObject,
    vtkDataSet,
    vtkDataSetAttributes,
    vtkMultiBlockDataSet,
    vtkPolyData,
    vtkVector2d,
)
from vtkmodules.vtkFiltersCore import vtkAssignAttribute
from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor
from vtkmodules.vtkRenderingCore import (
    VTK_GET_ARRAY_BY_NAME,
    VTK_SCALAR_MODE_USE_CELL_FIELD_DATA,
    VTK_SCALAR_MODE_USE_POINT_FIELD_DATA,
    vtkActor,
    vtkColorTransferFunction,
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkMapper,
)

from opengeodeweb_viewer.utils_functions import create_color_transfer_function

# Local application imports
from opengeodeweb_viewer.viewer.viewer_filters import ViewerFilters
from opengeodeweb_viewer.vtk_pipeline import (
    BlockStyle,
    ColorMapKey,
    EdgesWidthActor,
    HighlightPipeline,
    ModelEdgesStyle,
    ModelPointsStyle,
    ModelScalarBar,
    PointsSizeActor,
    VtkPipeline,
    style_actor_key,
)

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Mapping

# Too low to change a pixel, but not 0: the pickers skip what has no opacity at all
HIDDEN_OPACITY = 1e-6

# The address and the modification time of a surface
type SurfaceVersion = tuple[str, int]
# What a drape was made from: the basemap, the surfaces and the places of the details
type DrapeKey = tuple[Hashable, ...]


def surface_address(surface: vtkDataObject | None) -> str:
    """What tells a surface from the others: Python may wrap the same one in another object."""
    return "" if surface is None else surface.GetAddressAsString("vtkDataObject")


@dataclass
class SharedDrape:
    """A drape on transparent surfaces, where two maps would be more opaque than one: each place
    shows a detail or the base, never both. A map without place there has no actor."""

    base: vtkActor | None
    details: dict[str, vtkActor]
    # The surfaces under the basemap or its details everywhere
    covered: list[vtkPolyData]


@dataclass
class ViewerObject:
    """The render side of a data in one viewer: its data side is the shared VtkPipeline."""

    mapper: vtkMapper
    actor: vtkActor = field(default_factory=vtkActor)
    # Set by set_visibility: the basemap actors also hide on their own, without forgetting it
    visibility: bool = True
    # The filters of the data in this viewer only: the shared data is never filtered
    filters: ViewerFilters = field(default_factory=ViewerFilters)
    highlight: HighlightPipeline = field(default_factory=HighlightPipeline)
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
    # Set by apply_basemap on a basemap: its drape over the georeferenced data,
    # one actor per distinct opacity, since opacity is an actor property
    drape_actors: dict[DrapeKey, vtkActor] = field(default_factory=dict)
    # The drape on opaque surfaces found to be empty: a detail away from them
    empty_drape: DrapeKey | None = None
    # Base only: the top surfaces it drapes in this viewer by opacity, for its detail
    draped_surfaces: dict[float, list[vtkPolyData]] = field(default_factory=dict)
    # Base only: the surfaces the top ones were last searched in, and these top ones
    searched_surfaces: list[tuple[SurfaceVersion, SurfaceVersion]] = field(default_factory=list)
    top_surfaces: list[vtkPolyData] = field(default_factory=list)
    # Base only: its drapes on transparent surfaces, shared with its details
    shared_drapes: dict[DrapeKey, SharedDrape] = field(default_factory=dict)
    # Set by apply_textures: the point array this viewer maps its texture with, the shared
    # data keeps no texture coordinates
    texture_coordinates: vtkAssignAttribute | None = None

    # The opacity chosen for the data, and for the blocks that have their own, by flat index.
    # The actor and the display attributes hold the one drawn, worked out from these
    opacity: float = 1.0
    block_opacities: dict[int, float] = field(default_factory=dict)
    # The blocks that leave their color to the maps covering them: for a mesh, 0 is the whole data
    covered_blocks: set[int] = field(default_factory=set)
    # Draws the vertices of a covered mesh, which its actor would hide too
    vertices_actor: vtkActor | None = None

    def set_opacity(self, opacity: float) -> None:
        self.opacity = opacity
        self._draw_opacities(self.covered_blocks)

    def set_block_opacity(self, block_id: int, opacity: float) -> None:
        self.block_opacities[block_id] = opacity
        self._draw_opacities({block_id})

    def surface_opacities(self, surfaces: Iterable[vtkPolyData]) -> list[float]:
        """The opacities chosen for surfaces of the data as shown, covered or not."""
        blocks = self.filters.block_data_sets
        own = {
            surface_address(blocks[block_id]): opacity
            for block_id, opacity in self.block_opacities.items()
            if block_id < len(blocks)
        }
        return [own.get(surface_address(surface), self.opacity) for surface in surfaces]

    def cover(self, surfaces: Iterable[vtkPolyData]) -> None:
        """Leave the color of these surfaces, and of no other, to the maps covering them. They
        can still be picked, unlike invisible ones."""
        previous = self.covered_blocks
        if isinstance(self.mapper, vtkCompositePolyDataMapper):
            addresses = {surface_address(surface) for surface in surfaces}
            self.covered_blocks = (
                {
                    block_id
                    for block_id, block in enumerate(self.filters.block_data_sets)
                    if surface_address(block) in addresses
                }
                if addresses
                else set()
            )
        else:
            self.covered_blocks = {0} if any(True for _ in surfaces) else set()
        self._draw_opacities(previous | self.covered_blocks)

    def _draw_opacities(self, block_ids: Iterable[int]) -> None:
        """Draw the data and these blocks with their opacity, or none under a map."""
        drawn = self.opacity
        if isinstance(self.mapper, vtkCompositePolyDataMapper):
            attributes = self.mapper.GetCompositeDataDisplayAttributes()
            blocks = self.filters.block_data_sets
            for block_id in block_ids:
                block = blocks[block_id] if block_id < len(blocks) else None
                if block is None:
                    continue
                own = self.block_opacities.get(block_id)
                if block_id in self.covered_blocks and (self.opacity if own is None else own) > 0:
                    attributes.SetBlockOpacity(block, HIDDEN_OPACITY)
                elif own is not None:
                    attributes.SetBlockOpacity(block, own)
                elif attributes.HasBlockOpacity(block):
                    attributes.RemoveBlockOpacity(block)
                self.mapper.Modified()
        else:
            # At 0 nothing is drawn already, and nothing is picked
            hidden = bool(self.covered_blocks) and self.opacity > 0
            if hidden:
                drawn = HIDDEN_OPACITY
            if hidden and self.actor.GetProperty().GetVertexVisibility():
                self._show_vertices()
            elif self.vertices_actor is not None:
                self.vertices_actor.VisibilityOff()
        self.actor.GetProperty().SetOpacity(drawn)

    def _show_vertices(self) -> None:
        if self.vertices_actor is None:
            mapper = vtkDataSetMapper()
            mapper.ScalarVisibilityOff()
            mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
            self.vertices_actor = vtkActor()
            self.vertices_actor.SetMapper(mapper)
            self.vertices_actor.PickableOff()
        self.vertices_actor.GetMapper().SetInputConnection(self.filters.filter.GetOutputPort())
        main_property = self.actor.GetProperty()
        vertices_property = self.vertices_actor.GetProperty()
        vertices_property.DeepCopy(main_property)
        vertices_property.SetOpacity(self.opacity)
        vertices_property.SetRepresentationToPoints()
        vertices_property.VertexVisibilityOff()
        vertices_property.EdgeVisibilityOff()
        vertices_property.SetColor(*main_property.GetVertexColor())
        self.vertices_actor.VisibilityOn()

    def set_texture_coordinates(self, array_name: str) -> None:
        texture_coordinates = vtkAssignAttribute()
        texture_coordinates.Assign(
            array_name, vtkDataSetAttributes.TCOORDS, vtkAssignAttribute.POINT_DATA
        )
        self.texture_coordinates = texture_coordinates
        self.connect_mappers()

    def connect_mappers(self) -> None:
        output_port = self.filters.filter.GetOutputPort()
        if self.texture_coordinates is None:
            self.mapper.SetInputConnection(output_port)
        else:
            self.texture_coordinates.SetInputConnection(output_port)
            self.mapper.SetInputConnection(self.texture_coordinates.GetOutputPort())
        if self.points_mapper is not None:
            self.points_mapper.SetInputConnection(output_port)
        if self.edges_mapper is not None:
            self.edges_mapper.SetInputConnection(output_port)
        if self.vertices_actor is not None:
            self.vertices_actor.GetMapper().SetInputConnection(output_port)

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
        if block_id >= len(self.filters.block_data_sets):
            return
        block = self.filters.block_data_sets[block_id]
        if not isinstance(block, vtkDataSet):
            return
        if isinstance(self.mapper, vtkCompositePolyDataMapper):
            attributes = self.mapper.GetCompositeDataDisplayAttributes()
            attributes.SetBlockScalarVisibility(block, False)  # noqa: FBT003 VTK API
            attributes.RemoveBlockLookupTable(block)
            attributes.RemoveBlockArrayAccessMode(block)
            attributes.RemoveBlockArrayName(block)
            attributes.RemoveBlockArrayComponent(block)
            attributes.RemoveBlockScalarRange(block)
            attributes.RemoveBlockScalarMode(block)
            attributes.RemoveBlockInterpolateScalarsBeforeMapping(block)

    def clear_blocks_scalars(self) -> None:
        self.block_styles.clear()
        for block_id in range(len(self.filters.block_data_sets)):
            self.clear_block_scalars(block_id)

    def update_block_colors(self, block_id: int) -> None:
        if block_id >= len(self.filters.block_data_sets):
            return
        block = self.filters.block_data_sets[block_id]
        if not isinstance(block, vtkDataSet):
            return
        style = self.get_block_style(block_id)
        if not style["name"]:
            self.clear_block_scalars(block_id)
            return
        is_point = style["attribute_location"] == "point"
        field_data = block.GetPointData() if is_point else block.GetCellData()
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
        if isinstance(self.mapper, vtkCompositePolyDataMapper):
            attributes = self.mapper.GetCompositeDataDisplayAttributes()
            attributes.RemoveBlockColor(block)
            attributes.SetBlockLookupTable(block, lut)
            # Field data mode colours by name: the shared block active scalars stay untouched
            attributes.SetBlockArrayAccessMode(block, VTK_GET_ARRAY_BY_NAME)
            attributes.SetBlockArrayName(block, style["name"])
            attributes.SetBlockArrayComponent(block, item)
            attributes.SetBlockScalarRange(block, vtkVector2d(style["minimum"], style["maximum"]))
            attributes.SetBlockScalarMode(
                block,
                (
                    VTK_SCALAR_MODE_USE_POINT_FIELD_DATA
                    if is_point
                    else VTK_SCALAR_MODE_USE_CELL_FIELD_DATA
                ),
            )
            attributes.SetBlockInterpolateScalarsBeforeMapping(block, is_point)
            attributes.SetBlockScalarVisibility(block, True)  # noqa: FBT003 VTK API
        self.mapper.ScalarVisibilityOn()
        self.mapper.SetColorModeToMapScalars()
        self.mapper.InterpolateScalarsBeforeMappingOn()
        self.mapper.Modified()

    def color_by_array(self, name: str, item: int, *, is_point: bool) -> None:
        """Colour a plain mapper by name: the shared data active scalars stay untouched."""
        self.mapper.ScalarVisibilityOn()
        if is_point:
            self.mapper.SetScalarModeToUsePointFieldData()
        else:
            self.mapper.SetScalarModeToUseCellFieldData()
        self.mapper.ColorByArrayComponent(name, item)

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
        for block_id, block in enumerate(self.filters.block_data_sets):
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

    def sync_block_display_attributes(
        self,
        source_blocks: list[vtkDataObject | None],
        new_blocks: list[vtkDataObject | None],
    ) -> None:
        mapper = cast("vtkCompositePolyDataMapper", self.mapper)
        self.sync_mapper_display_attributes(mapper, source_blocks, new_blocks)

    def update_block_actors(self) -> None:
        self.update_points_size_actors()
        self.update_edges_width_actors()
        for block_id in self.block_styles:
            self.update_block_colors(block_id)

    def set_composite_input(self, pipeline: VtkPipeline, dataset: vtkDataObject) -> None:
        self.mapper.SetInputDataObject(dataset)
        for size_actor in self.points_size_actors.values():
            size_actor.mapper.SetInputDataObject(dataset)
        for width_actor in self.edges_width_actors.values():
            width_actor.mapper.SetInputDataObject(dataset)
        if self.pick_mapper and isinstance(dataset, vtkMultiBlockDataSet):
            mapper = cast("vtkCompositePolyDataMapper", self.mapper)
            attributes = mapper.GetCompositeDataDisplayAttributes()
            self.pick_mapper.SetInputDataObject(pipeline.prune_hidden_blocks(dataset, attributes))


def sync_composite_pipeline(
    pipeline: VtkPipeline, viewer_object: ViewerObject, dataset: vtkDataObject
) -> None:
    """Swap the blocks of the data in a viewer, keeping the block styles of this viewer."""
    new_blocks = pipeline.extract_blocks(dataset)
    viewer_object.sync_block_display_attributes(viewer_object.filters.block_data_sets, new_blocks)
    viewer_object.filters.block_data_sets = new_blocks
    viewer_object.update_block_actors()
    viewer_object.set_composite_input(pipeline, dataset)
