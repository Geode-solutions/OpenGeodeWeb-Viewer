# Standard library imports
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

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

# Third party imports
from vtkmodules.vtkIOImage import vtkJPEGWriter, vtkPNGWriter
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

from opengeodeweb_viewer.colors import vtk_rgb
from opengeodeweb_viewer.highlight import (
    DEFAULT_HIGHLIGHT_COLORS,
    HighlightColors,
    apply_highlight_colors,
)
from opengeodeweb_viewer.object.object_methods import VtkObjectView
from opengeodeweb_viewer.orientation_marker import NO_MARKER, build_marker, style_marker
from opengeodeweb_viewer.rpc.viewer import schemas
from opengeodeweb_viewer.rpc.viewer.schemas.explode import ExplodedBound
from opengeodeweb_viewer.text_style import TextStyle
from opengeodeweb_viewer.typed_rpc import typed_rpc
from opengeodeweb_viewer.viewer import Viewer

# Local application imports
from opengeodeweb_viewer.vtk_pipeline import ClippingPlanePreview

if TYPE_CHECKING:
    from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor

MIN_CLOSED_CURVE_POINTS = 2
MIN_SURFACE_POINTS = 3


class VtkViewerView(VtkObjectView):
    viewer_prefix = "opengeodeweb_viewer.viewer."
    viewer_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(self) -> None:
        super().__init__()

    @typed_rpc(viewer_prefix, schemas.create_viewer_route)
    def create_viewer(self, params: schemas.CreateViewer) -> schemas.CreateViewerResponse:
        viewers = self.get_viewers()
        if params.viewer_id in viewers:
            raise ValueError(
                {
                    "code": 409,
                    "name": "Conflict",
                    "description": f"Viewer {params.viewer_id} already exists",
                }
            )
        viewer = Viewer.create(params.viewer_id, self.getApplication().GetObjectIdMap())
        viewers[params.viewer_id] = viewer
        # The base maps already built lie under this viewer too
        for data_id, pipeline in self.get_data_base().items():
            if pipeline.basemap is not None and pipeline.basemap.detail_of is None:
                self.add_object(viewer, data_id)
        return schemas.CreateViewerResponse(view_id=viewer.view_id)

    @typed_rpc(viewer_prefix, schemas.delete_viewer_route)
    def delete_viewer(self, params: schemas.DeleteViewer) -> schemas.DeleteViewerResponse:
        # The data pipelines stay in the db: only the viewer and its objects go
        self.dispose_viewer(self.get_viewer(params.viewer_id))
        del self.get_viewers()[params.viewer_id]
        return schemas.DeleteViewerResponse()

    @typed_rpc(viewer_prefix, schemas.reset_viewers_route)
    def reset_viewers(self, _params: schemas.ResetViewers) -> schemas.ResetViewersResponse:
        # A front that connects again starts from no viewer: the data pipelines stay in the db
        self.dispose_viewers()
        # It draws the default highlight colors, until the app sets its own again
        self.set_highlight_colors(DEFAULT_HIGHLIGHT_COLORS)
        return schemas.ResetViewersResponse()

    @typed_rpc(viewer_prefix, schemas.add_to_viewer_route)
    def add_to_viewer(self, params: schemas.AddToViewer) -> schemas.AddToViewerResponse:
        self.add_object(self.get_viewer(params.viewer_id), params.id)
        return schemas.AddToViewerResponse()

    @typed_rpc(viewer_prefix, schemas.remove_from_viewer_route)
    def remove_from_viewer(
        self, params: schemas.RemoveFromViewer
    ) -> schemas.RemoveFromViewerResponse:
        self.remove_object(self.get_viewer(params.viewer_id), params.id)
        return schemas.RemoveFromViewerResponse()

    @typed_rpc(viewer_prefix, schemas.reset_visualization_route)
    def reset_visualization(
        self, params: schemas.ResetVisualization
    ) -> schemas.ResetVisualizationResponse:
        self.get_viewer(params.viewer_id).reset()
        return schemas.ResetVisualizationResponse()

    @typed_rpc(viewer_prefix, schemas.set_background_color_route)
    def set_background_color(
        self, params: schemas.SetBackgroundColor
    ) -> schemas.SetBackgroundColorResponse:
        renderer = self.get_viewer(params.viewer_id).renderer
        renderer.SetBackground(vtk_rgb(params.color))
        return schemas.SetBackgroundColorResponse()

    @typed_rpc(viewer_prefix, schemas.set_highlight_colors_route)
    def update_highlight_colors(
        self, params: schemas.SetHighlightColors
    ) -> schemas.SetHighlightColorsResponse:
        colors = HighlightColors(
            color=vtk_rgb(params.color),
            outline_color=vtk_rgb(params.outline_color),
            surfaces_color=vtk_rgb(params.surfaces_color),
            lines_color=vtk_rgb(params.lines_color),
            corners_color=vtk_rgb(params.corners_color),
        )
        self.set_highlight_colors(colors)
        # Highlights of the data already shown take the new colors too, in every viewer
        for viewer_id, viewer in self.get_viewers().items():
            for viewer_object in viewer.objects.values():
                apply_highlight_colors(viewer_object.highlight.actor, colors)
            self.render(viewer_id)
        return schemas.SetHighlightColorsResponse()

    @typed_rpc(viewer_prefix, schemas.set_text_style_route)
    def update_text_style(self, params: schemas.SetTextStyle) -> schemas.SetTextStyleResponse:
        color = params.color
        viewer = self.get_viewer(params.viewer_id)
        viewer.text_style = TextStyle(
            color=(color.red, color.green, color.blue),
            font_family=params.font_family.value,
            opacity=params.opacity,
        )
        self.apply_viewer_text_style(params.viewer_id)
        return schemas.SetTextStyleResponse()

    @typed_rpc(viewer_prefix, schemas.set_orientation_widget_route)
    def update_orientation_widget(
        self, params: schemas.SetOrientationWidget
    ) -> schemas.SetOrientationWidgetResponse:
        viewer = self.get_viewer(params.viewer_id)
        widget = viewer.widget
        visibility = widget.GetOrientationMarker().GetVisibility()
        widget.EnabledOff()
        if params.marker.value == NO_MARKER:
            # The front draws its own marker. Disabling the widget hides the current marker and
            # resets its visibility flag: restore it, so axes toggles keep applying to it until
            # a VTK marker is requested again
            widget.GetOrientationMarker().SetVisibility(visibility)
            return schemas.SetOrientationWidgetResponse()
        marker = build_marker(params.marker.value)
        style_marker(marker, viewer.text_style)
        widget.SetOrientationMarker(marker)
        widget.EnabledOn()
        widget.InteractiveOff()
        marker.SetVisibility(visibility)
        return schemas.SetOrientationWidgetResponse()

    @typed_rpc(viewer_prefix, schemas.reset_camera_route)
    def reset_camera(self, params: schemas.ResetCamera) -> schemas.ResetCameraResponse:
        self.get_viewer(params.viewer_id).renderer.ResetCamera()
        return schemas.ResetCameraResponse()

    @typed_rpc(viewer_prefix, schemas.take_screenshot_route)
    def take_screenshot(self, params: schemas.TakeScreenshot) -> schemas.TakeScreenshotResponse:
        render_window = self.get_viewer(params.viewer_id).render_window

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
        # The reader is shared by every viewer showing the data: its new output reaches all of
        # them, so the RPC has no viewer
        reader = data.reader
        reader.Update()
        output = reader.GetOutputDataObject(0)
        if not isinstance(output, vtkDataSet):
            msg = "Output is not a vtkDataSet"
            raise TypeError(msg)
        for viewer_object in self.viewer_objects_of(data):
            mapper = viewer_object.mapper
            tag: Any = reference(0)
            scalars = vtkAbstractMapper.GetAbstractScalars(
                output,
                mapper.GetScalarMode(),
                mapper.GetArrayAccessMode(),
                mapper.GetArrayId(),
                mapper.GetArrayName(),
                tag,
            )
            if scalars is not None:
                mapper.SetScalarRange(scalars.GetRange())
        return schemas.UpdateDataResponse()

    @typed_rpc(viewer_prefix, schemas.get_point_position_route)
    def get_point_position(
        self, params: schemas.GetPointPosition
    ) -> schemas.GetPointPositionResponse:
        renderer = self.get_viewer(params.viewer_id).renderer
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
        viewer = self.get_viewer(params.viewer_id)
        size = viewer.render_window.GetSize()
        nx = params.x / size[0]
        ny = 1.0 - (params.y / size[1])

        for data_id, viewer_object in viewer.objects.items():
            # A model has one scalar bar per attribute, each coloring some of its blocks
            if isinstance(viewer_object.mapper, vtkCompositePolyDataMapper):
                for scalar_bar in viewer_object.scalar_bars.values():
                    if self.is_scalar_bar_clicked(scalar_bar.actor, nx, ny):
                        return schemas.PickColormapResponse(
                            data_id=data_id, block_ids=scalar_bar.block_ids
                        )
            elif self.is_scalar_bar_clicked(viewer_object.scalar_bar, nx, ny):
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
        viewer = self.get_viewer(params.viewer_id)
        # Retrieve all actors under the clicked coordinates
        actors, flat_index = self.pick_actors_under_coordinate(
            viewer, params.ids, params.x, params.y, picker
        )
        # Filter pipeline IDs whose actors are in the picked list
        array_ids = [
            data_id
            for data_id in params.ids
            if self.get_viewer_object(params.viewer_id, data_id).actor in actors
        ]
        if not array_ids:
            return schemas.PickedIDSResponse(array_ids=[])
        block_id = flat_index if flat_index != -1 else None
        return schemas.PickedIDSResponse(array_ids=array_ids, block_id=block_id)

    @typed_rpc(viewer_prefix, schemas.grid_scale_route)
    def toggle_grid_scale(self, params: schemas.GridScale) -> schemas.GridScaleResponse:
        self.get_viewer(params.viewer_id).grid_scale.SetVisibility(params.visibility)
        return schemas.GridScaleResponse()

    @typed_rpc(viewer_prefix, schemas.axes_route)
    def toggle_axes(self, params: schemas.Axes) -> schemas.AxesResponse:
        self.get_viewer(params.viewer_id).widget.GetOrientationMarker().SetVisibility(
            params.visibility
        )
        return schemas.AxesResponse()

    @typed_rpc(viewer_prefix, schemas.update_camera_route)
    def update_camera(self, params: schemas.UpdateCamera) -> schemas.UpdateCameraResponse:
        camera_options = params.camera_options
        viewer = self.get_viewer(params.viewer_id)
        camera = viewer.renderer.GetActiveCamera()

        camera.SetFocalPoint(camera_options.focal_point)
        camera.SetViewUp(camera_options.view_up)
        camera.SetPosition(camera_options.position)
        camera.SetViewAngle(camera_options.view_angle)
        camera.SetClippingRange(camera_options.clipping_range)
        viewer.ruler.update_scale(viewer.renderer)
        return schemas.UpdateCameraResponse()

    @typed_rpc(viewer_prefix, schemas.render_route)
    def render_now(self, params: schemas.Render) -> schemas.RenderResponse:
        self.render(params.viewer_id)
        return schemas.RenderResponse()

    @typed_rpc(viewer_prefix, schemas.highlight_route)
    def set_highlight(self, params: schemas.Highlight) -> schemas.HighlightResponse:
        viewer = self.get_viewer(params.viewer_id)
        # Clear previous highlights
        self.clear_highlights(viewer, params.ids)
        picker = vtkCellPicker(tolerance=0.005)
        # Perform pick operation to identify clicked pipeline and primitive ID
        data_id, id_to_select = self.pick_cell_or_point(
            viewer, params.ids, (params.x, params.y), params.field_type.value, picker
        )
        if not data_id or id_to_select == -1:
            self.render(params.viewer_id)
            return schemas.HighlightResponse()
        # Retrieve picked composite block information
        pipeline = self.get_vtk_pipeline(data_id)
        viewer_object = self.get_viewer_object(params.viewer_id, data_id)
        dataset, geode_id = self.get_composite_block_info(pipeline, viewer_object, picker)
        # Update highlight visibility and extract attributes from the picked element
        self.update_highlight(viewer_object, id_to_select, params.field_type.value, dataset)
        self.render(params.viewer_id)
        data_attributes = self.extract_picked_attributes(
            viewer_object, id_to_select, params.field_type.value, dataset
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
        viewer = self.get_viewer(params.viewer_id)
        self.set_clipping_planes(viewer, params.ids, params.planes)
        self._update_clipping_plane_previews(viewer, params.ids, params.planes)
        return schemas.ClippingPlanesResponse()

    @typed_rpc(viewer_prefix, schemas.shrink_route)
    def set_shrink_rpc(self, params: schemas.Shrink) -> schemas.ShrinkResponse:
        viewer = self.get_viewer(params.viewer_id)
        self.set_shrink(viewer, params.ids, params.shrink_factor)
        return schemas.ShrinkResponse()

    @typed_rpc(viewer_prefix, schemas.explode_route)
    def set_explode_rpc(self, params: schemas.Explode) -> schemas.ExplodeResponse:
        viewer = self.get_viewer(params.viewer_id)
        exploded_bounds = self.set_explode(viewer, params.ids, params.explode_factor)
        return schemas.ExplodeResponse(
            exploded_bounds=[
                ExplodedBound(id=data_id, bounds=bounds)
                for data_id, bounds in exploded_bounds.items()
            ]
        )

    @typed_rpc(viewer_prefix, schemas.slice_route)
    def set_slice_rpc(self, params: schemas.Slice) -> schemas.SliceResponse:
        viewer = self.get_viewer(params.viewer_id)
        return schemas.SliceResponse(max_indices=self.set_slice(viewer, params.ids, params.slices))

    @typed_rpc(viewer_prefix, schemas.threshold_route)
    def set_threshold_rpc(self, params: schemas.Threshold) -> schemas.ThresholdResponse:
        viewer = self.get_viewer(params.viewer_id)
        self.set_threshold(viewer, params.ids, params.attributes)
        return schemas.ThresholdResponse()

    @typed_rpc(viewer_prefix, schemas.set_z_scaling_route)
    def set_z_scaling(self, params: schemas.SetZScaling) -> schemas.SetZScalingResponse:
        viewer = self.get_viewer(params.viewer_id)
        cam = viewer.renderer.GetActiveCamera()
        transform = vtkTransform()
        transform.Scale(1, 1, params.z_scale)
        cam.SetModelTransformMatrix(transform.GetMatrix())
        viewer.grid_scale.SetUse2DMode(True)  # noqa: FBT003 VTK API
        return schemas.SetZScalingResponse()

    @typed_rpc(viewer_prefix, schemas.preview_points_route)
    def preview_points(self, params: schemas.PreviewPoints) -> schemas.PreviewPointsResponse:
        viewer = self.get_viewer(params.viewer_id)
        points_data = params.points
        style_name = params.style.value if hasattr(params.style, "value") else params.style

        if not points_data:
            if viewer.preview_actor is not None:
                viewer.renderer.RemoveActor(viewer.preview_actor)
                viewer.preview_actor = None
                self.render(params.viewer_id)
            return schemas.PreviewPointsResponse()
        polydata = self._ensure_preview_polydata(viewer)
        points = polydata.GetPoints()
        verts = polydata.GetVerts()
        points.Reset()
        verts.Reset()

        colors = vtkUnsignedCharArray()
        colors.SetName("Colors")
        colors.SetNumberOfComponents(3)

        for i, pt in enumerate(points_data):
            points.InsertNextPoint(pt.x, pt.y, pt.z)
            verts.InsertNextCell(1, [i])
            if style_name in ["curve", "surface"] and i == 0:
                colors.InsertNextTuple3(60, 153, 131)
            else:
                colors.InsertNextTuple3(102, 102, 102)

        polydata.GetPointData().SetScalars(colors)
        polydata.GetPointData().SetActiveScalars("Colors")

        lines, polys = self._preview_cells(style_name, len(points_data), closed=bool(params.closed))
        polydata.SetLines(lines)
        polydata.SetPolys(polys)
        polydata.Modified()
        self.render(params.viewer_id)
        return schemas.PreviewPointsResponse()

    def _update_clipping_plane_previews(
        self, viewer: Viewer, data_ids: list[str], planes_data: list[schemas.Plane]
    ) -> None:
        # Unclipping some data must keep the previews of the data still clipped
        if not planes_data and any(
            viewer_object.filters.clipping_filter is not None
            for viewer_object in viewer.objects.values()
        ):
            return
        renderer = viewer.renderer
        for preview in viewer.clipping_plane_previews:
            renderer.RemoveActor(preview.actor)
        viewer.clipping_plane_previews = []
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
            viewer.clipping_plane_previews.append(preview)

    @staticmethod
    def _ensure_preview_polydata(viewer: Viewer) -> vtkPolyData:
        if viewer.preview_actor is None:
            polydata = vtkPolyData()
            polydata.SetPoints(vtkPoints())
            polydata.SetVerts(vtkCellArray())
            mapper = vtkDataSetMapper()
            mapper.SetInputData(polydata)
            mapper.ScalarVisibilityOn()
            mapper.SetColorModeToDirectScalars()
            viewer.preview_actor = vtkActor()
            viewer.preview_actor.SetMapper(mapper)
            prop = viewer.preview_actor.GetProperty()
            prop.SetPointSize(10)
            prop.SetLineWidth(2)
            viewer.renderer.AddActor(viewer.preview_actor)
        return cast("vtkPolyData", viewer.preview_actor.GetMapper().GetInput())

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

    @typed_rpc(viewer_prefix, schemas.ruler_route)
    def set_ruler_rpc(self, params: schemas.Ruler) -> schemas.RulerResponse:
        viewer = self.get_viewer(params.viewer_id)
        point1 = params.points[0]
        point2 = params.points[1] if len(params.points) > 1 else None
        distance = viewer.ruler.set_endpoints(point1, point2, renderer=viewer.renderer)
        return schemas.RulerResponse(distance=distance, point1=point1, point2=point2)

    @typed_rpc(viewer_prefix, schemas.reset_ruler_route)
    def reset_ruler(self, params: schemas.ResetRuler) -> schemas.ResetRulerResponse:
        self.get_viewer(params.viewer_id).ruler.reset()
        return schemas.ResetRulerResponse()
