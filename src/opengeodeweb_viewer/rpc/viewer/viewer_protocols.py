# Standard library imports
import math
from pathlib import Path
from typing import Any

from opengeodeweb_microservice.schemas import get_schemas_dict
from vtkmodules.vtkCommonCore import reference, vtkPoints, vtkUnsignedCharArray
from vtkmodules.vtkCommonDataModel import (
    vtkBoundingBox,
    vtkCellArray,
    vtkCompositeDataSet,
    vtkDataSet,
    vtkPolyData,
)
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackball
from vtkmodules.vtkInteractionWidgets import vtkOrientationMarkerWidget

# Third party imports
from vtkmodules.vtkIOImage import vtkJPEGWriter, vtkPNGWriter
from vtkmodules.vtkRenderingAnnotation import (
    vtkAxesActor,
    vtkCubeAxesActor,
    vtkScalarBarActor,
)
from vtkmodules.vtkRenderingCore import (
    vtkAbstractMapper,
    vtkActor,
    vtkCellPicker,
    vtkCompositePolyDataMapper,
    vtkDataSetMapper,
    vtkPropPicker,
    vtkRenderer,
    vtkWindowToImageFilter,
    vtkWorldPointPicker,
)
from vtkmodules.vtkRenderingUI import vtkGenericRenderWindowInteractor

from opengeodeweb_viewer.object.object_methods import VtkObjectView
from opengeodeweb_viewer.orientation_marker import NO_MARKER, build_marker, style_marker
from opengeodeweb_viewer.rpc.viewer import schemas
from opengeodeweb_viewer.rpc.viewer.schemas.explode import ExplodedBound
from opengeodeweb_viewer.scene import Scene
from opengeodeweb_viewer.text_style import TextStyle
from opengeodeweb_viewer.typed_rpc import typed_rpc

# Local application imports
from opengeodeweb_viewer.vtk_pipeline import ClippingPlanePreview, RulerPipeline

MIN_CLOSED_CURVE_POINTS = 2
MIN_SURFACE_POINTS = 3


