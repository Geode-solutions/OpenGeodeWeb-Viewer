import logging

# Standard library imports
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, TypedDict, cast

# Third party imports
from opengeodeweb_microservice.schemas import get_schemas_dict
from vtkmodules.vtkCommonDataModel import (
    vtkBoundingBox,
    vtkCompositeDataSet,
    vtkDataSet,
    vtkMultiBlockDataSet,
)
from vtkmodules.vtkFiltersCore import vtkAppendDataSets
from vtkmodules.vtkIOXML import vtkXMLMultiBlockDataReader
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkCompositePolyDataMapper,
)

# Local application imports
from opengeodeweb_viewer.object.object_methods import VtkObjectView
from opengeodeweb_viewer.typed_rpc import typed_rpc
from opengeodeweb_viewer.utils_functions import (
    AttributeProtocol,
    create_color_transfer_function,
    deterministic_color,
)
from opengeodeweb_viewer.vtk_pipeline import (
    BlockStyle,
    EdgesWidthActor,
    ModelEdgesStyle,
    ModelPointsStyle,
    ModelScalarBar,
    PointsSizeActor,
    VtkPipeline,
)
from opengeodeweb_viewer.vtm_prefetch import prefetch_vtm_pieces

from . import schemas

if TYPE_CHECKING:
    from collections.abc import Callable
    from enum import Enum

    from opengeodeweb_viewer.scene import Scene, SceneObject

logger = logging.getLogger(__name__)


class ColorProtocol(Protocol):
    red: int
    green: int
    blue: int
    alpha: float


class ModelColorParams(Protocol):
    """The params of the color RPC of every model component."""

    @property
    def scene_id(self) -> str: ...
    @property
    def id(self) -> str: ...
    @property
    def block_ids(self) -> list[int]: ...
    @property
    def color_mode(self) -> Enum: ...
    @property
    def color(self) -> ColorProtocol | None: ...
    @property
    def collection_id(self) -> str | None: ...


class ColorRGBA(TypedDict):
    red: int
    green: int
    blue: int
    alpha: float


class ColorResult(TypedDict):
    viewer_id: int
    geode_id: str
    color: ColorRGBA


POINTS_COMPONENT_TYPES = ("lines", "surfaces", "blocks")
# Lines are edges themselves and corners have none, so only these components get an edges style
EDGES_COMPONENT_TYPES = ("surfaces", "blocks")


def block_style(attribute: AttributeProtocol) -> BlockStyle:
    return BlockStyle(
        name=attribute.name,
        attribute_location="point",
        points=attribute.points,
        minimum=attribute.minimum,
        maximum=attribute.maximum,
        item=attribute.item,
        no_data_color=attribute.no_data_color,
    )


