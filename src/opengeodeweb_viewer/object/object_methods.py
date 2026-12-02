import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

# Third party imports
from vtkmodules.vtkCommonCore import VTK_COLOR_MODE_DIRECT_SCALARS, reference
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
from opengeodeweb_viewer.scene import SceneObject
from opengeodeweb_viewer.vtk_pipeline import VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView, scene_object_of

if TYPE_CHECKING:
    from vtkmodules.vtkIOXML import vtkXMLReader

    from opengeodeweb_viewer.scene import Scene
    from opengeodeweb_viewer.utils_functions import ColorClassProtocol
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

    def configure_actor(self, scene_object: SceneObject, data_id: str) -> None:
        if self.get_viewer_data(data_id).viewer_object_type == "image":
            # The scalars are the colors of the image, shown as they are
            scene_object.mapper.ScalarVisibilityOn()
            scene_object.mapper.SetColorModeToDirectScalars()
            scene_object.actor.GetProperty().LightingOff()
            scene_object.actor.PickableOff()
        else:
            scene_object.mapper.SetColorModeToMapScalars()

    def add_object(self, scene: Scene, data_id: str) -> None:
        if data_id in scene.objects:
            return
        pipeline = self.get_vtk_pipeline(data_id)
        source_output = pipeline.filter.GetOutputDataObject(0)
        mapper: vtkMapper
        if isinstance(source_output, vtkMultiBlockDataSet):
            mapper = vtkCompositePolyDataMapper()
            mapper.SetCompositeDataDisplayAttributes(vtkCompositeDataDisplayAttributes())
        else:
            mapper = vtkDataSetMapper()
        scene_object = SceneObject(mapper)
        # No filter yet: the output of the scene is the source
        filters = scene_object.filters
        filters.filter.SetInputConnection(pipeline.reader.GetOutputPort())
        filters.filter.Update()
        if isinstance(source_output, vtkMultiBlockDataSet):
            geometry_output = filters.filter.GetOutputDataObject(0)
            geometry_output.SetObjectName(source_output.GetObjectName())
            filters.block_data_sets = pipeline.extract_blocks(geometry_output)
            mapper.SetInputDataObject(geometry_output)
        else:
            scene_object.connect_mappers()
        self.highlight(scene_object)
        scene.objects[data_id] = scene_object
        scene_object.actor.SetMapper(mapper)
        self.configure_actor(scene_object, data_id)
        if pipeline.basemap is not None:
            style_basemap_object(pipeline.basemap, scene_object)
        mapper.SetResolveCoincidentTopologyLineOffsetParameters(1, -0.1)
        mapper.SetResolveCoincidentTopologyPolygonOffsetParameters(2, 0)
        mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
        scene_object.scalar_bar.VisibilityOff()

        renderer = scene.renderer
        should_reset_camera = True
        actors = renderer.GetActors()
        actors.InitTraversal()
        while (actor := actors.GetNextItem()) is not None:
            if actor.visibility:
                should_reset_camera = False
        renderer.AddActor(scene_object.actor)
        renderer.AddActor(scene_object.highlight.actor)
        renderer.AddViewProp(scene_object.scalar_bar)
        if should_reset_camera:
            renderer.ResetCamera()
        if pipeline.basemap is not None and drape_planes(scene, pipeline.basemap):
            # Added under data already clipped in this scene: cut like it at once
            self.clip_basemap(scene, data_id)
        self.mark_basemaps_dirty([data_id])

    def remove_object(self, scene: Scene, data_id: str) -> None:
        scene_object = scene_object_of(scene, data_id)
        del scene.objects[data_id]
        renderer = scene.renderer
        renderer.RemoveActor(scene_object.actor)
        renderer.RemoveActor(scene_object.highlight.actor)
        if scene_object.points_actor is not None:
            renderer.RemoveActor(scene_object.points_actor)
        if scene_object.points_scalar_bar is not None:
            renderer.RemoveViewProp(scene_object.points_scalar_bar)
        for size_actor in scene_object.points_size_actors.values():
            renderer.RemoveActor(size_actor.actor)
        if scene_object.edges_actor is not None:
            renderer.RemoveActor(scene_object.edges_actor)
        for width_actor in scene_object.edges_width_actors.values():
            renderer.RemoveActor(width_actor.actor)
        if scene_object.edges_scalar_bar is not None:
            renderer.RemoveViewProp(scene_object.edges_scalar_bar)
        renderer.RemoveViewProp(scene_object.scalar_bar)
        for scalar_bar in scene_object.scalar_bars.values():
            renderer.RemoveViewProp(scalar_bar.actor)
        if scene_object.drape_actor is not None:
            renderer.RemoveActor(scene_object.drape_actor)
        # Before the deregistration: an unknown id always marks them dirty
        self.mark_basemaps_dirty([data_id])
        self.update_scalar_bars_layout(scene)

    def deregister_dataset(self, data_id: str) -> None:
        # remove_object already lays out the scalar bars of each scene it removes the data from
        for scene in self.get_scenes().values():
            if data_id in scene.objects:
                self.remove_object(scene, data_id)
        self.mark_basemaps_dirty([data_id])
        self.deregister_object(data_id)

    def scene_and_object(self, viewer_id: str, data_id: str) -> tuple[Scene, SceneObject]:
        scene = self.get_scene(viewer_id)
        return scene, scene_object_of(scene, data_id)

    def set_visibility(self, viewer_id: str, data_id: str, *, visibility: bool) -> None:
        scene, scene_object = self.scene_and_object(viewer_id, data_id)
        scene_object.visibility = visibility
        scene_object.actor.SetVisibility(visibility)
        self.set_style_actors_visibility(scene_object, visibility=visibility)
        self.mark_basemaps_dirty([data_id])
        if not visibility:
            scene_object.scalar_bar.VisibilityOff()
            for scalar_bar in scene_object.scalar_bars.values():
                scalar_bar.actor.VisibilityOff()
            if scene_object.points_scalar_bar is not None:
                scene_object.points_scalar_bar.VisibilityOff()
            if scene_object.edges_scalar_bar is not None:
                scene_object.edges_scalar_bar.VisibilityOff()
        else:
            if self.maps_scalars(scene_object.mapper):
                scene_object.scalar_bar.VisibilityOn()
            self.update_style_scalar_bars_visibility(scene_object)
        self.update_scalar_bars_layout(scene)

    @staticmethod
    def set_style_actors_visibility(scene_object: SceneObject, *, visibility: bool) -> None:
        if scene_object.points_actor is not None:
            scene_object.points_actor.SetVisibility(visibility and scene_object.points_visibility)
        for size_actor in scene_object.points_size_actors.values():
            size_actor.actor.SetVisibility(visibility)
        if scene_object.edges_actor is not None:
            scene_object.edges_actor.SetVisibility(visibility and scene_object.edges_visibility)
        for width_actor in scene_object.edges_width_actors.values():
            width_actor.actor.SetVisibility(visibility)

    def set_opacity(self, viewer_id: str, data_id: str, opacity: float) -> None:
        actor = self.get_scene_object(viewer_id, data_id).actor
        actor.GetProperty().SetOpacity(opacity)

    def set_color(self, viewer_id: str, data_id: str, color: ColorClassProtocol) -> None:
        scene, scene_object = self.scene_and_object(viewer_id, data_id)
        scene_object.mapper.ScalarVisibilityOff()
        actor = scene_object.actor
        actor.GetProperty().SetColor([color.red / 255, color.green / 255, color.blue / 255])
        actor.GetProperty().SetOpacity(color.alpha)
        # Points and edges bars that reused the polygons one now show their own
        scene_object.scalar_bar.VisibilityOff()
        self.update_style_scalar_bars_visibility(scene_object)
        self.update_scalar_bars_layout(scene)

    def set_edges_visibility(self, viewer_id: str, data_id: str, *, visibility: bool) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_visibility(viewer_id, data_id, visibility=visibility)
            return
        scene, scene_object = self.scene_and_object(viewer_id, data_id)
        if scene_object.edges_actor is None:
            scene_object.actor.GetProperty().SetEdgeVisibility(visibility)
            return
        scene_object.edges_visibility = visibility
        scene_object.edges_actor.SetVisibility(scene_object.actor.GetVisibility() and visibility)
        self.update_style_scalar_bars_visibility(scene_object)
        self.update_scalar_bars_layout(scene)

    def set_edges_width(self, viewer_id: str, data_id: str, width: float) -> None:
        scene_object = self.get_scene_object(viewer_id, data_id)
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            scene_object.actor.GetProperty().SetLineWidth(width)
            return
        # VTK draws polygon edges with the line width, the edge width property is not rendered
        scene_object.actor.GetProperty().SetLineWidth(width)
        if scene_object.edges_actor is not None:
            scene_object.edges_actor.GetProperty().SetLineWidth(width)

    def set_edges_color(self, viewer_id: str, data_id: str, color: ColorClassProtocol) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_color(viewer_id, data_id, color)
            return
        scene, scene_object = self.scene_and_object(viewer_id, data_id)
        rgb = [color.red / 255, color.green / 255, color.blue / 255]
        scene_object.actor.GetProperty().SetEdgeColor(rgb)
        if scene_object.edges_actor is None or scene_object.edges_mapper is None:
            return
        # A constant color replaces the edges attribute and its scalar bar
        scene_object.edges_mapper.ScalarVisibilityOff()
        scene_object.edges_actor.GetProperty().SetColor(rgb)
        scene_object.edges_actor.GetProperty().SetOpacity(color.alpha)
        if scene_object.edges_scalar_bar is not None:
            scene_object.edges_scalar_bar.SetLookupTable(None)
        scene_object.edges_color_map_key = None
        self.update_style_scalar_bars_visibility(scene_object)
        self.update_scalar_bars_layout(scene)

    def set_edges_opacity(self, viewer_id: str, data_id: str, opacity: float) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "edges":
            self.set_opacity(viewer_id, data_id, opacity)
            return
        scene_object = self.get_scene_object(viewer_id, data_id)
        if scene_object.edges_actor is not None:
            scene_object.edges_actor.GetProperty().SetOpacity(opacity)

    def set_points_visibility(self, viewer_id: str, data_id: str, *, visibility: bool) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_visibility(viewer_id, data_id, visibility=visibility)
            return
        scene, scene_object = self.scene_and_object(viewer_id, data_id)
        if scene_object.points_actor is not None:
            scene_object.points_visibility = visibility
            scene_object.points_actor.SetVisibility(visibility)
            self.update_style_scalar_bars_visibility(scene_object)
            self.update_scalar_bars_layout(scene)
        else:
            scene_object.actor.GetProperty().SetVertexVisibility(visibility)

    def set_points_size(self, viewer_id: str, data_id: str, size: float) -> None:
        scene_object = self.get_scene_object(viewer_id, data_id)
        scene_object.actor.GetProperty().SetPointSize(size)
        if scene_object.points_actor is not None:
            scene_object.points_actor.GetProperty().SetPointSize(size)

    @staticmethod
    def ensure_points_actor(scene: Scene, scene_object: SceneObject) -> vtkActor:
        # Points get their own actor so their scalars stay independent from the polygons
        if scene_object.points_actor is not None:
            return scene_object.points_actor
        mapper = vtkDataSetMapper()
        mapper.SetInputConnection(scene_object.filters.filter.GetOutputPort())
        mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        main_property = scene_object.actor.GetProperty()
        points_property = actor.GetProperty()
        points_property.SetRepresentationToPoints()
        points_property.SetPointSize(main_property.GetPointSize())
        scene_object.points_visibility = bool(main_property.GetVertexVisibility())
        actor.SetVisibility(scene_object.points_visibility)
        main_property.VertexVisibilityOff()
        scalar_bar = vtkScalarBarActor()
        scalar_bar.VisibilityOff()
        scene.renderer.AddActor(actor)
        scene.renderer.AddViewProp(scalar_bar)
        scene_object.points_mapper = mapper
        scene_object.points_actor = actor
        scene_object.points_scalar_bar = scalar_bar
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
    def polygons_color_map_key(scene_object: SceneObject) -> ColorMapKey | None:
        mapper = scene_object.mapper
        if not VtkObjectView.maps_scalars(mapper):
            return None
        minimum, maximum = mapper.GetScalarRange()
        return (
            mapper.GetArrayName(),
            mapper.GetArrayComponent(),
            minimum,
            maximum,
            tuple(scene_object.color_map_points),
        )

    def update_style_scalar_bars_visibility(self, scene_object: SceneObject) -> None:
        # Points and edges bars show only when no visible bar already holds the same attribute
        visible = bool(scene_object.actor.GetVisibility())
        polygons_key = self.polygons_color_map_key(scene_object)
        points_bar_visible = (
            visible
            and scene_object.points_visibility
            and scene_object.points_color_map_key is not None
            and scene_object.points_color_map_key != polygons_key
        )
        if scene_object.points_scalar_bar is not None:
            scene_object.points_scalar_bar.SetVisibility(points_bar_visible)
        if scene_object.edges_scalar_bar is not None:
            scene_object.edges_scalar_bar.SetVisibility(
                visible
                and scene_object.edges_visibility
                and scene_object.edges_color_map_key is not None
                and scene_object.edges_color_map_key != polygons_key
                and not (
                    points_bar_visible
                    and scene_object.edges_color_map_key == scene_object.points_color_map_key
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

    def ensure_edges_actor(self, scene: Scene, scene_object: SceneObject) -> vtkActor:
        # Edges get their own actor so their scalars stay independent from the polygons
        if scene_object.edges_actor is not None:
            return scene_object.edges_actor
        mapper = vtkDataSetMapper()
        mapper.SetInputConnection(scene_object.filters.filter.GetOutputPort())
        mapper.ScalarVisibilityOff()
        self.match_edges_depth_to_polygons(mapper)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        main_property = scene_object.actor.GetProperty()
        edges_property = actor.GetProperty()
        edges_property.SetRepresentationToWireframe()
        edges_property.SetLineWidth(main_property.GetLineWidth())
        edges_property.SetColor(*main_property.GetEdgeColor())
        scene_object.edges_visibility = bool(main_property.GetEdgeVisibility())
        actor.SetVisibility(scene_object.actor.GetVisibility() and scene_object.edges_visibility)
        main_property.EdgeVisibilityOff()
        scalar_bar = vtkScalarBarActor()
        scalar_bar.VisibilityOff()
        scene.renderer.AddActor(actor)
        scene.renderer.AddViewProp(scalar_bar)
        scene_object.edges_mapper = mapper
        scene_object.edges_actor = actor
        scene_object.edges_scalar_bar = scalar_bar
        return actor

    def set_points_color(self, viewer_id: str, data_id: str, color: ColorClassProtocol) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_color(viewer_id, data_id, color)
            return
        scene, scene_object = self.scene_and_object(viewer_id, data_id)
        rgb = [color.red / 255, color.green / 255, color.blue / 255]
        scene_object.actor.GetProperty().SetVertexColor(rgb)
        if scene_object.points_actor is None or scene_object.points_mapper is None:
            return
        # A constant color replaces the points attribute and its scalar bar
        scene_object.points_mapper.ScalarVisibilityOff()
        scene_object.points_actor.GetProperty().SetColor(rgb)
        scene_object.points_actor.GetProperty().SetOpacity(color.alpha)
        if scene_object.points_scalar_bar is not None:
            scene_object.points_scalar_bar.SetLookupTable(None)
        scene_object.points_color_map_key = None
        self.update_style_scalar_bars_visibility(scene_object)
        self.update_scalar_bars_layout(scene)

    def set_points_opacity(self, viewer_id: str, data_id: str, opacity: float) -> None:
        if self.get_viewer_data(data_id).viewer_elements_type == "points":
            self.set_opacity(viewer_id, data_id, opacity)
            return
        scene_object = self.get_scene_object(viewer_id, data_id)
        if scene_object.points_actor is not None:
            scene_object.points_actor.GetProperty().SetOpacity(opacity)

    def set_blocks_visibility(
        self, viewer_id: str, data_id: str, block_ids: list[int], *, visibility: bool
    ) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        scene_object = self.get_scene_object(viewer_id, data_id)
        mapper = scene_object.mapper
        if not isinstance(mapper, vtkCompositePolyDataMapper):
            msg = "Mapper is not a vtkCompositePolyDataMapper"
            raise TypeError(msg)
        blocks = scene_object.filters.block_data_sets
        visibility_attributes = mapper.GetCompositeDataDisplayAttributes()
        logger.debug("visibility_attributes=%s", visibility_attributes)
        for block_id in block_ids:
            visibility_attributes.SetBlockVisibility(blocks[block_id], visibility)
        scene_object.update_points_size_actors()
        scene_object.update_edges_width_actors()
        self.mark_basemaps_dirty([data_id])
        dataset = mapper.GetInputDataObject(0, 0)
        if not isinstance(dataset, vtkMultiBlockDataSet):
            return
        # Re-build a pruned dataset for the dedicated pick mapper
        if scene_object.pick_mapper is None:
            scene_object.pick_mapper = vtkCompositePolyDataMapper()
        scene_object.pick_mapper.SetInputDataObject(
            pipeline.prune_hidden_blocks(dataset, visibility_attributes)
        )

    def _apply_highlight_style(self, actor: vtkActor, mapper: vtkDataSetMapper) -> None:
        mapper.ScalarVisibilityOff()
        mapper.SetResolveCoincidentTopologyToPolygonOffset()
        mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(-2, -2)
        prop = actor.GetProperty()
        prop.SetColor(0.235, 0.6, 0.514)
        prop.SetLineWidth(4)
        prop.SetPointSize(15)
        prop.RenderPointsAsSpheresOn()
        prop.LightingOff()
        prop.EdgeVisibilityOn()
        prop.SetEdgeColor(0.12, 0.35, 0.30)
        actor.SetMapper(mapper)
        actor.VisibilityOff()
        actor.UseBoundsOff()

    def highlight(self, scene_object: SceneObject) -> None:
        highlight = scene_object.highlight
        self._apply_highlight_style(highlight.actor, highlight.mapper)
        input_port = scene_object.filters.filter.GetOutputPort()
        highlight.selection.AddNode(highlight.selection_node)
        highlight.extract_selection.SetInputConnection(0, input_port)
        highlight.extract_selection.SetInputData(1, highlight.selection)
        highlight.mapper.SetInputConnection(highlight.extract_selection.GetOutputPort())
