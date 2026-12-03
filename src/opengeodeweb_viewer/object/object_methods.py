import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

# Third party imports
from vtkmodules.vtkCommonCore import (
    VTK_COLOR_MODE_DIRECT_SCALARS,
    reference,
    vtkUnsignedCharArray,
)
from vtkmodules.vtkCommonDataModel import (
    vtkDataSet,
    vtkMultiBlockDataSet,
)
from vtkmodules.vtkFiltersCore import vtkAppendDataSets
from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkMapper,
)

# Local application imports
from opengeodeweb_viewer.vtk_pipeline import HighlightPipeline, VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from vtkmodules.vtkIOXML import vtkXMLReader

    from opengeodeweb_viewer.schema_types import ColorRGB
    from opengeodeweb_viewer.utils_functions import ColorClassProtocol
    from opengeodeweb_viewer.vtk_pipeline import ColorMapKey

logger = logging.getLogger(__name__)

# Share of the gap between the polygons and lines offset factors given to the edges actors
EDGES_DEPTH_FACTOR_SHARE = 0.2


RGB_MAX = 255

Rgb = tuple[float, float, float]


@dataclass
class HighlightColors:
    """The highlight colors of a session, VTK RGB (0-1)."""

    # Some components, a picked cell or point
    color: Rgb
    # The outline of a picked cell
    outline_color: Rgb
    # A whole model highlighted shows each component type in its own color; blocks take surfaces'
    surfaces_color: Rgb
    lines_color: Rgb
    corners_color: Rgb


def vtk_rgb(color: ColorRGB) -> Rgb:
    return (color.red / RGB_MAX, color.green / RGB_MAX, color.blue / RGB_MAX)


_TEAL = (60 / RGB_MAX, 153 / RGB_MAX, 131 / RGB_MAX)
_DARK_TEAL = (31 / RGB_MAX, 89 / RGB_MAX, 77 / RGB_MAX)
# Without colors set by the app, the viewer stays brand-neutral
DEFAULT_HIGHLIGHT_COLORS = HighlightColors(
    color=_TEAL,
    outline_color=_DARK_TEAL,
    surfaces_color=_TEAL,
    lines_color=_DARK_TEAL,
    corners_color=_DARK_TEAL,
)


class _SessionHighlight:
    """The highlight colors set by the app for this viewer, else the defaults."""

    colors = DEFAULT_HIGHLIGHT_COLORS


def set_highlight_colors(colors: HighlightColors) -> None:
    _SessionHighlight.colors = colors


def reset_highlight_colors() -> None:
    _SessionHighlight.colors = DEFAULT_HIGHLIGHT_COLORS


def apply_highlight_colors(actor: vtkActor) -> None:
    """Give actor the session highlight colors."""
    prop = actor.GetProperty()
    prop.SetColor(*_SessionHighlight.colors.color)
    prop.SetEdgeColor(*_SessionHighlight.colors.outline_color)


def _component_type_color(component_type: str) -> Rgb:
    colors = _SessionHighlight.colors
    return {
        "surfaces": colors.surfaces_color,
        "lines": colors.lines_color,
        "corners": colors.corners_color,
    }.get(component_type, colors.surfaces_color)


HIGHLIGHT_COLOR_ARRAY = "highlight_color"


def apply_highlight_style(actor: vtkActor, mapper: vtkDataSetMapper) -> None:
    mapper.ScalarVisibilityOff()
    mapper.SetResolveCoincidentTopologyToPolygonOffset()
    mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(-2, -2)
    prop = actor.GetProperty()
    prop.SetLineWidth(4)
    prop.SetPointSize(15)
    prop.RenderPointsAsSpheresOn()
    prop.LightingOff()
    prop.EdgeVisibilityOn()
    apply_highlight_colors(actor)
    actor.SetMapper(mapper)
    actor.VisibilityOff()
    actor.UseBoundsOff()


def is_whole_model(block_ids: Iterable[int], component_types: Mapping[int, str]) -> bool:
    """Whether the highlighted blocks are every component of the model."""
    return bool(component_types) and component_types.keys() <= set(block_ids)


def _show_whole_components(highlight: HighlightPipeline, append: vtkAppendDataSets) -> None:
    """Outlining each cell of whole components would hide their color."""
    append.Update()
    highlight.mapper.SetInputDataObject(append.GetOutput())
    highlight.actor.GetProperty().EdgeVisibilityOff()


def highlight_whole_components(highlight: HighlightPipeline, blocks: Iterable[vtkDataSet]) -> None:
    """Show some components of a model in the highlight color."""
    append = vtkAppendDataSets()
    for block in blocks:
        append.AddInputData(block)
    highlight.mapper.ScalarVisibilityOff()
    _show_whole_components(highlight, append)


