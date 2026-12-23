from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING, cast

# Third party imports
from vtkmodules.vtkCommonDataModel import vtkPolyData
from vtkmodules.vtkRenderingCore import vtkCompositePolyDataMapper

# Local application imports
from opengeodeweb_viewer.basemap_compose import basemap_texture, textures, viewer_texture
from opengeodeweb_viewer.basemap_drape import (
    BASEMAP_POLYGON_OFFSET_UNITS,
    DETAIL_DRAPE_POLYGON_OFFSET_UNITS,
    DETAIL_POLYGON_OFFSET_UNITS,
    clipped_to_bounds,
    drape_actor,
    drape_polydata,
    shown_top_surfaces,
    style_basemap,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from vtkmodules.vtkRenderingCore import vtkProp

    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
    from opengeodeweb_viewer.viewer import Viewer, ViewerObject
    from opengeodeweb_viewer.vtk_pipeline import BasemapState, VtkPipeline


def compose(basemap: BasemapState, shape: tuple[int, ...]) -> None:
    full, around = textures(basemap.maps, basemap.images, basemap.layers, shape)
    basemap.has_pixels = bool(full[..., 3].any())
    basemap.around_has_pixels = (
        basemap.has_pixels if around is full else around is not None and bool(around[..., 3].any())
    )
    basemap.full_texture = basemap_texture(full)
    # One composition for both when nothing is cropped: share its texture
    basemap.around_texture = (
        basemap.full_texture
        if around is full
        else (None if around is None else basemap_texture(around))
    )


def style_basemap_object(basemap: BasemapState, viewer_object: ViewerObject) -> None:
    """A basemap is drawn the same in every viewer: its actor gets the basemap style."""
    style_basemap(
        viewer_object.actor,
        viewer_object.mapper,
        BASEMAP_POLYGON_OFFSET_UNITS if basemap.detail_of is None else DETAIL_POLYGON_OFFSET_UNITS,
    )


def basemaps(
    database: Mapping[str, VtkPipeline],
) -> list[tuple[VtkPipeline, BasemapState]]:
    return [
        (pipeline, pipeline.basemap)
        for pipeline in database.values()
        if pipeline.basemap is not None
    ]


def pipeline_surfaces(pipeline: VtkPipeline, viewer_object: ViewerObject) -> list[vtkPolyData]:
    """Visible surfaces of a data in a viewer, after clipping, threshold, shrink and explosion."""
    return [shown for shown, _ in pipeline_surface_pairs(pipeline, viewer_object)]


def pipeline_surface_pairs(
    pipeline: VtkPipeline, viewer_object: ViewerObject
) -> list[tuple[vtkPolyData, vtkPolyData]]:
    """Visible surfaces of a data as shown, each with its geometry before explosion."""
    if not viewer_object.actor.GetVisibility():
        return []
    mapper = viewer_object.mapper
    filters = viewer_object.filters
    if isinstance(mapper, vtkCompositePolyDataMapper):
        attributes = mapper.GetCompositeDataDisplayAttributes()
        types = pipeline.block_component_types()
        # The filter output is the data before explosion, with the same flat indices
        originals = (
            pipeline.extract_blocks(filters.filter.GetOutputDataObject(0))
            if filters.explode_factor > 0
            else filters.block_data_sets
        )
        return [
            (block, original)
            for index, (block, original) in enumerate(
                zip(filters.block_data_sets, originals, strict=False)
            )
            if types.get(index) == "surfaces"
            and isinstance(block, vtkPolyData)
            and isinstance(original, vtkPolyData)
            and attributes.GetBlockVisibility(block)
        ]
    # Solids are unstructured grids: only polydata readers hold surfaces
    if not isinstance(pipeline.reader.GetOutputDataObject(0), vtkPolyData):
        return []
    output = filters.filter.GetOutput()
    return [(output, output)] if output.GetNumberOfPolys() > 0 else []


def drape_planes(viewer: Viewer, basemap: BasemapState) -> list[Plane]:
    """The clipping planes, in the viewer, of the georeferenced data the basemap lies under."""
    return next(
        (
            viewer.objects[data_id].filters.clipping_planes
            for data_id in basemap.drape_ids
            if data_id in viewer.objects and viewer.objects[data_id].filters.clipping_planes
        ),
        [],
    )


def basemaps_follow(
    database: Mapping[str, VtkPipeline], viewers: Iterable[Viewer], data_ids: Iterable[str]
) -> bool:
    draped = {data_id for _, basemap in basemaps(database) for data_id in basemap.drape_ids}
    viewers = list(viewers)
    # Exploded data lift the flat map, and an unknown id may be anything
    return any(
        data_id in draped
        or (pipeline := database.get(data_id)) is None
        or pipeline.basemap is not None
        or any(
            data_id in viewer.objects and viewer.objects[data_id].filters.explode_factor > 0
            for viewer in viewers
        )
        for data_id in data_ids
    )


def basemap_actors(database: Mapping[str, VtkPipeline], viewer: Viewer) -> set[vtkProp]:
    """The basemap spans a margin around the data: the grid measures the data."""
    return {
        actor
        for data_id, _ in viewer_basemaps(database, viewer)
        for actor in (viewer.objects[data_id].actor, viewer.objects[data_id].drape_actor)
        if actor is not None
    }


def viewer_basemaps(
    database: Mapping[str, VtkPipeline], viewer: Viewer
) -> list[tuple[str, BasemapState]]:
    """The basemaps shown by a viewer."""
    return [
        (data_id, pipeline.basemap)
        for data_id, pipeline in database.items()
        if pipeline.basemap is not None and data_id in viewer.objects
    ]


def update_basemaps(database: Mapping[str, VtkPipeline], viewer: Viewer) -> None:
    exploded_tops = [
        viewer_object.actor.GetBounds()[5]
        for data_id, viewer_object in viewer.objects.items()
        if database[data_id].basemap is None
        and viewer_object.filters.explode_factor > 0
        and viewer_object.actor.GetVisibility()
    ]
    # A detail reads what its base just drew
    for data_id, basemap in sorted(
        viewer_basemaps(database, viewer), key=lambda item: item[1].detail_of is not None
    ):
        viewer_object = viewer.objects[data_id]
        if viewer_object.drape_actor is not None:
            viewer.renderer.RemoveActor(viewer_object.drape_actor)
            viewer_object.drape_actor = None
        if basemap.detail_of is None:
            _update_base(database, viewer, data_id, exploded_tops)
        else:
            _update_detail(database, viewer, data_id)


def _update_base(
    database: Mapping[str, VtkPipeline],
    viewer: Viewer,
    data_id: str,
    exploded_tops: list[float],
) -> None:
    pipeline = database[data_id]
    viewer_object = viewer.objects[data_id]
    basemap = cast("BasemapState", pipeline.basemap)
    if basemap.full_texture is None:
        return
    # Only georeferenced data: the front sends their ids
    data = [
        (database[drape_id], viewer.objects[drape_id])
        for drape_id in basemap.drape_ids
        if drape_id in database
        and drape_id in viewer.objects
        and viewer.objects[drape_id].actor.GetVisibility()
    ]
    draped: list[vtkPolyData] = []
    if data:
        # Chosen before explosion, which may lift a horizon above the topography
        surfaces = [
            pair
            for data_pipeline, data_object in data
            for pair in pipeline_surface_pairs(data_pipeline, data_object)
        ]
        draped = shown_top_surfaces(surfaces)
    dataset = cast("vtkPolyData", pipeline.reader.GetOutputAsDataSet())
    basemap_top = dataset.GetBounds()[5]
    if draped:
        viewer_object.drape_actor = drape_actor(
            drape_polydata(draped, dataset), viewer_texture(basemap.full_texture)
        )
        viewer.renderer.AddActor(viewer_object.drape_actor)
        # The flat map goes under the draped relief
        lift = min(surface.GetBounds()[4] for surface in draped) - basemap_top
    else:
        # Exploded blocks move away from their center, up or down and sideways:
        # the flat map rises above the highest one, never below its place,
        # and keeps its extent, so blocks moved sideways may reach past its edges
        lift = max([0.0, *(top - basemap_top for top in exploded_tops)])
    viewer_object.actor.SetPosition(0.0, 0.0, lift)
    viewer_object.draped_surfaces = draped
    retexture(pipeline, viewer_object, viewer)


def _update_detail(database: Mapping[str, VtkPipeline], viewer: Viewer, data_id: str) -> None:
    pipeline = database[data_id]
    viewer_object = viewer.objects[data_id]
    detail = cast("BasemapState", pipeline.basemap)
    base = database.get(detail.detail_of or "")
    base_object = viewer.objects.get(detail.detail_of or "")
    if base is None or base.basemap is None or base_object is None or detail.full_texture is None:
        viewer_object.actor.SetVisibility(False)  # noqa: FBT003 VTK API
        return
    dataset = cast("vtkPolyData", pipeline.reader.GetOutputAsDataSet())
    draped = clipped_to_bounds(base_object.draped_surfaces, dataset.GetBounds())
    if draped:
        viewer_object.drape_actor = drape_actor(
            drape_polydata(draped, dataset),
            viewer_texture(detail.full_texture),
            DETAIL_DRAPE_POLYGON_OFFSET_UNITS,
        )
        viewer.renderer.AddActor(viewer_object.drape_actor)
    # Coplanar with its base: the same height, the same crop rule
    viewer_object.actor.SetPosition(0.0, 0.0, base_object.actor.GetPosition()[2])
    retexture(pipeline, viewer_object, viewer)


def is_draped(basemap: BasemapState, viewer_object: ViewerObject, viewer: Viewer) -> bool:
    """Whether a basemap, or the base of a detail, drapes a surface in a viewer: its flat map
    then shows only the maps not cropped."""
    return bool(viewer.objects.get(basemap.detail_of or "", viewer_object).draped_surfaces)


def retexture(pipeline: VtkPipeline, viewer_object: ViewerObject, viewer: Viewer) -> None:
    basemap = pipeline.basemap
    if basemap is None or basemap.full_texture is None:
        return
    # Without draped surface, cropping would hide the whole map: the flat map shows every map
    around = basemap.around_texture
    draped = is_draped(basemap, viewer_object, viewer)
    viewer_object.actor.SetTexture(
        viewer_texture(around if draped and around is not None else basemap.full_texture)
    )
    # Hiding the flat map with nothing draped would hide the whole map
    flat_visible = around is not None or not draped
    viewer_object.actor.SetVisibility(viewer_object.visibility and flat_visible)
    if viewer_object.drape_actor is not None:
        viewer_object.drape_actor.SetTexture(viewer_texture(basemap.full_texture))
        viewer_object.drape_actor.SetVisibility(viewer_object.visibility)
