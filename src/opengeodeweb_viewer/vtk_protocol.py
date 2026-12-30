import logging

# Standard library imports
import math
import os
from pathlib import Path
from typing import TYPE_CHECKING, cast, override

import vtkmodules.vtkRenderingOpenGL2  # noqa: F401 registers the OpenGL render window backend

# Third party imports
# Local application imports
from opengeodeweb_microservice.database.connection import get_session
from opengeodeweb_microservice.database.data import Data
from vtkmodules.vtkCommonCore import vtkDataArray, vtkIdTypeArray, vtkStringArray
from vtkmodules.vtkCommonDataModel import (
    vtkBoundingBox,
    vtkDataObject,
    vtkDataSet,
    vtkImageData,
    vtkImplicitBoolean,
    vtkMultiBlockDataSet,
    vtkPlane,
    vtkPointSet,
    vtkSelectionNode,
)
from vtkmodules.vtkFiltersCore import vtkAppendFilter, vtkThreshold
from vtkmodules.vtkFiltersExtraction import vtkExtractGeometry
from vtkmodules.vtkFiltersGeneral import vtkShrinkFilter, vtkTableBasedClipDataSet
from vtkmodules.vtkFiltersGeometry import vtkGeometryFilter
from vtkmodules.vtkImagingCore import vtkExtractVOI
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkCellPicker,
    vtkCompositePolyDataMapper,
    vtkProp,
    vtkRenderer,
    vtkRenderWindow,
)
from vtkmodules.web import protocols as vtk_protocols

from opengeodeweb_viewer.basemap_pipeline import (
    basemap_actors,
    basemaps_follow,
    drape_planes,
    update_basemaps,
    viewer_basemaps,
)
from opengeodeweb_viewer.highlight import DEFAULT_HIGHLIGHT_COLORS, HighlightColors
from opengeodeweb_viewer.rpc.viewer.schemas.threshold import Attribute, Location
from opengeodeweb_viewer.text_style import (
    apply_text_property,
)
from opengeodeweb_viewer.viewer import sync_composite_pipeline
from opengeodeweb_viewer.vtk_pipeline import (
    ViewerData,
    VtkPipeline,
)

if TYPE_CHECKING:
    from collections.abc import Iterable
    from collections.abc import Set as AbstractSet

    from vtkmodules.vtkRenderingAnnotation import (
        vtkCubeAxesActor,
        vtkScalarBarActor,
    )
    from vtkmodules.vtkWebCore import vtkWebApplication

    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
    from opengeodeweb_viewer.rpc.viewer.schemas.slice import SliceElement
    from opengeodeweb_viewer.viewer import Viewer, ViewerObject

logger = logging.getLogger(__name__)

MAX_DATA_NAME_LENGTH = 22


def display_to_world(renderer: vtkRenderer, x: float, y: float, z: float) -> list[float]:
    renderer.SetDisplayPoint(x, y, z)
    renderer.DisplayToWorld()
    *point, weight = renderer.GetWorldPoint()
    return [coordinate / weight for coordinate in point]


def pick_under(picker: vtkCellPicker, x: float, y: float, renderer: vtkRenderer) -> None:
    """Pick what is drawn under a pixel. vtkCellPicker.Pick casts its ray from the position of
    the camera, without the model transform that holds the Z scaling: it picks somewhere else
    once the scene is scaled. The points of the near and far planes include it.
    """
    near = display_to_world(renderer, x, y, 0)
    far = display_to_world(renderer, x, y, 1)
    picker.Pick3DPoint(near, far, renderer)


def not_found(description: str) -> ValueError:
    return ValueError({"code": 404, "name": "Not found", "description": description})


def viewer_object_of(viewer: Viewer, data_id: str) -> ViewerObject:
    viewer_object = viewer.objects.get(data_id)
    if viewer_object is None:
        msg = f"Data {data_id} is not in {viewer.viewer_id}"
        raise not_found(msg)
    return viewer_object


def _clipping_function(planes_data: list[Plane]) -> vtkImplicitBoolean:
    implicit_boolean = vtkImplicitBoolean()
    implicit_boolean.SetOperationTypeToIntersection()
    for plane_info in planes_data:
        plane = vtkPlane()
        plane.SetOrigin(plane_info.origin)
        plane.SetNormal(plane_info.normal)
        implicit_boolean.AddFunction(plane)
    return implicit_boolean


