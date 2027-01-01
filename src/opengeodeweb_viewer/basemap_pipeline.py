from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING, cast

# Third party imports
from vtkmodules.vtkCommonCore import vtkMath
from vtkmodules.vtkCommonDataModel import vtkPolyData
from vtkmodules.vtkRenderingCore import vtkCompositePolyDataMapper, vtkTexture

# Local application imports
from opengeodeweb_viewer.basemap_compose import basemap_texture, textures, viewer_texture
from opengeodeweb_viewer.basemap_drape import (
    BASEMAP_POLYGON_OFFSET_UNITS,
    DETAIL_DRAPE_POLYGON_OFFSET_UNITS,
    DETAIL_POLYGON_OFFSET_UNITS,
    DRAPE_POLYGON_OFFSET_UNITS,
    clipped_to_bounds,
    drape_actor,
    drape_polydata,
    shown_top_surfaces,
    style_basemap,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from vtkmodules.vtkRenderingCore import vtkActor, vtkProp

    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
    from opengeodeweb_viewer.viewer import Viewer, ViewerObject
    from opengeodeweb_viewer.viewer.viewer_object import DrapeKey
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


def surface_opacity(viewer_object: ViewerObject, surface: vtkPolyData) -> float:
    """The opacity of a surface of a data as shown: a block may have its own."""
    mapper = viewer_object.mapper
    if isinstance(mapper, vtkCompositePolyDataMapper):
        attributes = mapper.GetCompositeDataDisplayAttributes()
        if attributes.HasBlockOpacity(surface):
            return attributes.GetBlockOpacity(surface)
    return viewer_object.actor.GetProperty().GetOpacity()


def transparent_surfaces(viewer_object: ViewerObject) -> list[vtkPolyData]:
    """The surfaces a basemap drapes that let the data below them be seen."""
    return [
        surface
        for opacity, surfaces in viewer_object.draped_surfaces.items()
        if opacity < 1
        for surface in surfaces
    ]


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
    # Under a transparent relief, the flat map lies under every data
    if any(
        transparent_surfaces(viewer.objects[basemap_id])
        for viewer in viewers
        for basemap_id, _ in viewer_basemaps(database, viewer)
    ):
        return True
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
        for actor in (viewer.objects[data_id].actor, *viewer.objects[data_id].drape_actors.values())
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
        if basemap.detail_of is None:
            _update_base(database, viewer, data_id, exploded_tops)
        else:
            _update_detail(database, viewer, data_id)


def _version(surface: vtkPolyData) -> tuple[str, int]:
    """What changes when a surface is another one, or is modified: Python may wrap the same one
    in another object."""
    return surface.GetAddressAsString("vtkPolyData"), surface.GetMTime()


def _search_top_surfaces(
    viewer_object: ViewerObject, surfaces: list[tuple[vtkPolyData, vtkPolyData]]
) -> list[vtkPolyData]:
    """The top surfaces among these, searched again only when one of them changed: the search
    takes most of the time of an update, and an opacity changes none of them."""
    searched = [(_version(shown), _version(original)) for shown, original in surfaces]
    if searched != viewer_object.searched_surfaces:
        # Chosen before explosion, which may lift a horizon above the topography
        viewer_object.top_surfaces = shown_top_surfaces(surfaces)
        viewer_object.searched_surfaces = searched
    return viewer_object.top_surfaces


def _drapes(
    viewer_object: ViewerObject,
    dataset: vtkPolyData,
    surfaces_by_opacity: dict[float, list[vtkPolyData]],
    offset_units: float,
    bounds: tuple[float, ...] | None = None,
) -> dict[DrapeKey, vtkActor]:
    """A basemap draped on surfaces, or on their parts in bounds: one actor per opacity.

    The actors already there are kept for the same surfaces, which may only change opacity.
    """
    drapes: dict[DrapeKey, vtkActor] = {}
    for opacity, surfaces in surfaces_by_opacity.items():
        if opacity <= 0:
            continue
        key = (_version(dataset), *(_version(surface) for surface in surfaces))
        actor = viewer_object.drape_actors.get(key)
        if actor is None:
            parts = surfaces if bounds is None else clipped_to_bounds(surfaces, bounds)
            if not parts:
                continue
            # retexture gives it its texture
            actor = drape_actor(drape_polydata(parts, dataset), vtkTexture(), offset_units)
        actor.GetProperty().SetOpacity(opacity)
        drapes[key] = actor
    return drapes


def _set_drapes(
    viewer: Viewer, viewer_object: ViewerObject, drapes: dict[DrapeKey, vtkActor]
) -> None:
    previous = viewer_object.drape_actors
    viewer_object.drape_actors = drapes
    for key, actor in previous.items():
        if key not in drapes:
            viewer.renderer.RemoveActor(actor)
    for key, actor in drapes.items():
        if key not in previous:
            viewer.renderer.AddActor(actor)


def _lowest_data(database: Mapping[str, VtkPipeline], viewer: Viewer) -> list[float]:
    """The bottom of each visible data of a viewer."""
    bounds = [
        viewer_object.actor.GetBounds()
        for data_id, viewer_object in viewer.objects.items()
        if database[data_id].basemap is None and viewer_object.actor.GetVisibility()
    ]
    # Data cut away whole has no bounds
    return [data_bounds[4] for data_bounds in bounds if vtkMath.AreBoundsInitialized(data_bounds)]


def _covers(surface: vtkPolyData, flat_bounds: tuple[float, ...]) -> bool:
    """Whether the XY bounds of a flat map are within those of a surface."""
    x_min, x_max, y_min, y_max, _, _ = surface.GetBounds()
    return (
        x_min <= flat_bounds[0]
        and flat_bounds[1] <= x_max
        and y_min <= flat_bounds[2]
        and flat_bounds[3] <= y_max
    )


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
        _set_drapes(viewer, viewer_object, {})
        return
    # Only georeferenced data: the front sends their ids
    data = [
        (database[drape_id], viewer.objects[drape_id])
        for drape_id in basemap.drape_ids
        if drape_id in database
        and drape_id in viewer.objects
        and viewer.objects[drape_id].actor.GetVisibility()
    ]
    surfaces: list[tuple[vtkPolyData, vtkPolyData]] = []
    opacities: dict[tuple[str, int], float] = {}
    for data_pipeline, data_object in data:
        for shown, original in pipeline_surface_pairs(data_pipeline, data_object):
            surfaces.append((shown, original))
            opacities[_version(shown)] = surface_opacity(data_object, shown)
    draped = _search_top_surfaces(viewer_object, surfaces)
    viewer_object.draped_surfaces = {}
    for surface in draped:
        viewer_object.draped_surfaces.setdefault(opacities[_version(surface)], []).append(surface)
    dataset = cast("vtkPolyData", pipeline.reader.GetOutputAsDataSet())
    basemap_top = dataset.GetBounds()[5]
    _set_drapes(
        viewer,
        viewer_object,
        _drapes(viewer_object, dataset, viewer_object.draped_surfaces, DRAPE_POLYGON_OFFSET_UNITS),
    )
    transparent = transparent_surfaces(viewer_object)
    if draped:
        # The flat map goes under the draped relief, and under the data seen through it
        bottoms = [surface.GetBounds()[4] for surface in draped]
        if transparent:
            bottoms += _lowest_data(database, viewer)
        lift = min(bottoms) - basemap_top
    else:
        # Exploded blocks move away from their center, up or down and sideways:
        # the flat map rises above the highest one, never below its place,
        # and keeps its extent, so blocks moved sideways may reach past its edges
        lift = max([0.0, *(top - basemap_top for top in exploded_tops)])
    viewer_object.actor.SetPosition(0.0, 0.0, lift)
    flat_bounds = viewer_object.actor.GetBounds()
    viewer_object.flat_map_covered = any(_covers(surface, flat_bounds) for surface in transparent)
    retexture(pipeline, viewer_object, viewer)


def _update_detail(database: Mapping[str, VtkPipeline], viewer: Viewer, data_id: str) -> None:
    pipeline = database[data_id]
    viewer_object = viewer.objects[data_id]
    detail = cast("BasemapState", pipeline.basemap)
    base = database.get(detail.detail_of or "")
    base_object = viewer.objects.get(detail.detail_of or "")
    if base is None or base.basemap is None or base_object is None or detail.full_texture is None:
        _set_drapes(viewer, viewer_object, {})
        viewer_object.actor.SetVisibility(False)  # noqa: FBT003 VTK API
        return
    dataset = cast("vtkPolyData", pipeline.reader.GetOutputAsDataSet())
    _set_drapes(
        viewer,
        viewer_object,
        _drapes(
            viewer_object,
            dataset,
            base_object.draped_surfaces,
            DETAIL_DRAPE_POLYGON_OFFSET_UNITS,
            dataset.GetBounds(),
        ),
    )
    # Coplanar with its base: the same height, the same crop rule, covered with it
    viewer_object.actor.SetPosition(0.0, 0.0, base_object.actor.GetPosition()[2])
    retexture(pipeline, viewer_object, viewer)


def is_draped(basemap: BasemapState, viewer_object: ViewerObject, viewer: Viewer) -> bool:
    """Whether a basemap, or the base of a detail, drapes a surface in a viewer: its flat map
    then shows only the maps not cropped."""
    return bool(viewer.objects.get(basemap.detail_of or "", viewer_object).draped_surfaces)


def _show_map(actor: vtkActor, texture: vtkTexture) -> None:
    """Texture an actor, unless it already shows this image: it would be sent to the GPU again."""
    shown = cast("vtkTexture | None", actor.GetTexture())
    if shown is None or shown.GetInput() is not texture.GetInput():
        actor.SetTexture(viewer_texture(texture))


def retexture(pipeline: VtkPipeline, viewer_object: ViewerObject, viewer: Viewer) -> None:
    basemap = pipeline.basemap
    if basemap is None or basemap.full_texture is None:
        return
    # Without draped surface, cropping would hide the whole map: the flat map shows every map
    around = basemap.around_texture
    draped = is_draped(basemap, viewer_object, viewer)
    _show_map(
        viewer_object.actor, around if draped and around is not None else basemap.full_texture
    )
    # Hiding the flat map with nothing draped would hide the whole map
    covered = viewer.objects.get(basemap.detail_of or "", viewer_object).flat_map_covered
    flat_visible = (around is not None or not draped) and not covered
    viewer_object.actor.SetVisibility(viewer_object.visibility and flat_visible)
    for drape in viewer_object.drape_actors.values():
        _show_map(drape, basemap.full_texture)
        drape.SetVisibility(viewer_object.visibility)
