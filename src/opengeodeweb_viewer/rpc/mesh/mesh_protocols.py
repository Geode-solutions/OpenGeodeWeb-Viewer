import logging

# Standard library imports
from pathlib import Path
from typing import TYPE_CHECKING

from opengeodeweb_microservice.database.data import Data

# Third party imports
from opengeodeweb_microservice.schemas import get_schemas_dict
from vtkmodules.vtkIOXML import vtkXMLGenericDataObjectReader, vtkXMLImageDataReader
from vtkmodules.vtkRenderingCore import (
    vtkDataSetMapper,
    vtkTexture,
)

# Local application imports
from opengeodeweb_viewer.basemap_compose import mosaic, read_tiles
from opengeodeweb_viewer.basemap_pipeline import compose, retexture, style_basemap_object
from opengeodeweb_viewer.object.object_methods import VtkObjectView
from opengeodeweb_viewer.typed_rpc import typed_rpc
from opengeodeweb_viewer.utils_functions import (
    AttributeProtocol,
    create_color_transfer_function,
)
from opengeodeweb_viewer.vtk_pipeline import BasemapState, ColorMapKey

from . import schemas

if TYPE_CHECKING:
    from collections.abc import Mapping

    from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor

    from opengeodeweb_viewer.basemap_compose import LayerState
    from opengeodeweb_viewer.viewer import Viewer, ViewerObject

logger = logging.getLogger(__name__)

DEFAULT_TILE_SIZE = 256
# The Back writes the tiles of every source in this folder of the basemap data
TILES_FOLDER = "tiles"


def check_source_folder(name: str) -> None:
    """A source folder is a folder of the tiles, never a path out of them."""
    if name in ("", ".", "..") or "/" in name or "\\" in name:
        msg = f"Invalid basemap source {name!r}: expected a plain folder name"
        raise ValueError(msg)


def _state_values(
    states: Mapping[str, LayerState],
) -> dict[str, tuple[bool, float, bool]]:
    return {name: (state.visible, state.opacity, state.crop) for name, state in states.items()}