def _with_cell_color(block: vtkDataSet, color: tuple[float, float, float]) -> vtkDataSet:
    """A shallow copy of block whose cells all have color, the block itself left untouched."""
    colored = block.NewInstance()
    colored.ShallowCopy(block)
    colors = vtkUnsignedCharArray()
    colors.SetName(HIGHLIGHT_COLOR_ARRAY)
    colors.SetNumberOfComponents(3)
    colors.SetNumberOfTuples(colored.GetNumberOfCells())
    for component, value in enumerate(color):
        colors.FillComponent(component, round(value * RGB_MAX))
    colored.GetCellData().AddArray(colors)
    return colored


def highlight_whole_model(
    highlight: HighlightPipeline, typed_blocks: Iterable[tuple[vtkDataSet, str]]
) -> None:
    """Show every component of a model, each in the color of its component type."""
    append = vtkAppendDataSets()
    for block, component_type in typed_blocks:
        append.AddInputData(_with_cell_color(block, _component_type_color(component_type)))
    mapper = highlight.mapper
    mapper.ScalarVisibilityOn()
    mapper.SetScalarModeToUseCellFieldData()
    mapper.SelectColorArray(HIGHLIGHT_COLOR_ARRAY)
    mapper.SetColorModeToDirectScalars()
    _show_whole_components(highlight, append)