def basemap_clipping_filter(planes_data: list[Plane]) -> vtkTableBasedClipDataSet:
    """Cut the basemap exactly along the planes: its cells are too large to be extracted whole."""
    clip = vtkTableBasedClipDataSet()
    clip.SetClipFunction(_clipping_function(planes_data))
    # Keep the inside of the planes, like the data clipping
    clip.InsideOutOn()
    return clip


class VtkTypingMixin:
    def getView(self, view_id: str) -> vtkRenderWindow:  # noqa: N802 VTK override
        return cast("vtkRenderWindow", super().getView(view_id))  # type: ignore[misc]

    def registerVtkWebProtocol(self, protocol: object) -> None:  # noqa: N802 VTK override
        super().registerVtkWebProtocol(protocol)  # type: ignore[misc]

    def getApplication(self) -> vtkWebApplication:  # noqa: N802 VTK override
        return cast("vtkWebApplication", super().getApplication())  # type: ignore[misc]


class VtkView(VtkTypingMixin, vtk_protocols.vtkWebProtocol):
    def __init__(self) -> None:
        super().__init__()
        self.DATA_FOLDER_PATH = os.getenv("DATA_FOLDER_PATH", ".")

    @override
    def getView(self, view_id: str) -> vtkRenderWindow:
        for viewer in self.get_viewers().values():
            if viewer.view_id == str(view_id):
                return viewer.render_window
        return super().getView(view_id)

    def get_data_base(self) -> dict[str, VtkPipeline]:
        return cast("dict[str, VtkPipeline]", self.getSharedObject("db"))

    def get_vtk_pipeline(self, data_id: str) -> VtkPipeline:
        return self.get_data_base()[data_id]

    def get_viewers(self) -> dict[str, Viewer]:
        return cast("dict[str, Viewer]", self.getSharedObject("viewers"))

    def get_viewer(self, viewer_id: str) -> Viewer:
        viewer = self.get_viewers().get(viewer_id)
        if viewer is None:
            msg = f"Viewer {viewer_id} not found"
            raise not_found(msg)
        return viewer

    def dispose_viewer(self, viewer: Viewer) -> None:
        viewer.dispose()
        # The image publisher must not push, nor keep, a view whose render window is freed
        self.getSharedObject("publisher").forget_view(viewer.view_id)

    def dispose_viewers(self) -> None:
        viewers = self.get_viewers()
        for viewer in viewers.values():
            self.dispose_viewer(viewer)
        viewers.clear()

    def get_viewer_object(self, viewer_id: str, data_id: str) -> ViewerObject:
        return viewer_object_of(self.get_viewer(viewer_id), data_id)

    def apply_viewer_text_style(self, viewer_id: str) -> None:
        viewer = self.get_viewer(viewer_id)
        viewer.apply_text_style()
        self.update_scalar_bars_layout(viewer)

    def get_highlight_colors(self) -> HighlightColors:
        colors = self.getSharedObject("highlight_colors")
        return colors if isinstance(colors, HighlightColors) else DEFAULT_HIGHLIGHT_COLORS

    def set_highlight_colors(self, colors: HighlightColors) -> None:
        self.coreServer.setSharedObject("highlight_colors", colors)

    def get_viewer_data(self, data_id: str) -> ViewerData:
        if Data is None:
            msg = "Data model not available"
            raise RuntimeError(msg)

        with get_session() as session:
            if session is None:
                msg = "No database session available"
                raise RuntimeError(msg)

            try:
                data = session.get(Data, data_id)
            except Exception:
                logger.exception("Error fetching data %s", data_id)
                raise
            if not data:
                msg = f"Data with id {data_id} not found in database"
                raise LookupError(msg)
            return ViewerData(
                id=data.id,
                viewable_file=data.viewable_file,
                viewer_object_type=data.viewer_object_type,
                viewer_elements_type=data.viewer_elements_type,
            )

    def get_data_file_path(self, data_id: str, filename: str | None = None) -> str:
        if filename is None:
            data = self.get_viewer_data(data_id)
            viewable_file = data.viewable_file
            filename = str(viewable_file) if viewable_file is not None else ""

        data_folder_path = self.DATA_FOLDER_PATH
        if data_folder_path is None:
            msg = "DATA_FOLDER_PATH environment variable not set"
            raise RuntimeError(msg)

        return str(Path(data_folder_path) / data_id / filename)

    def reset_camera_clipping_range(self, viewer: Viewer) -> None:
        if viewer.grid_scale.GetVisibility():
            viewer.grid_scale.UseBoundsOn()
        viewer.renderer.ResetCameraClippingRange()

    def setup_pipeline(self, pipeline: VtkPipeline, name: str) -> vtkDataObject | None:
        pipeline.filter.SetInputConnection(pipeline.reader.GetOutputPort())
        pipeline.filter.Update()
        geometry_output: vtkDataObject | None = pipeline.filter.GetOutputDataObject(0)
        if geometry_output:
            geometry_output.SetObjectName(name)
        return geometry_output

    def update_highlight(
        self,
        viewer_object: ViewerObject,
        id_to_select: int,
        field_type: str,
        dataset: vtkDataObject | None = None,
    ) -> None:
        highlight = viewer_object.highlight
        node = highlight.selection_node
        node.SetContentType(vtkSelectionNode.INDICES)
        node.SetFieldType(vtkSelectionNode.CELL if field_type == "CELL" else vtkSelectionNode.POINT)
        selection_list = vtkIdTypeArray()
        selection_list.SetNumberOfComponents(1)
        selection_list.InsertNextValue(id_to_select)
        node.SetSelectionList(selection_list)
        target_dataset = dataset or viewer_object.mapper.GetInputDataObject(0, 0)
        highlight.extract_selection.SetInputData(0, target_dataset)
        highlight.extract_selection.Modified()
        highlight.extract_selection.Update()
        # The picked cell is outlined in the highlight color, even after a whole model or whole
        # components were highlighted without edges or in their component type colors
        highlight.mapper.ScalarVisibilityOff()
        highlight.actor.GetProperty().EdgeVisibilityOn()
        highlight.actor.VisibilityOn()

    def clear_highlights(self, viewer: Viewer, data_ids: list[str]) -> None:
        for data_id in data_ids:
            viewer_object_of(viewer, data_id).highlight.actor.VisibilityOff()

    def viewer_objects_of(self, pipeline: VtkPipeline) -> list[ViewerObject]:
        """The render side of a data, in every viewer showing it."""
        data_ids = [data_id for data_id, other in self.get_data_base().items() if other is pipeline]
        return [
            viewer.objects[data_id]
            for viewer in self.get_viewers().values()
            for data_id in data_ids
            if data_id in viewer.objects
        ]

    def refresh_filters(self, pipeline: VtkPipeline) -> None:
        """Recompute the data side and the filtered output of every viewer after a source change."""
        pipeline.filter.Modified()
        pipeline.filter.Update()
        for viewer_object in self.viewer_objects_of(pipeline):
            if viewer_object.filters.filter is not pipeline.filter:
                viewer_object.filters.filter.Modified()
                viewer_object.filters.filter.Update()

    def follow_source_points(self, pipeline: VtkPipeline) -> None:
        """Run the filters of every viewer again after the points of the source moved in place.

        Filters do not re-run on their input data changing in place, and a modified reader would
        read the file again, undoing the new points: each filter after it is marked modified.
        """
        pipeline.filter.Modified()
        pipeline.filter.Update()
        for viewer_object in self.viewer_objects_of(pipeline):
            filters = viewer_object.filters
            for filter_obj in (
                filters.slice_filter,
                filters.clipping_filter,
                *filters.threshold_filters,
                filters.shrink_filter,
                filters.filter,
            ):
                if filter_obj is not None:
                    filter_obj.Modified()
            self.update_viewer_filter(viewer_object, pipeline)

    def update_viewer_filter(self, viewer_object: ViewerObject, pipeline: VtkPipeline) -> None:
        """Run the filter chain of a data in one viewer: other viewers keep their own.

        A shown grid scale keeps its bounds on render: the caller refits it once, with
        fit_grid_scale, after it changed the filters of all its data.
        """
        filters = viewer_object.filters
        current_input_port = (
            filters.slice_filter.GetOutputPort()
            if filters.slice_filter is not None
            else pipeline.reader.GetOutputPort()
        )
        active_filters = [
            filter_obj
            for filter_obj in (
                filters.clipping_filter,
                *filters.threshold_filters,
                filters.shrink_filter,
            )
            if filter_obj is not None
        ]
        for filter_obj in active_filters:
            filter_obj.SetInputConnection(current_input_port)
            current_input_port = filter_obj.GetOutputPort()
        filtered = bool(active_filters) or filters.slice_filter is not None
        if not filtered:
            # The surface extracted at registration, the same for every viewer
            filters.filter = pipeline.filter
        else:
            if filters.filter is pipeline.filter:
                filters.filter = vtkGeometryFilter()
            filters.filter.SetInputConnection(current_input_port)
            filters.filter.Update()
        filtered_dataset = filters.filter.GetOutputDataObject(0)
        if (
            filtered
            and isinstance(filtered_dataset, vtkPointSet)
            and (points := filtered_dataset.GetPoints())
        ):
            # Points a filter passes through are older than the cached bounds of the last output
            points.Modified()
        if isinstance(filtered_dataset, vtkMultiBlockDataSet):
            if filters.explode_factor > 0:
                filtered_dataset = pipeline.explode_blocks(filtered_dataset, filters.explode_factor)
            sync_composite_pipeline(pipeline, viewer_object, filtered_dataset)
        else:
            viewer_object.connect_mappers()
            if filtered:
                pipeline.restore_active_scalars(cast("vtkDataSet", filtered_dataset))

    def set_clipping_planes(
        self, viewer: Viewer, data_ids: list[str], planes_data: list[Plane]
    ) -> None:
        database = self.get_data_base()
        for data_id in data_ids:
            pipeline = self.get_vtk_pipeline(data_id)
            # A basemap is cut like the data it lies under, below
            if pipeline.basemap is not None:
                continue
            viewer_object = viewer_object_of(viewer, data_id)
            filters = viewer_object.filters
            filters.clipping_planes = planes_data
            if planes_data:
                clipping_filter = vtkExtractGeometry()
                clipping_filter.SetImplicitFunction(_clipping_function(planes_data))
                filters.clipping_filter = clipping_filter
            else:
                filters.clipping_filter = None
            self.update_viewer_filter(viewer_object, pipeline)
        for data_id, basemap in viewer_basemaps(database, viewer):
            if not set(basemap.drape_ids).isdisjoint(data_ids):
                self.clip_basemap(viewer, data_id)
        self.fit_grid_scale(viewer)
        self.mark_basemaps_dirty(data_ids, viewer)

    def clip_basemap(self, viewer: Viewer, data_id: str) -> None:
        """The basemap is cut like the georeferenced data it lies under in the viewer."""
        pipeline = self.get_vtk_pipeline(data_id)
        viewer_object = viewer_object_of(viewer, data_id)
        planes_data = [] if pipeline.basemap is None else drape_planes(viewer, pipeline.basemap)
        viewer_object.filters.clipping_filter = (
            basemap_clipping_filter(planes_data) if planes_data else None
        )
        self.update_viewer_filter(viewer_object, pipeline)

    def clip_basemaps(self, data_id: str) -> None:
        """Cut a basemap in every viewer showing it, like the data it lies under there."""
        for viewer in self.get_viewers().values():
            if data_id in viewer.objects:
                self.clip_basemap(viewer, data_id)

    def mark_basemaps_dirty(
        self, data_ids: Iterable[str] | None = None, viewer: Viewer | None = None
    ) -> None:
        """The drapes of the viewer, or of every viewer, are rebuilt once, at its next render,
        when a change on data_ids moves them."""
        viewers = list(self.get_viewers().values()) if viewer is None else [viewer]
        if data_ids is None or basemaps_follow(self.get_data_base(), viewers, data_ids):
            for dirty_viewer in viewers:
                dirty_viewer.basemaps_dirty = True

    def set_threshold(
        self, viewer: Viewer, data_ids: list[str], attributes: list[Attribute]
    ) -> None:
        for data_id in data_ids:
            pipeline = self.get_vtk_pipeline(data_id)
            viewer_object = viewer_object_of(viewer, data_id)
            viewer_object.filters.threshold_filters = []
            for attribute in attributes:
                threshold_filter = vtkThreshold()
                threshold_filter.SetInputArrayToProcess(
                    0,
                    0,
                    0,
                    (
                        vtkDataObject.FIELD_ASSOCIATION_POINTS
                        if attribute.location == Location.POINT
                        else vtkDataObject.FIELD_ASSOCIATION_CELLS
                    ),
                    attribute.name,
                )
                threshold_filter.SetSelectedComponent(attribute.item)
                threshold_filter.SetLowerThreshold(attribute.minimum)
                threshold_filter.SetUpperThreshold(attribute.maximum)
                viewer_object.filters.threshold_filters.append(threshold_filter)
            self.update_viewer_filter(viewer_object, pipeline)
        self.fit_grid_scale(viewer)
        self.mark_basemaps_dirty(data_ids, viewer)

    def set_shrink(self, viewer: Viewer, data_ids: list[str], shrink_factor: float) -> None:
        for data_id in data_ids:
            pipeline = self.get_vtk_pipeline(data_id)
            viewer_object = viewer_object_of(viewer, data_id)
            if shrink_factor < 1.0:
                shrink_filter = vtkShrinkFilter()
                shrink_filter.SetShrinkFactor(shrink_factor)
                viewer_object.filters.shrink_filter = shrink_filter
            else:
                viewer_object.filters.shrink_filter = None
            self.update_viewer_filter(viewer_object, pipeline)
        self.fit_grid_scale(viewer)
        self.mark_basemaps_dirty(data_ids, viewer)

    def set_explode(
        self, viewer: Viewer, data_ids: list[str], explode_factor: float
    ) -> dict[str, list[float]]:
        """Returns the bounds of each exploded data, for the simplified view of the client."""
        exploded_bounds: dict[str, list[float]] = {}
        for data_id in data_ids:
            pipeline = self.get_vtk_pipeline(data_id)
            if not isinstance(pipeline.filter.GetOutputDataObject(0), vtkMultiBlockDataSet):
                continue
            viewer_object = viewer_object_of(viewer, data_id)
            viewer_object.filters.explode_factor = explode_factor
            self.update_viewer_filter(viewer_object, pipeline)
            bounds = pipeline.exploded_bounds(explode_factor)
            if bounds is not None:
                exploded_bounds[data_id] = bounds
        self.fit_grid_scale(viewer)
        # Even back to 0: the flat map was lifted over the exploded blocks
        self.mark_basemaps_dirty(viewer=viewer)
        return exploded_bounds

    def set_slice(
        self, viewer: Viewer, data_ids: list[str], slices: list[SliceElement]
    ) -> list[int]:
        max_indices = [0, 0, 0]
        for data_id in data_ids:
            pipeline = self.get_vtk_pipeline(data_id)
            image = pipeline.reader.GetOutputAsDataSet()
            if not isinstance(image, vtkImageData):
                continue
            viewer_object = viewer_object_of(viewer, data_id)
            extent = image.GetExtent()
            last_indices = [extent[2 * axis + 1] - extent[2 * axis] for axis in range(3)]
            max_indices = [
                max(current, last) for current, last in zip(max_indices, last_indices, strict=True)
            ]
            if not slices:
                if viewer_object.filters.slice_filter is None:
                    continue
                viewer_object.filters.slice_filter = None
            else:
                slice_filter = vtkAppendFilter()
                for slice_item in slices:
                    voi = list(extent)
                    voi[2 * slice_item.axis] += min(slice_item.index, last_indices[slice_item.axis])
                    voi[2 * slice_item.axis + 1] = voi[2 * slice_item.axis]
                    extract_voi = vtkExtractVOI()
                    extract_voi.SetInputConnection(pipeline.reader.GetOutputPort())
                    extract_voi.SetVOI(voi)
                    slice_filter.AddInputConnection(extract_voi.GetOutputPort())
                viewer_object.filters.slice_filter = slice_filter
            self.update_viewer_filter(viewer_object, pipeline)
        self.fit_grid_scale(viewer)
        return max_indices

    def swap_pick_mappers(
        self, viewer: Viewer, data_ids: list[str], *, use_pick_mapper: bool
    ) -> None:
        # Swap actor mappers between the default and the pick_mapper
        # (where hidden blocks are pruned).
        for data_id in data_ids:
            viewer_object = viewer_object_of(viewer, data_id)
            if viewer_object.pick_mapper:
                mapper = viewer_object.pick_mapper if use_pick_mapper else viewer_object.mapper
                viewer_object.actor.SetMapper(mapper)

    def pick_cell_or_point(
        self,
        viewer: Viewer,
        data_ids: list[str],
        position: tuple[float, float],
        field_type: str,
        picker: vtkCellPicker,
    ) -> tuple[str | None, int]:
        self.swap_pick_mappers(viewer, data_ids, use_pick_mapper=True)
        try:
            pick_under(picker, position[0], position[1], viewer.renderer)
        finally:
            self.swap_pick_mappers(viewer, data_ids, use_pick_mapper=False)
        actor = picker.GetActor()
        # Find which pipeline owns the picked actor
        data_id = next(
            (
                current_data_id
                for current_data_id in data_ids
                if viewer_object_of(viewer, current_data_id).actor == actor
            ),
            None,
        )
        id_to_select = picker.GetCellId() if field_type == "CELL" else picker.GetPointId()
        return data_id, id_to_select

    def pick_actors_under_coordinate(
        self, viewer: Viewer, data_ids: list[str], x: float, y: float, picker: vtkCellPicker
    ) -> tuple[list[vtkActor], int]:
        renderer = viewer.renderer
        self.swap_pick_mappers(viewer, data_ids, use_pick_mapper=True)
        actors = []
        block_id = -1
        try:
            pick_under(picker, x, y, renderer)
            block_id = picker.GetFlatBlockIndex()
            while (actor := picker.GetActor()) is not None:
                actors.append(actor)
                actor.PickableOff()
                pick_under(picker, x, y, renderer)
        finally:
            for actor in actors:
                actor.PickableOn()
            self.swap_pick_mappers(viewer, data_ids, use_pick_mapper=False)
        return actors, block_id

    def get_composite_block_info(
        self, pipeline: VtkPipeline, viewer_object: ViewerObject, picker: vtkCellPicker
    ) -> tuple[vtkDataObject | None, str | None]:
        # Extract the specific block dataset and metadata from a picked composite flat index
        if not isinstance(viewer_object.mapper, vtkCompositePolyDataMapper):
            return None, None
        flat_index = picker.GetFlatBlockIndex()
        block_data_sets = viewer_object.filters.block_data_sets
        if not (0 <= flat_index < len(block_data_sets)):
            return None, None
        dataset = block_data_sets[flat_index]
        geode_id = (
            pipeline.block_geode_ids[flat_index]
            if flat_index < len(pipeline.block_geode_ids)
            else None
        )
        return dataset, geode_id

    def get_array_values(self, array: vtkDataArray, id_to_select: int) -> list[float] | float:
        components = array.GetNumberOfComponents()
        if components == 1:
            return float(array.GetComponent(id_to_select, 0))
        return [float(array.GetComponent(id_to_select, i)) for i in range(components)]

    def extract_picked_attributes(
        self,
        viewer_object: ViewerObject,
        id_to_select: int,
        field_type: str,
        dataset: vtkDataObject | None,
    ) -> dict[str, list[float] | float]:
        data_object = dataset or viewer_object.mapper.GetInputDataObject(0, 0)
        if not isinstance(data_object, vtkDataSet):
            return {}
        field_data = (
            data_object.GetCellData() if field_type == "CELL" else data_object.GetPointData()
        )
        attributes = {}
        for i in range(field_data.GetNumberOfArrays()):
            array = field_data.GetArray(i)
            if array and array.GetName():
                attributes[array.GetName()] = self.get_array_values(array, id_to_select)
        if field_type == "POINT" and (coords := data_object.GetPoint(id_to_select)):
            attributes["coordinates"] = list(coords)
        return attributes

    def update_grid_scale_and_clipping_range(self, viewer: Viewer) -> None:
        grid_scale = viewer.grid_scale
        renderer = viewer.renderer
        if not grid_scale.GetVisibility():
            self.fit_grid_scale_to_visible_props(
                grid_scale, renderer, basemap_actors(self.get_data_base(), viewer)
            )
        final_bounds = list(grid_scale.GetBounds())
        if final_bounds[0] <= final_bounds[1]:
            for axis in range(3):
                dist = self._axis_display_length(renderer, final_bounds, axis)
                self._update_grid_scale_axis_labels(grid_scale, final_bounds, axis, dist)
        self.reset_camera_clipping_range(viewer)

    def fit_grid_scale(self, viewer: Viewer) -> None:
        self.fit_grid_scale_to_visible_props(
            viewer.grid_scale, viewer.renderer, basemap_actors(self.get_data_base(), viewer)
        )

    @staticmethod
    def fit_grid_scale_to_visible_props(
        grid_scale: vtkCubeAxesActor,
        renderer: vtkRenderer,
        excluded: AbstractSet[vtkProp],
    ) -> None:
        bounds = vtkBoundingBox()
        props = renderer.GetViewProps()
        props.InitTraversal()
        prop = props.GetNextProp()
        while prop is not None:
            if (
                prop.GetVisibility()
                and prop.GetUseBounds()
                and prop != grid_scale
                and prop not in excluded
            ):
                prop_bounds = prop.GetBounds()
                if prop_bounds is not None:
                    bounds.AddBounds(prop_bounds)
            prop = props.GetNextProp()
        if bounds.IsValid():
            final_bounds = [0.0] * 6
            bounds.GetBounds(final_bounds)
            grid_scale.SetBounds(final_bounds)

    @staticmethod
    def _axis_display_length(renderer: vtkRenderer, final_bounds: list[float], axis: int) -> float:
        p1 = [final_bounds[0], final_bounds[2], final_bounds[4]]
        p2 = list(p1)
        p2[axis] = final_bounds[axis * 2 + 1]
        renderer.SetWorldPoint(p1[0], p1[1], p1[2], 1.0)
        renderer.WorldToDisplay()
        d1 = list(renderer.GetDisplayPoint())
        renderer.SetWorldPoint(p2[0], p2[1], p2[2], 1.0)
        renderer.WorldToDisplay()
        d2 = list(renderer.GetDisplayPoint())
        return math.sqrt((d1[0] - d2[0]) ** 2 + (d1[1] - d2[1]) ** 2)

    @staticmethod
    def _update_grid_scale_axis_labels(
        grid_scale: vtkCubeAxesActor, final_bounds: list[float], axis: int, dist: float
    ) -> None:
        visibility_setter = [
            grid_scale.SetXAxisLabelVisibility,
            grid_scale.SetYAxisLabelVisibility,
            grid_scale.SetZAxisLabelVisibility,
        ][axis]

        v1 = f"{final_bounds[axis * 2]:g}"
        v2 = f"{final_bounds[axis * 2 + 1]:g}"
        v_mid = f"{(final_bounds[axis * 2] + final_bounds[axis * 2 + 1]) / 2:g}"

        char_width = 8
        len1 = len(v1) * char_width
        len2 = len(v2) * char_width
        len_mid = len(v_mid) * char_width

        hide_threshold = max(len1, len2) + 15
        two_labels_threshold = (len1 + len2) * 1.1 + 30
        three_labels_threshold = (len1 + len2 + len_mid) * 1.2 + 45

        labels_visible = dist >= hide_threshold
        visibility_setter(labels_visible)
        if not labels_visible:
            return
        if dist < two_labels_threshold:
            labels = vtkStringArray()
            labels.InsertNextValue(v1)
            labels.InsertNextValue(v2)
            grid_scale.SetAxisLabels(axis, labels)
        elif dist < three_labels_threshold:
            labels = vtkStringArray()
            labels.InsertNextValue(v1)
            labels.InsertNextValue(v_mid)
            labels.InsertNextValue(v2)
            grid_scale.SetAxisLabels(axis, labels)
        else:
            grid_scale.SetAxisLabels(axis, None)

    def visible_scalar_bars(
        self, data_id: str, pipeline: VtkPipeline, viewer_object: ViewerObject
    ) -> list[tuple[vtkScalarBarActor, str, str, VtkPipeline]]:
        visible_bars: list[tuple[vtkScalarBarActor, str, str, VtkPipeline]] = []
        scalar_bar = viewer_object.scalar_bar
        if scalar_bar.GetVisibility() and scalar_bar.GetLookupTable() is not None:
            # The mapper of the viewer colours by name: the shared data has no active scalars
            attr_name = viewer_object.mapper.GetArrayName() or "Attribute"
            visible_bars.append((scalar_bar, attr_name, data_id, pipeline))

        points_bar = viewer_object.points_scalar_bar
        if (
            points_bar is not None
            and viewer_object.points_mapper is not None
            and points_bar.GetVisibility()
            and points_bar.GetLookupTable() is not None
        ):
            points_attr_name = viewer_object.points_mapper.GetArrayName()
            visible_bars.append((points_bar, points_attr_name, data_id, pipeline))

        edges_bar = viewer_object.edges_scalar_bar
        if (
            edges_bar is not None
            and viewer_object.edges_mapper is not None
            and edges_bar.GetVisibility()
            and edges_bar.GetLookupTable() is not None
        ):
            edges_attr_name = viewer_object.edges_mapper.GetArrayName()
            visible_bars.append((edges_bar, edges_attr_name, data_id, pipeline))

        for attr_name, model_bar in viewer_object.scalar_bars.items():
            if model_bar.actor.GetVisibility() and model_bar.actor.GetLookupTable() is not None:
                visible_bars.append((model_bar.actor, attr_name, data_id, pipeline))
        return visible_bars

    def update_scalar_bars_layout(self, viewer: Viewer, min_start: float = 0.0) -> None:
        """Lay the visible bars out in rows from the bottom of the image, or from min_start, in
        normalized viewport coordinates, when it is higher."""
        database = self.get_data_base()
        visible_bars = [
            bar
            for data_id, viewer_object in viewer.objects.items()
            for bar in self.visible_scalar_bars(data_id, database[data_id], viewer_object)
        ]

        if not visible_bars:
            return

        start_x = 0.22
        start_y = 0.04
        margin_x = 0.03
        margin_y = 0.04

        cols = 5
        actual_width = 0.10
        row_height = 0.12
        rows = math.ceil(len(visible_bars) / cols)
        # Without room for every row, the bars stay in the image rather than above min_start
        highest_start = 1.0 - rows * row_height - (rows - 1) * margin_y
        start_y = max(start_y, min(min_start, highest_start))
        text_style = viewer.text_style

        for i, (bar, attr_name, data_id, pipeline) in enumerate(visible_bars):
            dataset = pipeline.filter.GetOutputDataObject(0)
            data_name = dataset.GetObjectName() if dataset and dataset.GetObjectName() else data_id

            bar.UnconstrainedFontSizeOn()
            bar.GetLabelTextProperty().SetFontSize(14)
            bar.GetTitleTextProperty().SetFontSize(14)
            apply_text_property(bar.GetLabelTextProperty(), text_style)
            apply_text_property(bar.GetTitleTextProperty(), text_style)
            bar.GetLabelTextProperty().ShadowOff()
            bar.GetTitleTextProperty().ShadowOff()

            if data_name:
                if len(data_name) > MAX_DATA_NAME_LENGTH:
                    data_name = data_name[: MAX_DATA_NAME_LENGTH - 3] + "..."
                bar.SetTitle(f"{attr_name}\n({data_name})\n")
                bar.GetTitleTextProperty().SetVerticalJustificationToTop()
                bar.GetTitleTextProperty().SetLineOffset(0.0)
                bar.SetBarRatio(0.15)
                bar_height = 0.12
            else:
                bar.SetTitle(f"{attr_name}\n")
                bar.GetTitleTextProperty().SetVerticalJustificationToTop()
                bar.GetTitleTextProperty().SetLineOffset(0.0)
                bar.SetBarRatio(0.4)
                bar_height = 0.08

            bar.SetNumberOfLabels(2)
            bar.SetLabelFormat("%g")
            bar.SetOrientationToHorizontal()

            row = i // cols
            col = i % cols

            x = start_x + col * (actual_width + margin_x)
            y = start_y + row * (row_height + margin_y)

            bar.GetPositionCoordinate().SetCoordinateSystemToNormalizedViewport()
            bar.GetPositionCoordinate().SetValue(x, y)
            bar.SetWidth(actual_width)
            bar.SetHeight(bar_height)

    def refresh_basemaps(self, viewer: Viewer) -> None:
        """Rebuild the basemaps of a viewer about to be drawn, when a change moved them."""
        if viewer.basemaps_dirty:
            viewer.basemaps_dirty = False
            update_basemaps(self.get_data_base(), viewer)

    def render(self, viewer_id: str) -> None:
        """Push the image of a viewer."""
        viewer = self.get_viewer(viewer_id)
        self.refresh_basemaps(viewer)
        self.update_grid_scale_and_clipping_range(viewer)
        self.getSharedObject("publisher").imagePush({"view": viewer.view_id})

    def register_object(self, data_id: str, data: VtkPipeline) -> None:
        self.get_data_base()[data_id] = data

    def deregister_object(self, data_id: str) -> None:
        if data_id in self.get_data_base():
            del self.get_data_base()[data_id]