class VtkModelView(VtkObjectView):
    model_prefix = "opengeodeweb_viewer.model."
    model_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(self) -> None:
        super().__init__()

    def apply_color(self, params: ModelColorParams) -> list[ColorResult]:
        pipeline = self.get_vtk_pipeline(params.id)
        scene, scene_object = self.scene_and_object(params.scene_id, params.id)
        color_mode = params.color_mode.value
        color = params.color
        collection_id = params.collection_id
        mapper = scene_object.mapper
        if not isinstance(mapper, vtkCompositePolyDataMapper):
            return []
        attr = mapper.GetCompositeDataDisplayAttributes()
        logger.debug("attr=%s", attr)
        colors: list[ColorResult] = []
        for block_id in params.block_ids:
            scene_object.get_block_style(block_id)
            scene_object.clear_block_scalars(pipeline, block_id)
            block_dataset = pipeline.block_data_sets[block_id]
            if isinstance(block_dataset, vtkDataSet):
                if color_mode == "random":
                    geode_id = pipeline.block_geode_ids[block_id]
                    red, green, blue = deterministic_color(
                        collection_id or f"{geode_id}_{block_id}"
                    )
                    attr.SetBlockColor(block_dataset, [red, green, blue])
                    attr.SetBlockOpacity(block_dataset, 1.0)
                    colors.append(
                        {
                            "viewer_id": block_id,
                            "geode_id": str(geode_id),
                            "color": {
                                "red": round(red * 255),
                                "green": round(green * 255),
                                "blue": round(blue * 255),
                                "alpha": 1.0,
                            },
                        }
                    )
                elif color is not None:
                    red, green, blue, alpha = (
                        color.red / 255,
                        color.green / 255,
                        color.blue / 255,
                        color.alpha,
                    )
                    attr.SetBlockColor(block_dataset, [red, green, blue])
                    attr.SetBlockOpacity(block_dataset, alpha)
        mapper.Modified()
        self.setup_model_color_map(scene, scene_object)
        return colors

    @staticmethod
    def scalar_bar_key(active_attrs: dict[str, BlockStyle], style: BlockStyle, label: str) -> str:
        # Styles sharing the same color map share a scalar bar,
        # the key only grows to tell them apart
        name = style["name"]
        item = style["item"]
        minimum = style["minimum"]
        maximum = style["maximum"]
        points = style["points"]
        attr_key = name
        if attr_key in active_attrs and (
            active_attrs[attr_key]["item"] != item
            or active_attrs[attr_key]["minimum"] != minimum
            or active_attrs[attr_key]["maximum"] != maximum
            or active_attrs[attr_key]["points"] != points
        ):
            attr_key = f"{name} (Item {item + 1})" if item > 0 else name
            if attr_key in active_attrs and (
                active_attrs[attr_key]["minimum"] != minimum
                or active_attrs[attr_key]["maximum"] != maximum
                or active_attrs[attr_key]["points"] != points
            ):
                attr_key = f"{attr_key} [{minimum:g}, {maximum:g}]"
                if attr_key in active_attrs and active_attrs[attr_key]["points"] != points:
                    attr_key = f"{attr_key} (Block {label})"
        return attr_key

    def setup_model_color_map(self, scene: Scene, scene_object: SceneObject) -> None:
        # Points attributes join the polygons ones, so identical color maps share one scalar bar
        displayed_styles = (
            [
                (block_id, str(block_id), style)
                for block_id, style in scene_object.block_styles.items()
            ]
            + [
                (block_id, f"{block_id} points", points_style.attribute)
                for block_id, points_style in scene_object.points_block_styles.items()
                if points_style.attribute is not None and points_style.visibility
            ]
            + [
                (block_id, f"{block_id} edges", edges_style.attribute)
                for block_id, edges_style in scene_object.edges_block_styles.items()
                if edges_style.attribute is not None and edges_style.visibility
            ]
        )
        active_attrs: dict[str, BlockStyle] = {}
        active_block_ids: dict[str, list[int]] = {}
        for block_id, label, style in displayed_styles:
            if style["name"]:
                attr_key = self.scalar_bar_key(active_attrs, style, label)
                active_attrs[attr_key] = style
                bar_block_ids = active_block_ids.setdefault(attr_key, [])
                if block_id not in bar_block_ids:
                    bar_block_ids.append(block_id)
        for name, style in active_attrs.items():
            if name not in scene_object.scalar_bars:
                scene_object.scalar_bars[name] = ModelScalarBar()
                scene.renderer.AddViewProp(scene_object.scalar_bars[name].actor)
            scene_object.scalar_bars[name].block_ids = active_block_ids[name]
            bar = scene_object.scalar_bars[name].actor
            item = style["item"]
            minimum = style["minimum"]
            maximum = style["maximum"]
            points = style["points"]
            no_data_color = style["no_data_color"]
            lut = create_color_transfer_function(points, minimum, maximum, item, no_data_color)
            bar.SetLookupTable(lut)
            bar.SetVisibility(scene_object.actor.GetVisibility())
        for name, scalar_bar in scene_object.scalar_bars.items():
            if name not in active_attrs:
                scalar_bar.actor.VisibilityOff()

        self.update_scalar_bars_layout(scene)

    def display_attribute_on_vertices(
        self, scene_id: str, data_id: str, block_ids: list[int], attribute: AttributeProtocol
    ) -> None:
        self.display_attribute_on_blocks(scene_id, data_id, block_ids, attribute, "point")

    def display_attribute_on_cells(
        self, scene_id: str, data_id: str, block_ids: list[int], attribute: AttributeProtocol
    ) -> None:
        self.display_attribute_on_blocks(scene_id, data_id, block_ids, attribute, "cell")

    def display_attribute_on_blocks(
        self,
        scene_id: str,
        data_id: str,
        block_ids: list[int],
        attribute: AttributeProtocol,
        location: Literal["point", "cell"],
    ) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        for block_id in block_ids:
            style = scene_object.get_block_style(block_id)
            style["name"] = attribute.name
            style["item"] = attribute.item
            style["attribute_location"] = location
            style["points"] = attribute.points
            style["minimum"] = attribute.minimum
            style["maximum"] = attribute.maximum
            style["no_data_color"] = attribute.no_data_color
            scene_object.update_block_colors(pipeline, block_id)
        self.setup_model_color_map(scene, scene_object)

    @staticmethod
    def ensure_model_points_styles(
        pipeline: VtkPipeline, scene_object: SceneObject
    ) -> dict[int, ModelPointsStyle]:
        # Components points leave the main actor once styled individually
        if scene_object.points_block_styles:
            return scene_object.points_block_styles
        main_property = scene_object.actor.GetProperty()
        for block_id, component_type in pipeline.block_component_types().items():
            if component_type in POINTS_COMPONENT_TYPES:
                scene_object.points_block_styles[block_id] = ModelPointsStyle(
                    size=main_property.GetPointSize(),
                    visibility=bool(main_property.GetVertexVisibility()),
                )
        main_property.VertexVisibilityOff()
        return scene_object.points_block_styles

    @staticmethod
    def sync_points_size_actors(
        pipeline: VtkPipeline, scene: Scene, scene_object: SceneObject
    ) -> None:
        renderer = scene.renderer
        sizes = {style.size for style in scene_object.points_block_styles.values()}
        for size in list(scene_object.points_size_actors):
            if size not in sizes:
                renderer.RemoveActor(scene_object.points_size_actors.pop(size).actor)
        main_property = scene_object.actor.GetProperty()
        for size in sizes - scene_object.points_size_actors.keys():
            mapper = vtkCompositePolyDataMapper()
            mapper.SetInputDataObject(scene_object.mapper.GetInputDataObject(0, 0))
            mapper.ScalarVisibilityOn()
            mapper.SetColorModeToMapScalars()
            mapper.SetResolveCoincidentTopologyPointOffsetParameter(-2)
            actor = vtkActor()
            actor.SetMapper(mapper)
            actor.PickableOff()
            actor.SetVisibility(scene_object.actor.GetVisibility())
            points_property = actor.GetProperty()
            points_property.SetRepresentationToPoints()
            points_property.SetPointSize(size)
            points_property.SetColor(*main_property.GetVertexColor())
            scene_object.points_size_actors[size] = PointsSizeActor(mapper=mapper, actor=actor)
        # Bigger points are drawn first so smaller coincident ones stay visible on top
        for size in sorted(scene_object.points_size_actors, reverse=True):
            renderer.RemoveActor(scene_object.points_size_actors[size].actor)
            renderer.AddActor(scene_object.points_size_actors[size].actor)
        scene_object.update_points_size_actors(pipeline)

    def update_component_points(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        update: Callable[[ModelPointsStyle], None],
    ) -> None:
        """Apply update to the points style of each component, then redraw the points actors."""
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        styles = self.ensure_model_points_styles(pipeline, scene_object)
        component_types = pipeline.block_component_types()
        for block_id in block_ids:
            if block_id in styles and component_types.get(block_id) == component_type:
                update(styles[block_id])
        self.sync_points_size_actors(pipeline, scene, scene_object)
        self.setup_model_color_map(scene, scene_object)

    def set_component_points_visibility(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        *,
        visibility: bool,
    ) -> None:
        def update(style: ModelPointsStyle) -> None:
            style.visibility = visibility

        self.update_component_points(scene_id, data_id, component_type, block_ids, update)

    def set_component_points_color(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        color: ColorProtocol,
    ) -> None:
        def update(style: ModelPointsStyle) -> None:
            style.color = (color.red / 255, color.green / 255, color.blue / 255)
            style.opacity = color.alpha
            style.attribute = None

        self.update_component_points(scene_id, data_id, component_type, block_ids, update)

    def set_component_points_attribute(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        attribute: AttributeProtocol,
    ) -> None:
        def update(style: ModelPointsStyle) -> None:
            style.attribute = block_style(attribute)

        self.update_component_points(scene_id, data_id, component_type, block_ids, update)

    def set_component_points_size(
        self, scene_id: str, data_id: str, component_type: str, block_ids: list[int], size: float
    ) -> None:
        def update(style: ModelPointsStyle) -> None:
            style.size = size

        self.update_component_points(scene_id, data_id, component_type, block_ids, update)

    def set_model_points_visibility_on_all(
        self, scene_id: str, data_id: str, *, visibility: bool
    ) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        if not scene_object.points_block_styles:
            self.set_points_visibility(scene_id, data_id, visibility=visibility)
            return
        for style in scene_object.points_block_styles.values():
            style.visibility = visibility
        self.sync_points_size_actors(pipeline, scene, scene_object)
        self.setup_model_color_map(scene, scene_object)

    def set_model_points_size_on_all(self, scene_id: str, data_id: str, size: float) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        self.set_points_size(scene_id, data_id, size)
        for style in scene_object.points_block_styles.values():
            style.size = size
        self.sync_points_size_actors(pipeline, scene, scene_object)

    @staticmethod
    def ensure_model_edges_styles(
        pipeline: VtkPipeline, scene_object: SceneObject
    ) -> dict[int, ModelEdgesStyle]:
        # Components edges leave the main actor once styled individually
        if scene_object.edges_block_styles:
            return scene_object.edges_block_styles
        main_property = scene_object.actor.GetProperty()
        red, green, blue = main_property.GetEdgeColor()
        for block_id, component_type in pipeline.block_component_types().items():
            if component_type in EDGES_COMPONENT_TYPES:
                scene_object.edges_block_styles[block_id] = ModelEdgesStyle(
                    width=main_property.GetEdgeWidth(),
                    visibility=bool(main_property.GetEdgeVisibility()),
                    color=(red, green, blue),
                )
        main_property.EdgeVisibilityOff()
        return scene_object.edges_block_styles

    def sync_edges_width_actors(
        self, pipeline: VtkPipeline, scene: Scene, scene_object: SceneObject
    ) -> None:
        renderer = scene.renderer
        widths = {style.width for style in scene_object.edges_block_styles.values()}
        for width in list(scene_object.edges_width_actors):
            if width not in widths:
                renderer.RemoveActor(scene_object.edges_width_actors.pop(width).actor)
        for width in widths - scene_object.edges_width_actors.keys():
            mapper = vtkCompositePolyDataMapper()
            mapper.SetInputDataObject(scene_object.mapper.GetInputDataObject(0, 0))
            mapper.ScalarVisibilityOn()
            mapper.SetColorModeToMapScalars()
            self.match_edges_depth_to_polygons(mapper)
            actor = vtkActor()
            actor.SetMapper(mapper)
            actor.PickableOff()
            actor.SetVisibility(scene_object.actor.GetVisibility())
            edges_property = actor.GetProperty()
            edges_property.SetRepresentationToWireframe()
            edges_property.SetLineWidth(width)
            scene_object.edges_width_actors[width] = EdgesWidthActor(mapper=mapper, actor=actor)
            renderer.AddActor(actor)
        scene_object.update_edges_width_actors(pipeline)

    def update_component_edges(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        update: Callable[[ModelEdgesStyle], None],
    ) -> None:
        """Apply update to the edges style of each component, then redraw the edges actors."""
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        styles = self.ensure_model_edges_styles(pipeline, scene_object)
        component_types = pipeline.block_component_types()
        for block_id in block_ids:
            if block_id in styles and component_types.get(block_id) == component_type:
                update(styles[block_id])
        self.sync_edges_width_actors(pipeline, scene, scene_object)
        self.setup_model_color_map(scene, scene_object)

    def set_component_edges_visibility(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        *,
        visibility: bool,
    ) -> None:
        def update(style: ModelEdgesStyle) -> None:
            style.visibility = visibility

        self.update_component_edges(scene_id, data_id, component_type, block_ids, update)

    def set_component_edges_color(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        color: ColorProtocol,
    ) -> None:
        def update(style: ModelEdgesStyle) -> None:
            style.color = (color.red / 255, color.green / 255, color.blue / 255)
            style.opacity = color.alpha
            style.attribute = None

        self.update_component_edges(scene_id, data_id, component_type, block_ids, update)

    def set_component_edges_attribute(
        self,
        scene_id: str,
        data_id: str,
        component_type: str,
        block_ids: list[int],
        attribute: AttributeProtocol,
    ) -> None:
        def update(style: ModelEdgesStyle) -> None:
            style.attribute = block_style(attribute)

        self.update_component_edges(scene_id, data_id, component_type, block_ids, update)

    def set_component_edges_width(
        self, scene_id: str, data_id: str, component_type: str, block_ids: list[int], width: float
    ) -> None:
        def update(style: ModelEdgesStyle) -> None:
            style.width = width

        self.update_component_edges(scene_id, data_id, component_type, block_ids, update)

    def set_model_edges_visibility_on_all(
        self, scene_id: str, data_id: str, *, visibility: bool
    ) -> None:
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        if not scene_object.edges_block_styles:
            self.set_edges_visibility(scene_id, data_id, visibility=visibility)
            return
        for style in scene_object.edges_block_styles.values():
            style.visibility = visibility
        self.sync_edges_width_actors(pipeline, scene, scene_object)
        self.setup_model_color_map(scene, scene_object)

    def set_model_edges_width_on_all(self, scene_id: str, data_id: str, width: float) -> None:
        # The main actor line width would also resize the lines, so edges always use their styles
        pipeline = self.get_vtk_pipeline(data_id)
        scene, scene_object = self.scene_and_object(scene_id, data_id)
        scene_object.actor.GetProperty().SetEdgeWidth(width)
        for style in self.ensure_model_edges_styles(pipeline, scene_object).values():
            style.width = width
        self.sync_edges_width_actors(pipeline, scene, scene_object)

    @typed_rpc(model_prefix, schemas.register_route)
    def register_model(self, params: schemas.Register) -> schemas.RegisterResponse:
        data_id = params.id
        try:
            viewer_data = self.get_viewer_data(data_id)
            file_name = str(viewer_data.viewable_file)

            vtm_path = Path(self.DATA_FOLDER_PATH) / data_id / file_name
            reader = vtkXMLMultiBlockDataReader()
            reader.SetFileName(str(vtm_path))
            prefetch_vtm_pieces(vtm_path)
            reader.Update()
            data = VtkPipeline(reader)
            geometry_output = cast("vtkMultiBlockDataSet", self.setup_pipeline(data, params.name))
            iterator = geometry_output.NewTreeIterator()
            iterator.InitTraversal()
            while not iterator.IsDoneWithTraversal():
                block = iterator.GetCurrentDataObject()
                if block is not None:
                    flat_index = iterator.GetCurrentFlatIndex()
                    while flat_index > len(data.block_data_sets):
                        data.block_data_sets.append(None)
                        data.block_geode_ids.append("")
                    data.block_data_sets.append(block)
                    meta = iterator.GetCurrentMetaData()
                    name = meta.Get(vtkCompositeDataSet.NAME())
                    data.block_geode_ids.append(name)
                iterator.GoToNextItem()
            self.register_object(data_id, data)
        except Exception:
            logger.exception("Error registering model %s", data_id)
            raise
        return schemas.RegisterResponse()

    @typed_rpc(model_prefix, schemas.deregister_route)
    def deregister_model(self, params: schemas.Deregister) -> schemas.DeregisterResponse:
        self.deregister_dataset(params.id)
        return schemas.DeregisterResponse()

    @typed_rpc(model_prefix, schemas.visibility_route)
    def set_model_visibility(self, params: schemas.Visibility) -> schemas.VisibilityResponse:
        self.set_visibility(params.scene_id, params.id, visibility=params.visibility)
        if params.visibility:
            # Bars come back from the displayed attributes, hidden components' ones stay hidden
            self.setup_model_color_map(*self.scene_and_object(params.scene_id, params.id))
        return schemas.VisibilityResponse()

    @typed_rpc(model_prefix, schemas.highlight_route)
    def set_model_highlight(self, params: schemas.Highlight) -> schemas.HighlightResponse:
        pipeline = self.get_vtk_pipeline(params.id)
        highlight = self.get_scene_object(params.scene_id, params.id).highlight
        if params.visibility and params.block_ids:
            append = vtkAppendDataSets()
            for i in params.block_ids:
                block = pipeline.block_data_sets[i] if i < len(pipeline.block_data_sets) else None
                if isinstance(block, vtkDataSet):
                    append.AddInputData(block)
            append.Update()
            highlight.mapper.SetInputDataObject(append.GetOutput())
        else:
            highlight.mapper.SetInputConnection(highlight.extract_selection.GetOutputPort())
        highlight.actor.SetVisibility(params.visibility)
        self.render(params.scene_id)
        return schemas.HighlightResponse()

    @typed_rpc(model_prefix, schemas.get_blocks_bounds_route)
    def get_blocks_bounds(self, params: schemas.GetBlocksBounds) -> schemas.GetBlocksBoundsResponse:
        pipeline = self.get_vtk_pipeline(params.id)
        bbox = vtkBoundingBox()
        for block_id in params.block_ids:
            if isinstance(block := pipeline.block_data_sets[block_id], vtkDataSet):
                bbox.AddBounds(block.GetBounds())

        bounds = [0.0] * 6
        bbox.GetBounds(bounds)
        return schemas.GetBlocksBoundsResponse(bounds=bounds)