class VtkViewerView(VtkObjectView):
    viewer_prefix = "opengeodeweb_viewer.viewer."
    viewer_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(self) -> None:
        super().__init__()
        self._preview_actor: vtkActor | None = None
        self._clipping_plane_previews: list[ClippingPlanePreview] = []

    @typed_rpc(viewer_prefix, schemas.create_scene_route)
    def create_scene(self, params: schemas.CreateScene) -> schemas.CreateSceneResponse:
        scenes = self.get_scenes()
        if params.scene_id in scenes:
            raise ValueError(
                {
                    "code": 409,
                    "name": "Conflict",
                    "description": f"Scene {params.scene_id} already exists",
                }
            )
        scene = Scene.create(params.scene_id, self.getApplication().GetObjectIdMap())
        scenes[params.scene_id] = scene
        return schemas.CreateSceneResponse(view_id=scene.view_id)

    @typed_rpc(viewer_prefix, schemas.delete_scene_route)
    def delete_scene(self, params: schemas.DeleteScene) -> schemas.DeleteSceneResponse:
        # The data pipelines stay in the db: only the scene and its objects go
        self.get_scene(params.scene_id).dispose()
        del self.get_scenes()[params.scene_id]
        return schemas.DeleteSceneResponse()

    @typed_rpc(viewer_prefix, schemas.add_to_scene_route)
    def add_to_scene(self, params: schemas.AddToScene) -> schemas.AddToSceneResponse:
        self.add_object(self.get_scene(params.scene_id), params.id)
        return schemas.AddToSceneResponse()

    @typed_rpc(viewer_prefix, schemas.remove_from_scene_route)
    def remove_from_scene(self, params: schemas.RemoveFromScene) -> schemas.RemoveFromSceneResponse:
        self.remove_object(self.get_scene(params.scene_id), params.id)
        return schemas.RemoveFromSceneResponse()

    @typed_rpc(viewer_prefix, schemas.reset_visualization_route)
    def reset_visualization(
        self, _params: schemas.ResetVisualization
    ) -> schemas.ResetVisualizationResponse:
        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()
        renderer.RemoveAllViewProps()
        self._clipping_plane_previews = []

        grid_scale = vtkCubeAxesActor()
        grid_scale.SetCamera(renderer.GetActiveCamera())
        grid_scale.DrawXGridlinesOn()
        grid_scale.DrawYGridlinesOn()
        grid_scale.DrawZGridlinesOn()
        grid_scale.SetGridLineLocation(grid_scale.VTK_GRID_LINES_FURTHEST)
        grid_scale.SetFlyModeToOuterEdges()
        grid_scale.SetXTitle("X")
        grid_scale.SetYTitle("Y")
        grid_scale.SetZTitle("Z")

        grid_scale.VisibilityOff()
        self.set_grid_scale(grid_scale)

        renderer.AddActor(grid_scale)

        render_window_interactor = vtkGenericRenderWindowInteractor()
        render_window_interactor.SetRenderWindow(render_window)
        style = vtkInteractorStyleTrackball()
        render_window_interactor.SetInteractorStyle(style)
        render_window_interactor.EnableRenderOff()
        widget = vtkOrientationMarkerWidget()
        widget.SetInteractor(render_window_interactor)
        widget.SetViewport(0.8, 0.0, 1, 0.2)
        axes = vtkAxesActor()
        widget.SetOrientationMarker(axes)
        widget.EnabledOn()
        widget.InteractiveOff()

        self.set_axes(axes)
        self.set_widget(widget)
        ruler = RulerPipeline()
        ruler.add_to_renderer(renderer)
        self.set_ruler(ruler)

        self.set_scene_text_style(TextStyle())
        self.apply_scene_text_style()

        renderer.SetBackground([180 / 255, 180 / 255, 180 / 255])

        renderer.ResetCamera()
        return schemas.ResetVisualizationResponse()

    @typed_rpc(viewer_prefix, schemas.set_background_color_route)
    def set_background_color(
        self, params: schemas.SetBackgroundColor
    ) -> schemas.SetBackgroundColorResponse:
        color = params.color
        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()

        renderer.SetBackground([color.red / 255, color.green / 255, color.blue / 255])
        return schemas.SetBackgroundColorResponse()

    @typed_rpc(viewer_prefix, schemas.set_text_style_route)
    def update_text_style(self, params: schemas.SetTextStyle) -> schemas.SetTextStyleResponse:
        color = params.color
        self.set_scene_text_style(
            TextStyle(
                color=(color.red, color.green, color.blue),
                font_family=params.font_family.value,
                opacity=params.opacity,
            )
        )
        self.apply_scene_text_style()
        return schemas.SetTextStyleResponse()

    @typed_rpc(viewer_prefix, schemas.set_orientation_widget_route)
    def update_orientation_widget(
        self, params: schemas.SetOrientationWidget
    ) -> schemas.SetOrientationWidgetResponse:
        widget = self.get_widget()
        if widget is None:
            return schemas.SetOrientationWidgetResponse()
        visibility = widget.GetOrientationMarker().GetVisibility()
        widget.EnabledOff()
        if params.marker.value == NO_MARKER:
            # The front draws its own marker. Disabling the widget hides the current marker and
            # resets its visibility flag: restore it, so axes toggles keep applying to it until
            # a VTK marker is requested again
            widget.GetOrientationMarker().SetVisibility(visibility)
            return schemas.SetOrientationWidgetResponse()
        marker = build_marker(params.marker.value)
        style_marker(marker, self.get_scene_text_style())
        widget.SetOrientationMarker(marker)
        widget.EnabledOn()
        widget.InteractiveOff()
        marker.SetVisibility(visibility)
        return schemas.SetOrientationWidgetResponse()

    @typed_rpc(viewer_prefix, schemas.reset_camera_route)
    def reset_camera(self, _params: schemas.ResetCamera) -> schemas.ResetCameraResponse:
        render_window = self.getView("-1")
        render_window.GetRenderers().GetFirstRenderer().ResetCamera()
        return schemas.ResetCameraResponse()

    @typed_rpc(viewer_prefix, schemas.take_screenshot_route)
    def take_screenshot(self, params: schemas.TakeScreenshot) -> schemas.TakeScreenshotResponse:
        render_window = self.getView("-1")

        w2if = vtkWindowToImageFilter()
        include_background = params.include_background
        if not include_background:
            render_window.SetAlphaBitPlanes(1)
            w2if.SetInputBufferTypeToRGBA()
        else:
            render_window.SetAlphaBitPlanes(0)
            w2if.SetInputBufferTypeToRGB()

        original_size = tuple(render_window.GetSize())
        target_size = (
            (params.width, params.height) if params.width and params.height else original_size
        )
        resized = target_size != original_size
        try:
            if resized:
                render_window.SetSize(*target_size)
            render_window.Render()

            w2if.SetInput(render_window)
            w2if.ReadFrontBufferOff()
            w2if.Update()
            output_extension = params.output_extension
            writer: vtkPNGWriter | vtkJPEGWriter
            if output_extension == schemas.take_screenshot.OutputExtension.PNG:
                writer = vtkPNGWriter()
            elif output_extension == schemas.take_screenshot.OutputExtension.JPG:
                if not include_background:
                    msg = "output_extension not supported with background"
                    raise ValueError(msg)
                writer = vtkJPEGWriter()
            else:
                msg = "output_extension not supported"
                raise ValueError(msg)

            new_filename = params.filename + "." + output_extension.value
            file_path = Path(self.DATA_FOLDER_PATH) / new_filename
            writer.SetFileName(str(file_path))
            writer.SetInputConnection(w2if.GetOutputPort())
            writer.Write()
        finally:
            if resized:
                render_window.SetSize(*original_size)
                render_window.Render()

        file_content = file_path.read_bytes()

        return schemas.TakeScreenshotResponse(blob=file_content)

    @typed_rpc(viewer_prefix, schemas.update_data_route)
    def update_data(self, params: schemas.UpdateData) -> schemas.UpdateDataResponse:
        data = self.get_vtk_pipeline(params.id)
        reader = data.reader
        reader.Update()
        mapper = data.mapper
        tag: Any = reference(0)
        output = reader.GetOutputDataObject(0)
        if not isinstance(output, vtkDataSet):
            msg = "Output is not a vtkDataSet"
            raise TypeError(msg)

        scalars = vtkAbstractMapper.GetAbstractScalars(
            output,
            mapper.GetScalarMode(),
            mapper.GetArrayAccessMode(),
            mapper.GetArrayId(),
            mapper.GetArrayName(),
            tag,
        )
        mapper.SetScalarRange(scalars.GetRange())
        return schemas.UpdateDataResponse()

    @typed_rpc(viewer_prefix, schemas.get_point_position_route)
    def get_point_position(
        self, params: schemas.GetPointPosition
    ) -> schemas.GetPointPositionResponse:
        renderer = self.get_renderer()
        # If clicking on an object
        prop_picker = vtkPropPicker()
        if prop_picker.Pick(params.x, params.y, 0.0, renderer):
            ppos = prop_picker.GetPickPosition()
            return schemas.GetPointPositionResponse(x=ppos[0], y=ppos[1], z=ppos[2])
        # WorldPicker if notclicking on an object
        world_picker = vtkWorldPointPicker()
        world_picker.Pick([params.x, params.y, 0.0], renderer)
        ppos = world_picker.GetPickPosition()
        return schemas.GetPointPositionResponse(x=ppos[0], y=ppos[1], z=ppos[2])

    @typed_rpc(viewer_prefix, schemas.pick_colormap_route)
    def pick_colormap(self, params: schemas.PickColormap) -> schemas.PickColormapResponse:

        render_window = self.getView("-1")
        size = render_window.GetSize()
        nx = params.x / size[0]
        ny = 1.0 - (params.y / size[1])

        for data_id, pipeline in self.get_data_base().items():
            # A model has one scalar bar per attribute, each coloring some of its blocks
            if isinstance(pipeline.mapper, vtkCompositePolyDataMapper):
                for scalar_bar in pipeline.scalar_bars.values():
                    if self.is_scalar_bar_clicked(scalar_bar.actor, nx, ny):
                        return schemas.PickColormapResponse(
                            data_id=data_id, block_ids=scalar_bar.block_ids
                        )
            elif self.is_scalar_bar_clicked(pipeline.scalar_bar, nx, ny):
                return schemas.PickColormapResponse(data_id=data_id)

        return schemas.PickColormapResponse()

    @staticmethod
    def is_scalar_bar_clicked(bar: vtkScalarBarActor, nx: float, ny: float) -> bool:
        if not bar.GetVisibility() or bar.GetLookupTable() is None:
            return False
        bx, by = bar.GetPositionCoordinate().GetValue()[:2]
        return bool(bx <= nx <= bx + bar.GetWidth() and by <= ny <= by + bar.GetHeight())

    def compute_epsilon(self, renderer: vtkRenderer, z: float) -> float:
        renderer.SetDisplayPoint(0, 0, z)
        renderer.DisplayToWorld()
        window_lower_left = renderer.GetWorldPoint()
        size = renderer.GetRenderWindow().GetSize()
        renderer.SetDisplayPoint(size[0], size[1], z)
        renderer.DisplayToWorld()
        window_upper_right = renderer.GetWorldPoint()
        epsilon: float = 0.0
        for i in range(3):
            epsilon += (window_upper_right[i] - window_lower_left[i]) * (
                window_upper_right[i] - window_lower_left[i]
            )
        return math.sqrt(epsilon) * 0.0125

    @typed_rpc(viewer_prefix, schemas.picked_ids_route)
    def picked_ids(self, params: schemas.PickedIDS) -> schemas.PickedIDSResponse:
        picker = vtkCellPicker(tolerance=0.005)
        # Retrieve all actors under the clicked coordinates
        actors, flat_index = self.pick_actors_under_coordinate(
            params.ids, params.x, params.y, picker
        )
        # Filter pipeline IDs whose actors are in the picked list
        array_ids = [
            data_id for data_id in params.ids if self.get_vtk_pipeline(data_id).actor in actors
        ]
        if not array_ids:
            return schemas.PickedIDSResponse(array_ids=[])
        viewer_id = flat_index if flat_index != -1 else None
        return schemas.PickedIDSResponse(array_ids=array_ids, viewer_id=viewer_id)

    @typed_rpc(viewer_prefix, schemas.grid_scale_route)
    def toggle_grid_scale(self, params: schemas.GridScale) -> schemas.GridScaleResponse:
        grid_scale = self.get_grid_scale()
        if grid_scale is not None:
            grid_scale.SetVisibility(params.visibility)
        return schemas.GridScaleResponse()

    @typed_rpc(viewer_prefix, schemas.axes_route)
    def toggle_axes(self, params: schemas.Axes) -> schemas.AxesResponse:
        widget = self.get_widget()
        if widget is not None:
            widget.GetOrientationMarker().SetVisibility(params.visibility)
        return schemas.AxesResponse()

    @typed_rpc(viewer_prefix, schemas.update_camera_route)
    def update_camera(self, params: schemas.UpdateCamera) -> schemas.UpdateCameraResponse:
        camera_options = params.camera_options

        render_window = self.getView("-1")
        camera = render_window.GetRenderers().GetFirstRenderer().GetActiveCamera()

        camera.SetFocalPoint(camera_options.focal_point)
        camera.SetViewUp(camera_options.view_up)
        camera.SetPosition(camera_options.position)
        camera.SetViewAngle(camera_options.view_angle)
        camera.SetClippingRange(camera_options.clipping_range)
        ruler = self.get_ruler()
        if ruler is not None:
            ruler.update_scale(self.get_renderer())
        return schemas.UpdateCameraResponse()

    @typed_rpc(viewer_prefix, schemas.render_route)
    def render_now(self, params: schemas.Render) -> schemas.RenderResponse:
        self.render(params.scene_id)
        return schemas.RenderResponse()

    @typed_rpc(viewer_prefix, schemas.highlight_route)
    def set_highlight(self, params: schemas.Highlight) -> schemas.HighlightResponse:
        # Clear previous highlights
        self.clear_highlights(params.ids)
        picker = vtkCellPicker(tolerance=0.005)
        # Perform pick operation to identify clicked pipeline and primitive ID
        data_id, id_to_select = self.pick_cell_or_point(
            params.ids, params.x, params.y, params.field_type.value, picker
        )
        if not data_id or id_to_select == -1:
            self.render(-1)
            return schemas.HighlightResponse()
        # Retrieve picked composite block information
        pipeline = self.get_vtk_pipeline(data_id)
        dataset, geode_id = self.get_composite_block_info(pipeline, picker)
        # Update highlight visibility and extract attributes from the picked element
        self.update_highlight(pipeline, id_to_select, params.field_type.value, dataset)
        self.render(-1)
        data_attributes = self.extract_picked_attributes(
            pipeline, id_to_select, params.field_type.value, dataset
        )
        return schemas.HighlightResponse(
            id=data_id,
            picked_id=id_to_select,
            field_type=schemas.highlight.PickedFieldType(params.field_type.value),
            geode_id=geode_id,
            attributes=data_attributes,
        )

    @typed_rpc(viewer_prefix, schemas.clipping_planes_route)
    def set_clipping_planes_rpc(
        self, params: schemas.ClippingPlanes
    ) -> schemas.ClippingPlanesResponse:
        self.set_clipping_planes(params.ids, params.planes)
        self._update_clipping_plane_previews(params.ids, params.planes)
        return schemas.ClippingPlanesResponse()

    @typed_rpc(viewer_prefix, schemas.shrink_route)
    def set_shrink_rpc(self, params: schemas.Shrink) -> schemas.ShrinkResponse:
        self.set_shrink(params.ids, params.shrink_factor)
        return schemas.ShrinkResponse()

    @typed_rpc(viewer_prefix, schemas.explode_route)
    def set_explode_rpc(self, params: schemas.Explode) -> schemas.ExplodeResponse:
        exploded_bounds = self.set_explode(params.ids, params.explode_factor)
        return schemas.ExplodeResponse(
            exploded_bounds=[
                ExplodedBound(id=data_id, bounds=bounds)
                for data_id, bounds in exploded_bounds.items()
            ]
        )

    @typed_rpc(viewer_prefix, schemas.slice_route)
    def set_slice_rpc(self, params: schemas.Slice) -> schemas.SliceResponse:
        return schemas.SliceResponse(max_indices=self.set_slice(params.ids, params.slices))

    @typed_rpc(viewer_prefix, schemas.threshold_route)
    def set_threshold_rpc(self, params: schemas.Threshold) -> schemas.ThresholdResponse:
        self.set_threshold(params.ids, params.attributes)
        return schemas.ThresholdResponse()

    @typed_rpc(viewer_prefix, schemas.set_z_scaling_route)
    def set_z_scaling(self, params: schemas.SetZScaling) -> schemas.SetZScalingResponse:
        render_window = self.getView("-1")
        renderer = render_window.GetRenderers().GetFirstRenderer()
        cam = renderer.GetActiveCamera()
        transform = vtkTransform()
        transform.Scale(1, 1, params.z_scale)
        cam.SetModelTransformMatrix(transform.GetMatrix())
        grid_scale = self.get_grid_scale()
        if grid_scale is not None:
            grid_scale.SetUse2DMode(True)  # noqa: FBT003 VTK API
        return schemas.SetZScalingResponse()

    @typed_rpc(viewer_prefix, schemas.preview_points_route)
    def preview_points(self, params: schemas.PreviewPoints) -> schemas.PreviewPointsResponse:
        points_data = params.points
        style_name = params.style.value if hasattr(params.style, "value") else params.style

        if not points_data:
            if self._preview_actor is not None:
                self.get_renderer().RemoveActor(self._preview_actor)
                self._preview_actor = None
                self.render(-1)
            return schemas.PreviewPointsResponse()
        self._ensure_preview_actor()
        self._preview_points.Reset()
        self._preview_verts.Reset()

        colors = vtkUnsignedCharArray()
        colors.SetName("Colors")
        colors.SetNumberOfComponents(3)

        for i, pt in enumerate(points_data):
            self._preview_points.InsertNextPoint(pt.x, pt.y, pt.z)
            self._preview_verts.InsertNextCell(1, [i])
            if style_name in ["curve", "surface"] and i == 0:
                colors.InsertNextTuple3(60, 153, 131)
            else:
                colors.InsertNextTuple3(102, 102, 102)

        self._preview_polydata.GetPointData().SetScalars(colors)
        self._preview_polydata.GetPointData().SetActiveScalars("Colors")

        lines, polys = self._preview_cells(style_name, len(points_data), closed=bool(params.closed))
        self._preview_polydata.SetLines(lines)
        self._preview_polydata.SetPolys(polys)
        self._preview_polydata.Modified()
        self.render(-1)
        return schemas.PreviewPointsResponse()

    def _update_clipping_plane_previews(
        self, data_ids: list[str], planes_data: list[schemas.Plane]
    ) -> None:
        # Unclipping some data must keep the previews of the data still clipped
        if not planes_data and any(
            pipeline.clipping_filter is not None for pipeline in self.get_data_base().values()
        ):
            return
        renderer = self.get_renderer()
        for preview in self._clipping_plane_previews:
            renderer.RemoveActor(preview.actor)
        self._clipping_plane_previews = []
        # Unclipped bounds of the targets, so successive calls do not shrink the previews
        bounding_box = vtkBoundingBox()
        bounds = [0.0] * 6
        for data_id in data_ids:
            dataset = self.get_vtk_pipeline(data_id).reader.GetOutputDataObject(0)
            if isinstance(dataset, (vtkDataSet, vtkCompositeDataSet)):
                dataset.GetBounds(bounds)
                bounding_box.AddBounds(bounds)
        if not bounding_box.IsValid():
            return
        bounding_box.GetBounds(bounds)
        for plane_info in planes_data:
            preview = ClippingPlanePreview(
                bounds=bounds,
                origin=plane_info.origin,
                normal=plane_info.normal,
                color=plane_info.color,
            )
            renderer.AddActor(preview.actor)
            self._clipping_plane_previews.append(preview)

    def _ensure_preview_actor(self) -> None:
        if self._preview_actor is None:
            self._preview_points = vtkPoints()
            self._preview_verts = vtkCellArray()
            self._preview_polydata = vtkPolyData()
            self._preview_polydata.SetPoints(self._preview_points)
            self._preview_polydata.SetVerts(self._preview_verts)
            self._preview_mapper = vtkDataSetMapper()
            self._preview_mapper.SetInputData(self._preview_polydata)
            self._preview_mapper.ScalarVisibilityOn()
            self._preview_mapper.SetColorModeToDirectScalars()
            self._preview_actor = vtkActor()
            self._preview_actor.SetMapper(self._preview_mapper)
            prop = self._preview_actor.GetProperty()
            prop.SetPointSize(10)
            prop.SetLineWidth(2)
            self.get_renderer().AddActor(self._preview_actor)

    @staticmethod
    def _preview_cells(
        style_name: object, point_count: int, *, closed: bool
    ) -> tuple[vtkCellArray, vtkCellArray]:
        lines = vtkCellArray()
        polys = vtkCellArray()
        if style_name in ("curve", "surface"):
            for i in range(point_count - 1):
                lines.InsertNextCell(2, [i, i + 1])
        if style_name == "curve":
            if closed and point_count >= MIN_CLOSED_CURVE_POINTS:
                lines.InsertNextCell(2, [point_count - 1, 0])
        elif style_name == "surface" and point_count >= MIN_SURFACE_POINTS:
            lines.InsertNextCell(2, [point_count - 1, 0])
            polys.InsertNextCell(point_count, list(range(point_count)))
        return lines, polys

    def _get_initialized_ruler(self) -> RulerPipeline:
        ruler = self.get_ruler()
        if ruler is None:
            msg = "Ruler is not initialized"
            raise RuntimeError(msg)
        return ruler

    @typed_rpc(viewer_prefix, schemas.ruler_route)
    def set_ruler_rpc(self, params: schemas.Ruler) -> schemas.RulerResponse:
        ruler = self._get_initialized_ruler()
        point1 = params.points[0]
        point2 = params.points[1] if len(params.points) > 1 else None
        distance = ruler.set_endpoints(point1, point2, renderer=self.get_renderer())
        return schemas.RulerResponse(distance=distance, point1=point1, point2=point2)

    @typed_rpc(viewer_prefix, schemas.reset_ruler_route)
    def reset_ruler(self, _params: schemas.ResetRuler) -> schemas.ResetRulerResponse:
        ruler = self._get_initialized_ruler()
        ruler.reset()
        return schemas.ResetRulerResponse()
