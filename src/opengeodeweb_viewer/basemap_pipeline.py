from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING, cast

# Third party imports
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
    covering_drape,
    cut_window,
    detail_window,
    drape_actor,
    drape_polydata,
    shown_top_surfaces,
    style_basemap,
)
from opengeodeweb_viewer.viewer.viewer_object import SharedDrape

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from vtkmodules.vtkRenderingCore import vtkActor, vtkProp

    from opengeodeweb_viewer.basemap_drape import Window
    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
    from opengeodeweb_viewer.viewer import Viewer, ViewerObject
    from opengeodeweb_viewer.viewer.viewer_object import DrapeKey
    from opengeodeweb_viewer.vtk_pipeline import BasemapState, VtkPipeline

OPAQUE = 255


def compose(basemap: BasemapState, shape: tuple[int, ...]) -> None:
    full, around = textures(basemap.maps, basemap.images, basemap.layers, shape)
    basemap.has_pixels = bool(full[..., 3].any())
    basemap.is_full = bool(full[..., 3].all())
    basemap.is_opaque = bool(full[..., 3].min() == OPAQUE)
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
    for viewer_object in viewer.objects.values():
        viewer_object.show_surfaces()
    covered: list[tuple[ViewerObject, vtkPolyData]] = []
    # A detail reads what its base just drew
    for data_id, basemap in sorted(
        viewer_basemaps(database, viewer), key=lambda item: item[1].detail_of is not None
    ):
        if basemap.detail_of is None:
            covered += _update_base(database, viewer, data_id, exploded_tops)
        else:
            _update_detail(database, viewer, data_id)
    # Once every basemap has read their opacity
    for viewer_object, surface in covered:
        _hide_covered(viewer, viewer_object, surface)


def _hide_covered(viewer: Viewer, viewer_object: ViewerObject, surface: vtkPolyData) -> None:
    """Leave the color of a transparent surface to the opaque map covering it. Transparent
    actors are mixed whatever their order: it would count as much as the map lying on it."""
    viewer_object.hide_surface(surface)
    vertices_actor = viewer_object.vertices_actor
    if vertices_actor is not None and not viewer.renderer.HasViewProp(vertices_actor):
        viewer.renderer.AddActor(vertices_actor)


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


def _opaque_drapes(
    viewer_object: ViewerObject,
    dataset: vtkPolyData,
    draped_surfaces: dict[float, list[vtkPolyData]],
    offset_units: float,
    bounds: tuple[float, ...] | None = None,
) -> dict[DrapeKey, vtkActor]:
    """A basemap draped on opaque surfaces, or on their parts in bounds: retexture gives the
    actor its texture. The one already there is kept for the same surfaces."""
    surfaces = draped_surfaces.get(1.0)
    if not surfaces:
        return {}
    key = (_version(dataset), *(_version(surface) for surface in surfaces))
    if key == viewer_object.empty_drape:
        return {}
    actor = viewer_object.drape_actors.get(key)
    if actor is None:
        parts = surfaces if bounds is None else clipped_to_bounds(surfaces, bounds)
        if not parts:
            viewer_object.empty_drape = key
            return {}
        actor = drape_actor(drape_polydata(parts, dataset), vtkTexture(), offset_units)
    return {key: actor}


def _set_drapes(
    viewer: Viewer, viewer_object: ViewerObject, drapes: dict[DrapeKey, vtkActor]
) -> None:
    previous = viewer_object.drape_actors
    viewer_object.drape_actors = drapes
    for key, actor in previous.items():
        if drapes.get(key) is not actor:
            viewer.renderer.RemoveActor(actor)
    for key, actor in drapes.items():
        if previous.get(key) is not actor:
            viewer.renderer.AddActor(actor)


def _detail_windows(
    database: Mapping[str, VtkPipeline], viewer: Viewer, base_id: str
) -> list[tuple[str, Window]]:
    """The details of a basemap that can replace it on a transparent surface, and their places,
    the last one first. One with empty pixels cannot, nothing would be drawn there: the smallest
    alpha of the others is above 0, whether or not it varies."""
    dataset = cast("vtkPolyData", database[base_id].reader.GetOutputAsDataSet())
    windows = []
    for data_id, basemap in reversed(viewer_basemaps(database, viewer)):
        if (
            basemap.detail_of != base_id
            or not basemap.is_full
            or not viewer.objects[data_id].visibility
        ):
            continue
        detail = cast("vtkPolyData", database[data_id].reader.GetOutputAsDataSet())
        window = detail_window(detail, dataset)
        if window is not None:
            windows.append((data_id, window))
    return windows


def _shared_drape(
    dataset: vtkPolyData, surfaces: list[vtkPolyData], windows: list[tuple[str, Window]]
) -> SharedDrape:
    """Surfaces cut between the details of a basemap and the basemap around them."""
    rest, covered = covering_drape(surfaces, dataset)
    details: dict[str, vtkActor] = {}
    for data_id, window in windows:
        inside, rest = cut_window(rest, window)
        if inside.GetNumberOfCells() > 0:
            # Its edges are those of its texture, which must not repeat there
            texture = vtkTexture()
            texture.SetWrap(vtkTexture.ClampToEdge)
            details[data_id] = drape_actor(inside, texture, DETAIL_DRAPE_POLYGON_OFFSET_UNITS)
    base = drape_actor(rest, vtkTexture()) if rest.GetNumberOfCells() > 0 else None
    return SharedDrape(base, details, covered)