class VtkObjectView(VtkView):
    def __init__(self) -> None:
        super().__init__()

    def register_dataset(self, data_id: str, name: str, reader: vtkXMLReader) -> None:
        try:
            viewer_data = self.get_viewer_data(data_id)
            file_name = str(viewer_data.viewable_file)

            reader.SetFileName(str(Path(self.DATA_FOLDER_PATH) / data_id / file_name))
            reader.Update()
            data = VtkPipeline(reader, vtkDataSetMapper())
            self.setup_pipeline(data, name)
            self.highlight(data)
            self.add_object(data_id, data)
        except Exception:
            logger.exception("Error registering %s (%s)", data_id, type(self).__name__)
            raise

    def configure_actor(self, pipeline: VtkPipeline) -> None:
        pipeline.mapper.SetColorModeToMapScalars()

    def add_object(self, data_id: str, data: VtkPipeline) -> None:
        self.register_object(data_id, data)
        data.actor.SetMapper(data.mapper)
        self.configure_actor(data)
        data.mapper.SetResolveCoincidentTopologyLineOffsetParameters(1, -0.1)
        data.mapper.SetResolveCoincidentTopologyPolygonOffsetParameters(2, 0)
        data.mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
        data.scalar_bar.VisibilityOff()

        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()
        should_reset_camera = True
        actors = renderer.GetActors()
        actors.InitTraversal()
        while (actor := actors.GetNextItem()) is not None:
            if actor.visibility:
                should_reset_camera = False
        renderer.AddActor(data.actor)
        renderer.AddActor(data.highlight.actor)
        renderer.AddViewProp(data.scalar_bar)
        if should_reset_camera:
            renderer.ResetCamera()
        self.mark_basemaps_dirty([data_id])

    def remove_object(self, data_id: str) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()
        renderer.RemoveActor(pipeline.actor)
        renderer.RemoveActor(pipeline.highlight.actor)
        if pipeline.points_actor is not None:
            renderer.RemoveActor(pipeline.points_actor)
        if pipeline.points_scalar_bar is not None:
            renderer.RemoveViewProp(pipeline.points_scalar_bar)
        for size_actor in pipeline.points_size_actors.values():
            renderer.RemoveActor(size_actor.actor)
        if pipeline.edges_actor is not None:
            renderer.RemoveActor(pipeline.edges_actor)
        for width_actor in pipeline.edges_width_actors.values():
            renderer.RemoveActor(width_actor.actor)
        if pipeline.edges_scalar_bar is not None:
            renderer.RemoveViewProp(pipeline.edges_scalar_bar)
        renderer.RemoveViewProp(pipeline.scalar_bar)
        for scalar_bar in pipeline.scalar_bars.values():
            renderer.RemoveViewProp(scalar_bar.actor)
        if pipeline.basemap is not None and pipeline.basemap.drape_actor is not None:
            renderer.RemoveActor(pipeline.basemap.drape_actor)
        # Before the deregistration: an unknown id always marks them dirty
        self.mark_basemaps_dirty([data_id])
        self.deregister_object(data_id)
        self.update_scalar_bars_layout()

    def set_visibility(self, data_id: str, *, visibility: bool) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        pipeline.visibility = visibility
        pipeline.actor.SetVisibility(visibility)
        self.set_style_actors_visibility(pipeline, visibility=visibility)
        self.mark_basemaps_dirty([data_id])
        if not visibility:
            pipeline.scalar_bar.VisibilityOff()
            for scalar_bar in pipeline.scalar_bars.values():
                scalar_bar.actor.VisibilityOff()
            if pipeline.points_scalar_bar is not None:
                pipeline.points_scalar_bar.VisibilityOff()
            if pipeline.edges_scalar_bar is not None:
                pipeline.edges_scalar_bar.VisibilityOff()
        else:
            if self.maps_scalars(pipeline.mapper):
                pipeline.scalar_bar.VisibilityOn()
            self.update_style_scalar_bars_visibility(pipeline)
        self.update_scalar_bars_layout()

    def set_style_actors_visibility(self, pipeline: VtkPipeline, *, visibility: bool) -> None:
        if pipeline.points_actor is not None:
            pipeline.points_actor.SetVisibility(visibility and pipeline.points_visibility)
        for size_actor in pipeline.points_size_actors.values():
            size_actor.actor.SetVisibility(visibility)
        if pipeline.edges_actor is not None:
            pipeline.edges_actor.SetVisibility(visibility and pipeline.edges_visibility)
        for width_actor in pipeline.edges_width_actors.values():
            width_actor.actor.SetVisibility(visibility)

    def set_opacity(self, data_id: str, opacity: float) -> None:
        actor = self.get_vtk_pipeline(data_id).actor
        actor.GetProperty().SetOpacity(opacity)

    def set_color(self, data_id: str, color: ColorClassProtocol) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        pipeline.mapper.ScalarVisibilityOff()
        actor = pipeline.actor
        actor.GetProperty().SetColor([color.red / 255, color.green / 255, color.blue / 255])
        actor.GetProperty().SetOpacity(color.alpha)
        # Points and edges bars that reused the polygons one now show their own
        pipeline.scalar_bar.VisibilityOff()
        self.update_style_scalar_bars_visibility(pipeline)
        self.update_scalar_bars_layout()

    def set_edges_visibility(self, data_id: str, *, visibility: bool) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_visibility(data_id, visibility=visibility)
            return
        pipeline = self.get_vtk_pipeline(data_id)
        if pipeline.edges_actor is None:
            pipeline.actor.GetProperty().SetEdgeVisibility(visibility)
            return
        pipeline.edges_visibility = visibility
        pipeline.edges_actor.SetVisibility(pipeline.actor.GetVisibility() and visibility)
        self.update_style_scalar_bars_visibility(pipeline)
        self.update_scalar_bars_layout()

    def set_edges_width(self, data_id: str, width: float) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            pipeline.actor.GetProperty().SetLineWidth(width)
            return
        # VTK draws polygon edges with the line width, the edge width property is not rendered
        pipeline.actor.GetProperty().SetLineWidth(width)
        if pipeline.edges_actor is not None:
            pipeline.edges_actor.GetProperty().SetLineWidth(width)

    def set_edges_color(self, data_id: str, color: ColorClassProtocol) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_color(data_id, color)
            return
        pipeline = self.get_vtk_pipeline(data_id)
        rgb = [color.red / 255, color.green / 255, color.blue / 255]
        pipeline.actor.GetProperty().SetEdgeColor(rgb)
        if pipeline.edges_actor is None or pipeline.edges_mapper is None:
            return
        # A constant color replaces the edges attribute and its scalar bar
        pipeline.edges_mapper.ScalarVisibilityOff()
        pipeline.edges_actor.GetProperty().SetColor(rgb)
        pipeline.edges_actor.GetProperty().SetOpacity(color.alpha)
        if pipeline.edges_scalar_bar is not None:
            pipeline.edges_scalar_bar.SetLookupTable(None)
        pipeline.edges_color_map_key = None
        self.update_style_scalar_bars_visibility(pipeline)
        self.update_scalar_bars_layout()

    def set_edges_opacity(self, data_id: str, opacity: float) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_opacity(data_id, opacity)
            return
        pipeline = self.get_vtk_pipeline(data_id)
        if pipeline.edges_actor is not None:
            pipeline.edges_actor.GetProperty().SetOpacity(opacity)

    def set_points_visibility(self, data_id: str, *, visibility: bool) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_visibility(data_id, visibility=visibility)
        else:
            pipeline = self.get_vtk_pipeline(data_id)
            if pipeline.points_actor is not None:
                pipeline.points_visibility = visibility
                pipeline.points_actor.SetVisibility(visibility)
                self.update_style_scalar_bars_visibility(pipeline)
                self.update_scalar_bars_layout()
            else:
                pipeline.actor.GetProperty().SetVertexVisibility(visibility)

    def set_points_size(self, data_id: str, size: float) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        pipeline.actor.GetProperty().SetPointSize(size)
        if pipeline.points_actor is not None:
            pipeline.points_actor.GetProperty().SetPointSize(size)

    def ensure_points_actor(self, pipeline: VtkPipeline) -> vtkActor:
        # Points get their own actor so their scalars stay independent from the polygons
        if pipeline.points_actor is not None:
            return pipeline.points_actor
        mapper = vtkDataSetMapper()
        mapper.SetInputConnection(pipeline.filter.GetOutputPort())
        mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        main_property = pipeline.actor.GetProperty()
        points_property = actor.GetProperty()
        points_property.SetRepresentationToPoints()
        points_property.SetPointSize(main_property.GetPointSize())
        pipeline.points_visibility = bool(main_property.GetVertexVisibility())
        actor.SetVisibility(pipeline.points_visibility)
        main_property.VertexVisibilityOff()
        scalar_bar = vtkScalarBarActor()
        scalar_bar.VisibilityOff()
        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()
        renderer.AddActor(actor)
        renderer.AddViewProp(scalar_bar)
        pipeline.points_mapper = mapper
        pipeline.points_actor = actor
        pipeline.points_scalar_bar = scalar_bar
        return actor

    @staticmethod
    def maps_scalars(mapper: vtkMapper) -> bool:
        # Direct scalars are colors: no lookup table, no scalar bar
        return bool(
            mapper.GetScalarVisibility()
            and mapper.GetColorMode() != VTK_COLOR_MODE_DIRECT_SCALARS
            and mapper.GetLookupTable() is not None
        )

    @staticmethod
    def polygons_color_map_key(pipeline: VtkPipeline) -> ColorMapKey | None:
        mapper = pipeline.mapper
        if not VtkObjectView.maps_scalars(mapper):
            return None
        minimum, maximum = mapper.GetScalarRange()
        return (
            mapper.GetArrayName(),
            mapper.GetArrayComponent(),
            minimum,
            maximum,
            tuple(pipeline.color_map_points),
        )

    def update_style_scalar_bars_visibility(self, pipeline: VtkPipeline) -> None:
        # Points and edges bars show only when no visible bar already holds the same attribute
        visible = bool(pipeline.actor.GetVisibility())
        polygons_key = self.polygons_color_map_key(pipeline)
        points_bar_visible = (
            visible
            and pipeline.points_visibility
            and pipeline.points_color_map_key is not None
            and pipeline.points_color_map_key != polygons_key
        )
        if pipeline.points_scalar_bar is not None:
            pipeline.points_scalar_bar.SetVisibility(points_bar_visible)
        if pipeline.edges_scalar_bar is not None:
            pipeline.edges_scalar_bar.SetVisibility(
                visible
                and pipeline.edges_visibility
                and pipeline.edges_color_map_key is not None
                and pipeline.edges_color_map_key != polygons_key
                and not (
                    points_bar_visible
                    and pipeline.edges_color_map_key == pipeline.points_color_map_key
                )
            )

    @staticmethod
    def match_edges_depth_to_polygons(mapper: vtkMapper) -> None:
        # Edges drawn by their own wireframe actor are lines, and the global offsets push lines
        # back less than polygons: the edges of a surface just behind another one showed through
        # it. A fifth of the way to the polygons' factor removes most of it; from a quarter on,
        # software rasterizers (OSMesa) already z-fight the edges with their own polygons.
        polygon_factor: Any = reference(0.0)
        polygon_units: Any = reference(0.0)
        mapper.GetResolveCoincidentTopologyPolygonOffsetParameters(polygon_factor, polygon_units)
        line_factor: Any = reference(0.0)
        line_units: Any = reference(0.0)
        mapper.GetResolveCoincidentTopologyLineOffsetParameters(line_factor, line_units)
        mapper.SetRelativeCoincidentTopologyLineOffsetParameters(
            EDGES_DEPTH_FACTOR_SHARE * (float(polygon_factor) - float(line_factor)), 0.0
        )

    def ensure_edges_actor(self, pipeline: VtkPipeline) -> vtkActor:
        # Edges get their own actor so their scalars stay independent from the polygons
        if pipeline.edges_actor is not None:
            return pipeline.edges_actor
        mapper = vtkDataSetMapper()
        mapper.SetInputConnection(pipeline.filter.GetOutputPort())
        mapper.ScalarVisibilityOff()
        self.match_edges_depth_to_polygons(mapper)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        main_property = pipeline.actor.GetProperty()
        edges_property = actor.GetProperty()
        edges_property.SetRepresentationToWireframe()
        edges_property.SetLineWidth(main_property.GetLineWidth())
        edges_property.SetColor(*main_property.GetEdgeColor())
        pipeline.edges_visibility = bool(main_property.GetEdgeVisibility())
        actor.SetVisibility(pipeline.actor.GetVisibility() and pipeline.edges_visibility)
        main_property.EdgeVisibilityOff()
        scalar_bar = vtkScalarBarActor()
        scalar_bar.VisibilityOff()
        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()
        renderer.AddActor(actor)
        renderer.AddViewProp(scalar_bar)
        pipeline.edges_mapper = mapper
        pipeline.edges_actor = actor
        pipeline.edges_scalar_bar = scalar_bar
        return actor

    def set_points_color(self, data_id: str, color: ColorClassProtocol) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_color(data_id, color)
            return
        pipeline = self.get_vtk_pipeline(data_id)
        rgb = [color.red / 255, color.green / 255, color.blue / 255]
        pipeline.actor.GetProperty().SetVertexColor(rgb)
        if pipeline.points_actor is None or pipeline.points_mapper is None:
            return
        # A constant color replaces the points attribute and its scalar bar
        pipeline.points_mapper.ScalarVisibilityOff()
        pipeline.points_actor.GetProperty().SetColor(rgb)
        pipeline.points_actor.GetProperty().SetOpacity(color.alpha)
        if pipeline.points_scalar_bar is not None:
            pipeline.points_scalar_bar.SetLookupTable(None)
        pipeline.points_color_map_key = None
        self.update_style_scalar_bars_visibility(pipeline)
        self.update_scalar_bars_layout()

    def set_points_opacity(self, data_id: str, opacity: float) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_opacity(data_id, opacity)
            return
        pipeline = self.get_vtk_pipeline(data_id)
        if pipeline.points_actor is not None:
            pipeline.points_actor.GetProperty().SetOpacity(opacity)

    def set_blocks_visibility(
        self, data_id: str, block_ids: list[int], *, visibility: bool
    ) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        mapper = pipeline.mapper
        if not isinstance(mapper, vtkCompositePolyDataMapper):
            msg = "Mapper is not a vtkCompositePolyDataMapper"
            raise TypeError(msg)
        blocks = pipeline.block_data_sets
        visibility_attributes = mapper.GetCompositeDataDisplayAttributes()
        logger.debug("visibility_attributes=%s", visibility_attributes)
        for block_id in block_ids:
            visibility_attributes.SetBlockVisibility(blocks[block_id], visibility)
        pipeline.update_points_size_actors()
        pipeline.update_edges_width_actors()
        self.mark_basemaps_dirty([data_id])
        dataset = mapper.GetInputDataObject(0, 0)
        if not isinstance(dataset, vtkMultiBlockDataSet):
            return
        # Re-build a pruned dataset for the dedicated pick mapper
        if pipeline.pick_mapper is None:
            pipeline.pick_mapper = vtkCompositePolyDataMapper()
        pipeline.pick_mapper.SetInputDataObject(
            pipeline.prune_hidden_blocks(dataset, visibility_attributes)
        )

    def clear_colors(self, data_id: str) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        mapper = pipeline.mapper
        reader = pipeline.reader
        output = reader.GetOutputDataObject(0)
        if isinstance(output, vtkDataSet):
            output.GetPointData().SetActiveScalars("")
            output.GetCellData().SetActiveScalars("")
        elif isinstance(mapper, vtkCompositePolyDataMapper):
            pipeline.clear_blocks_scalars()
        mapper.ScalarVisibilityOff()
        pipeline.scalar_bar.VisibilityOff()
        for scalar_bar in pipeline.scalar_bars.values():
            scalar_bar.actor.VisibilityOff()
        self.update_scalar_bars_layout()

    def highlight(self, pipeline: VtkPipeline) -> None:
        highlight = pipeline.highlight
        apply_highlight_style(highlight.actor, highlight.mapper)
        if pipeline.filter.GetNumberOfInputConnections(0) == 0:
            pipeline.filter.SetInputConnection(pipeline.reader.GetOutputPort())
        input_port = pipeline.filter.GetOutputPort()
        highlight.selection.AddNode(highlight.selection_node)
        highlight.extract_selection.SetInputConnection(0, input_port)
        highlight.extract_selection.SetInputData(1, highlight.selection)
        highlight.mapper.SetInputConnection(highlight.extract_selection.GetOutputPort())
