import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

# Third party imports
from vtkmodules.vtkCommonCore import (
    VTK_COLOR_MODE_DIRECT_SCALARS,
    reference,
)
from vtkmodules.vtkCommonDataModel import (
    vtkMultiBlockDataSet,
)
from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkCompositeDataDisplayAttributes,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkMapper,
)

# Local application imports
from opengeodeweb_viewer.basemap_pipeline import drape_planes, style_basemap_object
from opengeodeweb_viewer.highlight import apply_highlight_style
from opengeodeweb_viewer.viewer import ViewerObject
from opengeodeweb_viewer.vtk_pipeline import VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView, viewer_object_of

if TYPE_CHECKING:
    from vtkmodules.vtkIOXML import vtkXMLReader

    from opengeodeweb_viewer.utils_functions import ColorClassProtocol
    from opengeodeweb_viewer.viewer import Viewer
    from opengeodeweb_viewer.vtk_pipeline import ColorMapKey

logger = logging.getLogger(__name__)

# Share of the gap between the polygons and lines offset factors given to the edges actors
EDGES_DEPTH_FACTOR_SHARE = 0.2


class VtkObjectView(VtkView):
    def __init__(self) -> None:
        super().__init__()

    def register_dataset(self, data_id: str, name: str, reader: vtkXMLReader) -> None:
        try:
            viewer_data = self.get_viewer_data(data_id)
            file_name = str(viewer_data.viewable_file)

            reader.SetFileName(str(Path(self.DATA_FOLDER_PATH) / data_id / file_name))
            reader.Update()
            data = VtkPipeline(reader)
            self.setup_pipeline(data, name)
            self.register_object(data_id, data)
        except Exception:
            logger.exception("Error registering %s (%s)", data_id, type(self).__name__)
            raise

    def configure_actor(self, viewer_object: ViewerObject, data_id: str) -> None:
        if self.get_viewer_data(data_id).viewer_object_type == "image":
            # The scalars are the colors of the image, shown as they are
            viewer_object.mapper.ScalarVisibilityOn()
            viewer_object.mapper.SetColorModeToDirectScalars()
            viewer_object.actor.GetProperty().LightingOff()
            viewer_object.actor.PickableOff()
        else:
            viewer_object.mapper.SetColorModeToMapScalars()

    def add_object(self, viewer: Viewer, data_id: str) -> None:
        if data_id in viewer.objects:
            return
        pipeline = self.get_vtk_pipeline(data_id)
        source_output = pipeline.filter.GetOutputDataObject(0)
        mapper: vtkMapper
        if isinstance(source_output, vtkMultiBlockDataSet):
            mapper = vtkCompositePolyDataMapper()
            mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
        else:
            mapper = vtkDataSetMapper()
        viewer_object = ViewerObject(mapper)
        # No filter yet: the viewer shows the surface extracted at registration
        filters = viewer_object.filters
        filters.filter = pipeline.filter
        if isinstance(source_output, vtkMultiBlockDataSet):
            filters.block_data_sets = pipeline.extract_blocks(source_output)
            mapper.SetInputDataObject(source_output)
        else:
            viewer_object.connect_mappers()
        self.highlight(viewer_object)
        viewer.objects[data_id] = viewer_object
        viewer_object.actor.SetMapper(mapper)
        self.configure_actor(viewer_object, data_id)
        if pipeline.basemap is not None:
            style_basemap_object(pipeline.basemap, viewer_object)
        mapper.SetResolveCoincidentTopologyLineOffsetParameters(1, -0.1)
        mapper.SetResolveCoincidentTopologyPolygonOffsetParameters(2, 0)
        mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
        viewer_object.scalar_bar.VisibilityOff()

        renderer = viewer.renderer
        should_reset_camera = True
        actors = renderer.GetActors()
        actors.InitTraversal()
        while (actor := actors.GetNextItem()) is not None:
            if actor.visibility:
                should_reset_camera = False
        renderer.AddActor(viewer_object.actor)
        renderer.AddActor(viewer_object.highlight.actor)
        renderer.AddViewProp(viewer_object.scalar_bar)
        if should_reset_camera:
            renderer.ResetCamera()
        if pipeline.basemap is not None and drape_planes(viewer, pipeline.basemap):
            # Added under data already clipped in this viewer: cut like it at once
            self.clip_basemap(viewer, data_id)
        self.mark_basemaps_dirty([data_id], viewer)

    def remove_object(self, viewer: Viewer, data_id: str) -> None:
        viewer_object = viewer_object_of(viewer, data_id)
        # Before the data leaves the viewer: exploded there, it lifts the flat map
        self.mark_basemaps_dirty([data_id], viewer)
        del viewer.objects[data_id]
        renderer = viewer.renderer
        renderer.RemoveActor(viewer_object.actor)
        renderer.RemoveActor(viewer_object.highlight.actor)
        if viewer_object.points_actor is not None:
            renderer.RemoveActor(viewer_object.points_actor)
        if viewer_object.vertices_actor is not None:
            renderer.RemoveActor(viewer_object.vertices_actor)
        if viewer_object.points_scalar_bar is not None:
            renderer.RemoveViewProp(viewer_object.points_scalar_bar)
        for size_actor in viewer_object.points_size_actors.values():
            renderer.RemoveActor(size_actor.actor)
        if viewer_object.edges_actor is not None:
            renderer.RemoveActor(viewer_object.edges_actor)
        for width_actor in viewer_object.edges_width_actors.values():
            renderer.RemoveActor(width_actor.actor)
        if viewer_object.edges_scalar_bar is not None:
            renderer.RemoveViewProp(viewer_object.edges_scalar_bar)
        renderer.RemoveViewProp(viewer_object.scalar_bar)
        for scalar_bar in viewer_object.scalar_bars.values():
            renderer.RemoveViewProp(scalar_bar.actor)
        for drape_actor in viewer_object.drape_actors.values():
            renderer.RemoveActor(drape_actor)
        self.update_scalar_bars_layout(viewer)

    def empty_viewer(self, viewer: Viewer) -> None:
        """Take everything related to the data out of a viewer still in use, before the data are
        forgotten."""
        for data_id in list(viewer.objects):
            self.remove_object(viewer, data_id)
        viewer.remove_previews()

    def deregister_dataset(self, data_id: str) -> None:
        # remove_object already lays out the scalar bars and marks the basemaps of each viewer
        # it removes the data from
        for viewer in self.get_viewers().values():
            if data_id in viewer.objects:
                self.remove_object(viewer, data_id)
        self.deregister_object(data_id)

    def viewer_and_object(self, viewer_id: str, data_id: str) -> tuple[Viewer, ViewerObject]:
        viewer = self.get_viewer(viewer_id)
        return viewer, viewer_object_of(viewer, data_id)

    def set_visibility(self, viewer_id: str, data_id: str, *, visibility: bool) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        viewer_object.visibility = visibility
        viewer_object.actor.SetVisibility(visibility)
        self.set_style_actors_visibility(viewer_object, visibility=visibility)
        self.mark_basemaps_dirty([data_id], viewer)
        if not visibility:
            viewer_object.scalar_bar.VisibilityOff()
            for scalar_bar in viewer_object.scalar_bars.values():
                scalar_bar.actor.VisibilityOff()
            if viewer_object.points_scalar_bar is not None:
                viewer_object.points_scalar_bar.VisibilityOff()
            if viewer_object.edges_scalar_bar is not None:
                viewer_object.edges_scalar_bar.VisibilityOff()
        else:
            if self.maps_scalars(viewer_object.mapper):
                viewer_object.scalar_bar.VisibilityOn()
            self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    @staticmethod
    def set_style_actors_visibility(viewer_object: ViewerObject, *, visibility: bool) -> None:
        if viewer_object.vertices_actor is not None and not visibility:
            viewer_object.vertices_actor.VisibilityOff()
        if viewer_object.points_actor is not None:
            viewer_object.points_actor.SetVisibility(visibility and viewer_object.points_visibility)
        for size_actor in viewer_object.points_size_actors.values():
            size_actor.actor.SetVisibility(visibility)
        if viewer_object.edges_actor is not None:
            viewer_object.edges_actor.SetVisibility(visibility and viewer_object.edges_visibility)
        for width_actor in viewer_object.edges_width_actors.values():
            width_actor.actor.SetVisibility(visibility)

    def set_opacity(self, viewer_id: str, data_id: str, opacity: float) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        viewer_object.set_opacity(opacity)
        # The map draped on the data takes its opacity
        self.mark_basemaps_dirty([data_id], viewer)

    def set_color(self, viewer_id: str, data_id: str, color: ColorClassProtocol) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        viewer_object.mapper.ScalarVisibilityOff()
        actor = viewer_object.actor
        actor.GetProperty().SetColor([color.red / 255, color.green / 255, color.blue / 255])
        viewer_object.set_opacity(color.alpha)
        self.mark_basemaps_dirty([data_id], viewer)
        # Points and edges bars that reused the polygons one now show their own
        viewer_object.scalar_bar.VisibilityOff()
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    def set_edges_visibility(self, viewer_id: str, data_id: str, *, visibility: bool) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_visibility(viewer_id, data_id, visibility=visibility)
            return
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        if viewer_object.edges_actor is None:
            viewer_object.actor.GetProperty().SetEdgeVisibility(visibility)
            return
        viewer_object.edges_visibility = visibility
        viewer_object.edges_actor.SetVisibility(viewer_object.actor.GetVisibility() and visibility)
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    def set_edges_width(self, viewer_id: str, data_id: str, width: float) -> None:
        viewer_object = self.get_viewer_object(viewer_id, data_id)
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            viewer_object.actor.GetProperty().SetLineWidth(width)
            return
        # VTK draws polygon edges with the line width, the edge width property is not rendered
        viewer_object.actor.GetProperty().SetLineWidth(width)
        if viewer_object.edges_actor is not None:
            viewer_object.edges_actor.GetProperty().SetLineWidth(width)

    def set_edges_color(self, viewer_id: str, data_id: str, color: ColorClassProtocol) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_color(viewer_id, data_id, color)
            return
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        rgb = [color.red / 255, color.green / 255, color.blue / 255]
        viewer_object.actor.GetProperty().SetEdgeColor(rgb)
        if viewer_object.edges_actor is None or viewer_object.edges_mapper is None:
            return
        # A constant color replaces the edges attribute and its scalar bar
        viewer_object.edges_mapper.ScalarVisibilityOff()
        viewer_object.edges_actor.GetProperty().SetColor(rgb)
        viewer_object.edges_actor.GetProperty().SetOpacity(color.alpha)
        if viewer_object.edges_scalar_bar is not None:
            viewer_object.edges_scalar_bar.SetLookupTable(None)
        viewer_object.edges_color_map_key = None
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    def set_edges_opacity(self, viewer_id: str, data_id: str, opacity: float) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_opacity(viewer_id, data_id, opacity)
            return
        viewer_object = self.get_viewer_object(viewer_id, data_id)
        if viewer_object.edges_actor is not None:
            viewer_object.edges_actor.GetProperty().SetOpacity(opacity)

    def set_points_visibility(self, viewer_id: str, data_id: str, *, visibility: bool) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_visibility(viewer_id, data_id, visibility=visibility)
            return
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        if viewer_object.points_actor is not None:
            viewer_object.points_visibility = visibility
            viewer_object.points_actor.SetVisibility(visibility)
            self.update_style_scalar_bars_visibility(viewer_object)
            self.update_scalar_bars_layout(viewer)
        else:
            viewer_object.actor.GetProperty().SetVertexVisibility(visibility)
            self.mark_basemaps_dirty([data_id], viewer)

    def set_points_size(self, viewer_id: str, data_id: str, size: float) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        viewer_object.actor.GetProperty().SetPointSize(size)
        # The vertices of a surface hidden by its map follow
        self.mark_basemaps_dirty([data_id], viewer)
        if viewer_object.points_actor is not None:
            viewer_object.points_actor.GetProperty().SetPointSize(size)

    @staticmethod
    def ensure_points_actor(viewer: Viewer, viewer_object: ViewerObject) -> vtkActor:
        # Points get their own actor so their scalars stay independent from the polygons
        if viewer_object.points_actor is not None:
            return viewer_object.points_actor
        mapper = vtkDataSetMapper()
        mapper.SetInputConnection(viewer_object.filters.filter.GetOutputPort())
        mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        main_property = viewer_object.actor.GetProperty()
        points_property = actor.GetProperty()
        points_property.SetRepresentationToPoints()
        points_property.SetPointSize(main_property.GetPointSize())
        viewer_object.points_visibility = bool(main_property.GetVertexVisibility())
        actor.SetVisibility(viewer_object.points_visibility)
        main_property.VertexVisibilityOff()
        if viewer_object.vertices_actor is not None:
            viewer_object.vertices_actor.VisibilityOff()
        scalar_bar = vtkScalarBarActor()
        scalar_bar.VisibilityOff()
        viewer.renderer.AddActor(actor)
        viewer.renderer.AddViewProp(scalar_bar)
        viewer_object.points_mapper = mapper
        viewer_object.points_actor = actor
        viewer_object.points_scalar_bar = scalar_bar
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
    def polygons_color_map_key(viewer_object: ViewerObject) -> ColorMapKey | None:
        mapper = viewer_object.mapper
        if not VtkObjectView.maps_scalars(mapper):
            return None
        minimum, maximum = mapper.GetScalarRange()
        return (
            mapper.GetArrayName(),
            mapper.GetArrayComponent(),
            minimum,
            maximum,
            tuple(viewer_object.color_map_points),
        )

    def update_style_scalar_bars_visibility(self, viewer_object: ViewerObject) -> None:
        # Points and edges bars show only when no visible bar already holds the same attribute
        visible = bool(viewer_object.actor.GetVisibility())
        polygons_key = self.polygons_color_map_key(viewer_object)
        points_bar_visible = (
            visible
            and viewer_object.points_visibility
            and viewer_object.points_color_map_key is not None
            and viewer_object.points_color_map_key != polygons_key
        )
        if viewer_object.points_scalar_bar is not None:
            viewer_object.points_scalar_bar.SetVisibility(points_bar_visible)
        if viewer_object.edges_scalar_bar is not None:
            viewer_object.edges_scalar_bar.SetVisibility(
                visible
                and viewer_object.edges_visibility
                and viewer_object.edges_color_map_key is not None
                and viewer_object.edges_color_map_key != polygons_key
                and not (
                    points_bar_visible
                    and viewer_object.edges_color_map_key == viewer_object.points_color_map_key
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

    def ensure_edges_actor(self, viewer: Viewer, viewer_object: ViewerObject) -> vtkActor:
        # Edges get their own actor so their scalars stay independent from the polygons
        if viewer_object.edges_actor is not None:
            return viewer_object.edges_actor
        mapper = vtkDataSetMapper()
        mapper.SetInputConnection(viewer_object.filters.filter.GetOutputPort())
        mapper.ScalarVisibilityOff()
        self.match_edges_depth_to_polygons(mapper)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        main_property = viewer_object.actor.GetProperty()
        edges_property = actor.GetProperty()
        edges_property.SetRepresentationToWireframe()
        edges_property.SetLineWidth(main_property.GetLineWidth())
        edges_property.SetColor(*main_property.GetEdgeColor())
        viewer_object.edges_visibility = bool(main_property.GetEdgeVisibility())
        actor.SetVisibility(viewer_object.actor.GetVisibility() and viewer_object.edges_visibility)
        main_property.EdgeVisibilityOff()
        scalar_bar = vtkScalarBarActor()
        scalar_bar.VisibilityOff()
        viewer.renderer.AddActor(actor)
        viewer.renderer.AddViewProp(scalar_bar)
        viewer_object.edges_mapper = mapper
        viewer_object.edges_actor = actor
        viewer_object.edges_scalar_bar = scalar_bar
        return actor

    def set_points_color(self, viewer_id: str, data_id: str, color: ColorClassProtocol) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_color(viewer_id, data_id, color)
            return
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        rgb = [color.red / 255, color.green / 255, color.blue / 255]
        viewer_object.actor.GetProperty().SetVertexColor(rgb)
        self.mark_basemaps_dirty([data_id], viewer)
        if viewer_object.points_actor is None or viewer_object.points_mapper is None:
            return
        # A constant color replaces the points attribute and its scalar bar
        viewer_object.points_mapper.ScalarVisibilityOff()
        viewer_object.points_actor.GetProperty().SetColor(rgb)
        viewer_object.points_actor.GetProperty().SetOpacity(color.alpha)
        if viewer_object.points_scalar_bar is not None:
            viewer_object.points_scalar_bar.SetLookupTable(None)
        viewer_object.points_color_map_key = None
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    def set_points_opacity(self, viewer_id: str, data_id: str, opacity: float) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_opacity(viewer_id, data_id, opacity)
            return
        viewer_object = self.get_viewer_object(viewer_id, data_id)
        if viewer_object.points_actor is not None:
            viewer_object.points_actor.GetProperty().SetOpacity(opacity)

    def set_blocks_visibility(
        self, viewer_id: str, data_id: str, block_ids: list[int], *, visibility: bool
    ) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        mapper = viewer_object.mapper
        if not isinstance(mapper, vtkCompositePolyDataMapper):
            msg = "Mapper is not a vtkCompositePolyDataMapper"
            raise TypeError(msg)
        blocks = viewer_object.filters.block_data_sets
        visibility_attributes = mapper.GetCompositeDataDisplayAttributes()
        logger.debug("visibility_attributes=%s", visibility_attributes)
        for block_id in block_ids:
            visibility_attributes.SetBlockVisibility(blocks[block_id], visibility)
        viewer_object.update_points_size_actors()
        viewer_object.update_edges_width_actors()
        self.mark_basemaps_dirty([data_id], viewer)
        dataset = mapper.GetInputDataObject(0, 0)
        if not isinstance(dataset, vtkMultiBlockDataSet):
            return
        # Re-build a pruned dataset for the dedicated pick mapper
        if viewer_object.pick_mapper is None:
            viewer_object.pick_mapper = vtkCompositePolyDataMapper()
        viewer_object.pick_mapper.SetInputDataObject(
            pipeline.prune_hidden_blocks(dataset, visibility_attributes)
        )

    def highlight(self, viewer_object: ViewerObject) -> None:
        highlight = viewer_object.highlight
        apply_highlight_style(highlight.actor, highlight.mapper, self.get_highlight_colors())
        input_port = viewer_object.filters.filter.GetOutputPort()
        highlight.selection.AddNode(highlight.selection_node)
        highlight.extract_selection.SetInputConnection(0, input_port)
        highlight.extract_selection.SetInputData(1, highlight.selection)
        highlight.mapper.SetInputConnection(highlight.extract_selection.GetOutputPort())