def _share_drapes(database: Mapping[str, VtkPipeline], viewer: Viewer, base_id: str) -> None:
    """Drape a basemap and its details on the transparent surfaces, which keep their actors while
    only their opacity changes."""
    viewer_object = viewer.objects[base_id]
    previous = viewer_object.shared_drapes
    viewer_object.shared_drapes = {}
    transparent = {
        opacity: surfaces
        for opacity, surfaces in viewer_object.draped_surfaces.items()
        if opacity < 1
    }
    if not transparent:
        return
    dataset = cast("vtkPolyData", database[base_id].reader.GetOutputAsDataSet())
    windows = _detail_windows(database, viewer, base_id)
    for opacity, surfaces in transparent.items():
        # Never the key of an opaque drape of the same surfaces
        key = ("shared", _version(dataset), *(_version(surface) for surface in surfaces), *windows)
        shared = previous.get(key) or _shared_drape(dataset, surfaces, windows)
        for actor in (shared.base, *shared.details.values()):
            if actor is not None:
                actor.GetProperty().SetOpacity(opacity)
        viewer_object.shared_drapes[key] = shared


def _update_base(
    database: Mapping[str, VtkPipeline],
    viewer: Viewer,
    data_id: str,
    exploded_tops: list[float],
) -> list[tuple[ViewerObject, vtkPolyData]]:
    """Drape a basemap. Returns the transparent surfaces, each with its data, that an opaque map
    hides everywhere."""
    pipeline = database[data_id]
    viewer_object = viewer.objects[data_id]
    basemap = cast("BasemapState", pipeline.basemap)
    if basemap.full_texture is None:
        viewer_object.draped_surfaces = {}
        viewer_object.shared_drapes = {}
        viewer_object.searched_surfaces = []
        viewer_object.top_surfaces = []
        _set_drapes(viewer, viewer_object, {})
        return []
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
    owners: dict[tuple[str, int], ViewerObject] = {}
    for data_pipeline, data_object in data:
        for shown, original in pipeline_surface_pairs(data_pipeline, data_object):
            surfaces.append((shown, original))
            opacities[_version(shown)] = min(data_object.surface_opacity(shown), 1.0)
            owners[_version(shown)] = data_object
    draped = _search_top_surfaces(viewer_object, surfaces)
    viewer_object.draped_surfaces = {}
    for surface in draped:
        viewer_object.draped_surfaces.setdefault(opacities[_version(surface)], []).append(surface)
    dataset = cast("vtkPolyData", pipeline.reader.GetOutputAsDataSet())
    basemap_top = dataset.GetBounds()[5]
    _share_drapes(database, viewer, data_id)
    drapes = _opaque_drapes(
        viewer_object, dataset, viewer_object.draped_surfaces, DRAPE_POLYGON_OFFSET_UNITS
    )
    for key, shared in viewer_object.shared_drapes.items():
        if shared.base is not None:
            drapes[key] = shared.base
    _set_drapes(viewer, viewer_object, drapes)
    if draped:
        # The flat map goes under the draped relief
        lift = min(surface.GetBounds()[4] for surface in draped) - basemap_top
    else:
        # Exploded blocks move away from their center, up or down and sideways:
        # the flat map rises above the highest one, never below its place,
        # and keeps its extent, so blocks moved sideways may reach past its edges
        lift = max([0.0, *(top - basemap_top for top in exploded_tops)])
    viewer_object.actor.SetPosition(0.0, 0.0, lift)
    retexture(pipeline, viewer_object, viewer)
    if not viewer_object.visibility or not basemap.is_opaque:
        return []
    return [
        (owners[_version(surface)], surface)
        for shared in viewer_object.shared_drapes.values()
        if all(_is_opaque(database, detail_id) for detail_id in shared.details)
        for surface in shared.covered
    ]


def _is_opaque(database: Mapping[str, VtkPipeline], data_id: str) -> bool:
    basemap = database[data_id].basemap
    return basemap is not None and basemap.is_opaque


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
    drapes = _opaque_drapes(
        viewer_object,
        dataset,
        base_object.draped_surfaces,
        DETAIL_DRAPE_POLYGON_OFFSET_UNITS,
        dataset.GetBounds(),
    )
    for key, shared in base_object.shared_drapes.items():
        if data_id in shared.details:
            drapes[key] = shared.details[data_id]
    _set_drapes(viewer, viewer_object, drapes)
    # Coplanar with its base: the same height, the same crop rule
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
        own = viewer_texture(texture)
        if shown is not None:
            own.SetWrap(shown.GetWrap())
        actor.SetTexture(own)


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
    flat_visible = around is not None or not draped
    # Seen through a transparent surface, it would hide the data below and show the map twice
    base_object = viewer.objects.get(basemap.detail_of or "", viewer_object)
    if any(opacity < 1 for opacity in base_object.draped_surfaces):
        flat_visible = False
    viewer_object.actor.SetVisibility(viewer_object.visibility and flat_visible)
    for drape in viewer_object.drape_actors.values():
        _show_map(drape, basemap.full_texture)
        # At opacity 0 nothing is drawn, so nothing is credited
        drape.SetVisibility(viewer_object.visibility and drape.GetProperty().GetOpacity() > 0)