class VtkMeshView(VtkObjectView):
    mesh_prefix = "opengeodeweb_viewer.mesh."
    mesh_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(self) -> None:
        super().__init__()

    @typed_rpc(mesh_prefix, schemas.register_route)
    def register_mesh(self, params: schemas.Register) -> schemas.RegisterResponse:
        logger.debug("%s", self.mesh_schemas_dict["register"])
        self.register_dataset(params.id, params.name, vtkXMLGenericDataObjectReader())
        return schemas.RegisterResponse()

    @typed_rpc(mesh_prefix, schemas.deregister_route)
    def deregister_mesh(self, params: schemas.Deregister) -> schemas.DeregisterResponse:
        self.deregister_dataset(params.id)
        return schemas.DeregisterResponse()

    @typed_rpc(mesh_prefix, schemas.visibility_route)
    def set_mesh_visibility(self, params: schemas.Visibility) -> schemas.VisibilityResponse:
        self.set_visibility(params.viewer_id, params.id, visibility=params.visibility)
        return schemas.VisibilityResponse()

    @typed_rpc(mesh_prefix, schemas.color_route)
    def set_mesh_color(self, params: schemas.Color) -> schemas.ColorResponse:
        color = params.color
        self.set_color(params.viewer_id, params.id, color)
        return schemas.ColorResponse()

    @typed_rpc(mesh_prefix, schemas.apply_textures_route)
    def mesh_apply_textures(self, params: schemas.ApplyTextures) -> schemas.ApplyTexturesResponse:
        mesh_id = params.id
        viewer_object = self.get_viewer_object(params.viewer_id, mesh_id)
        for tex_info in params.textures:
            texture_id = tex_info.id
            texture_data = Data.get(texture_id)
            if texture_data is None:
                continue
            texture_file = texture_data.viewable_file
            if texture_file is None or not texture_file.lower().endswith(".vti"):
                continue
            texture_file_path = self.get_data_file_path(texture_id)
            texture_reader = vtkXMLImageDataReader()
            texture_reader.SetFileName(texture_file_path)
            texture_reader.Update()
            texture = vtkTexture()
            texture.SetInputConnection(texture_reader.GetOutputPort())
            texture.InterpolateOn()
            # The texture coordinates are the viewer's own: another viewer may map another texture
            viewer_object.set_texture_coordinates(tex_info.texture_name)
            viewer_object.actor.SetTexture(texture)
        return schemas.ApplyTexturesResponse()

    @typed_rpc(mesh_prefix, schemas.apply_basemap_route)
    def mesh_apply_basemap(self, params: schemas.ApplyBasemap) -> schemas.ApplyBasemapResponse:
        folder = Path(self.get_data_file_path(params.id, TILES_FOLDER))
        pipeline = self.get_vtk_pipeline(params.id)
        maps = [(entry.map, list(entry.sources)) for entry in params.maps]
        sources = [source for _, names in maps for source in names]
        for source in sources:
            check_source_folder(source)
        tiles = {source: read_tiles(folder / source) for source in sources}
        # The mosaics are stacked pixel on pixel: every tile must have the same size
        sizes = {
            tile.shape[:2] for source_tiles in tiles.values() for tile in source_tiles.values()
        }
        if len(sizes) > 1:
            msg = f"Basemap tiles of different sizes: {sorted(sizes)}"
            raise ValueError(msg)
        tile_shape = sizes.pop() if sizes else (DEFAULT_TILE_SIZE, DEFAULT_TILE_SIZE)
        # Built whole before it replaces the previous one: an invalid folder leaves it as it was
        basemap = BasemapState(
            maps=maps,
            images={
                source: mosaic(source_tiles, params.columns, params.rows, tile_shape)
                for source, source_tiles in tiles.items()
            },
            layers={layer.map: layer for layer in params.layers},
            detail_of=params.detail_of,
            attribution=params.attribution or "",
        )
        compose(basemap, (params.rows * tile_shape[0], params.columns * tile_shape[1]))
        output = pipeline.reader.GetOutputAsDataSet()
        output.GetPointData().SetTCoords(output.GetPointData().GetArray("basemap_uv"))
        self.refresh_filters(pipeline)
        # A basemap is a global setting: every viewer showing the data draws it
        for viewer_object in self.viewer_objects_of(pipeline):
            style_basemap_object(basemap, viewer_object)
        if pipeline.basemap is not None:
            basemap.drape_ids = pipeline.basemap.drape_ids
        pipeline.basemap = basemap
        # The base map lies under the data of every viewer; a detail follows the camera of the
        # viewer that asked for it, which adds it
        if basemap.detail_of is None:
            for viewer in self.get_viewers().values():
                self.add_object(viewer, params.id)
        # A basemap rebuilt while the data is clipped or exploded follows it at once
        self.clip_basemaps(params.id)
        self.mark_basemaps_dirty()
        return schemas.ApplyBasemapResponse()

    @typed_rpc(mesh_prefix, schemas.basemap_layers_route)
    def mesh_basemap_layers(self, params: schemas.BasemapLayers) -> schemas.BasemapLayersResponse:
        pipeline = self.get_vtk_pipeline(params.id)
        basemap = pipeline.basemap
        # Before apply_basemap there is no image to compose
        if basemap is None:
            return schemas.BasemapLayersResponse()
        layers: dict[str, LayerState] = {layer.map: layer for layer in params.layers}
        # The same states again: the textures already show them
        if _state_values(layers) == _state_values(basemap.layers):
            return schemas.BasemapLayersResponse()
        basemap.layers = layers
        if basemap.images:
            compose(basemap, next(iter(basemap.images.values())).shape[:2])
            # Same geometry: the existing actors of every viewer only get the new textures
            for viewer in self.get_viewers().values():
                if (viewer_object := viewer.objects.get(params.id)) is not None:
                    retexture(pipeline, viewer_object, viewer)
            # A detail emptied or filled gives its place to the map under it, or takes it
            self.mark_basemaps_dirty()
        return schemas.BasemapLayersResponse()

    @typed_rpc(mesh_prefix, schemas.basemap_drape_route)
    def mesh_basemap_drape(self, params: schemas.BasemapDrape) -> schemas.BasemapDrapeResponse:
        pipeline = self.get_vtk_pipeline(params.id)
        if pipeline.basemap is None:
            msg = f"Data {params.id} is not a basemap: apply_basemap first"
            raise ValueError(msg)
        pipeline.basemap.drape_ids = list(params.data_ids)
        # Cut like the data it now lies under
        self.clip_basemaps(params.id)
        self.mark_basemaps_dirty()
        return schemas.BasemapDrapeResponse()

    def display_attribute_on_vertices(
        self, viewer_id: str, data_id: str, attribute: AttributeProtocol
    ) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        viewer_object.color_by_array(attribute.name, attribute.item, is_point=True)
        self.setup_color_map(viewer, viewer_object, attribute)

    def display_attribute_on_points(
        self, viewer_id: str, data_id: str, attribute: AttributeProtocol
    ) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        self.ensure_points_actor(viewer, viewer_object)
        if viewer_object.points_mapper is None:
            return
        viewer_object.points_color_map_key = self.display_attribute_on_style_mapper(
            viewer_object.points_mapper, viewer_object.points_scalar_bar, attribute
        )
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    def display_attribute_on_edges(
        self, viewer_id: str, data_id: str, attribute: AttributeProtocol
    ) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        self.ensure_edges_actor(viewer, viewer_object)
        if viewer_object.edges_mapper is None:
            return
        viewer_object.edges_color_map_key = self.display_attribute_on_style_mapper(
            viewer_object.edges_mapper, viewer_object.edges_scalar_bar, attribute
        )
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    def display_attribute_on_style_mapper(
        self,
        mapper: vtkDataSetMapper,
        scalar_bar: vtkScalarBarActor | None,
        attribute: AttributeProtocol,
    ) -> ColorMapKey:
        # Field data mode avoids touching the active scalars shared with the polygons
        mapper.ScalarVisibilityOn()
        mapper.SetScalarModeToUsePointFieldData()
        mapper.ColorByArrayComponent(attribute.name, attribute.item)
        lut = create_color_transfer_function(
            attribute.points,
            attribute.minimum,
            attribute.maximum,
            attribute.item,
            attribute.no_data_color,
        )
        lut.SetRange(attribute.minimum, attribute.maximum)
        mapper.SetLookupTable(lut)
        mapper.SetScalarRange(attribute.minimum, attribute.maximum)
        mapper.UseLookupTableScalarRangeOff()
        mapper.InterpolateScalarsBeforeMappingOn()
        # Whether this bar shows or reuses an identical one is decided on each visibility update
        if scalar_bar is not None:
            scalar_bar.SetLookupTable(lut)
        return (
            attribute.name,
            attribute.item,
            attribute.minimum,
            attribute.maximum,
            tuple(attribute.points),
        )

    def display_attribute_on_cells(
        self, viewer_id: str, data_id: str, attribute: AttributeProtocol
    ) -> None:
        viewer, viewer_object = self.viewer_and_object(viewer_id, data_id)
        viewer_object.color_by_array(attribute.name, attribute.item, is_point=False)
        self.setup_color_map(viewer, viewer_object, attribute)

    def setup_color_map(
        self, viewer: Viewer, viewer_object: ViewerObject, attribute: AttributeProtocol
    ) -> None:
        mapper = viewer_object.mapper
        minimum = attribute.minimum
        maximum = attribute.maximum
        lut = create_color_transfer_function(
            attribute.points, minimum, maximum, attribute.item, attribute.no_data_color
        )
        mapper.SetLookupTable(lut)
        viewer_object.color_map_points = list(attribute.points)

        mapper.SetScalarRange(minimum, maximum)
        lut.SetRange(minimum, maximum)
        mapper.UseLookupTableScalarRangeOff()
        mapper.InterpolateScalarsBeforeMappingOn()

        viewer_object.scalar_bar.SetLookupTable(lut)
        viewer_object.scalar_bar.VisibilityOn()
        self.update_style_scalar_bars_visibility(viewer_object)
        self.update_scalar_bars_layout(viewer)

    @typed_rpc(mesh_prefix, schemas.highlight_route)
    def set_mesh_highlight(self, params: schemas.Highlight) -> schemas.HighlightResponse:
        pipeline = self.get_vtk_pipeline(params.id)
        highlight = self.get_viewer_object(params.viewer_id, params.id).highlight
        if params.visibility:
            dataset = pipeline.reader.GetOutputDataObject(0)
            highlight.mapper.SetInputDataObject(dataset)
        else:
            highlight.mapper.SetInputConnection(highlight.extract_selection.GetOutputPort())
        highlight.actor.SetVisibility(params.visibility)
        self.render(params.viewer_id)
        return schemas.HighlightResponse()
