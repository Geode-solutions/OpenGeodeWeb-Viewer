from typing import TYPE_CHECKING

import pytest
from vtkmodules.vtkCommonCore import reference
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader, vtkXMLPolyDataWriter
from vtkmodules.vtkRenderingCore import vtkDataSetMapper, vtkTexture

from opengeodeweb_viewer.basemap_drape import (
    DRAPE_POLYGON_OFFSET_UNITS,
    clipped_to_bounds,
    drape_actor,
    drape_polydata,
    shown_top_surfaces,
    top_surfaces,
    upward_ratio,
)
from opengeodeweb_viewer.basemap_pipeline import pipeline_surfaces
from opengeodeweb_viewer.viewer import ViewerObject
from opengeodeweb_viewer.vtk_pipeline import VtkPipeline
from tests.basemap_drape_helpers import basemap_plane, horizontal_plane, plane_polydata, wall_plane

if TYPE_CHECKING:
    from pathlib import Path


def test_upward_ratio() -> None:
    assert upward_ratio(horizontal_plane(0)) == pytest.approx(1)
    assert upward_ratio(wall_plane(0)) == pytest.approx(0, abs=1e-9)
    # Normals pointing down: still a horizontal surface
    flipped = plane_polydata((0, 0, 0), (0, 10, 0), (10, 0, 0))
    assert upward_ratio(flipped) == pytest.approx(1)


def test_top_surfaces_keeps_the_topography_only() -> None:
    topography = horizontal_plane(0)
    horizon = horizontal_plane(-500)
    wall = wall_plane(0)
    # Only 5 m under the topography: still hidden by it, seen from above
    shallow_horizon = horizontal_plane(-5)
    kept = top_surfaces([topography, horizon, wall, shallow_horizon])
    assert kept == [topography]


def test_top_surfaces_keeps_every_topography_patch() -> None:
    # A topography split in patches at very different heights, like the Pukekohe model:
    # each one is seen from above, whatever its height
    high = plane_polydata((0, 0, 300), (10, 0, 300), (0, 10, 300), resolution=4)
    low = plane_polydata((10, 0, 20), (20, 0, 20), (10, 10, 20), resolution=4)
    horizon = plane_polydata((0, 0, -200), (20, 0, -200), (0, 10, -200), resolution=4)
    assert top_surfaces([high, low, horizon]) == [high, low]


def test_drape_polydata_reads_the_basemap_uv_above_each_point() -> None:
    surface = horizontal_plane(-50)
    drape = drape_polydata([surface, horizontal_plane(-60)], basemap_plane(z=0))
    assert drape.GetNumberOfCells() == 2 * surface.GetNumberOfCells()
    tcoords = drape.GetPointData().GetTCoords()
    assert tcoords is not None
    # Each point gets the basemap uv right above it, whatever its height
    for index in range(drape.GetNumberOfPoints()):
        x, y, _ = drape.GetPoint(index)
        assert tcoords.GetTuple2(index) == pytest.approx(((x + 10) / 40, (y + 10) / 40))


def test_drape_actor_shows_the_full_texture() -> None:
    texture = vtkTexture()
    actor = drape_actor(horizontal_plane(0), texture)
    assert actor.GetTexture() is texture
    assert not actor.GetPickable()
    assert not actor.GetProperty().GetLighting()
    factor, units = reference(0.0), reference(0.0)
    actor.GetMapper().GetRelativeCoincidentTopologyPolygonOffsetParameters(factor, units)
    assert (factor.get(), units.get()) == (0.0, DRAPE_POLYGON_OFFSET_UNITS)


def test_pipeline_surfaces_of_a_surface_mesh(tmp_path: Path) -> None:
    path = tmp_path / "surface.vtp"
    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(horizontal_plane(0))
    writer.Write()
    reader = vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    pipeline = VtkPipeline(reader)
    viewer_object = ViewerObject(vtkDataSetMapper())
    viewer_object.filters.filter.SetInputConnection(reader.GetOutputPort())
    viewer_object.filters.filter.Update()
    [surface] = pipeline_surfaces(pipeline, viewer_object)
    assert surface.GetNumberOfPolys() == 1
    # Hidden data is never draped
    viewer_object.actor.VisibilityOff()
    assert pipeline_surfaces(pipeline, viewer_object) == []


def test_surfaces_clipped_to_the_detail_bounds() -> None:
    # A 10 x 10 surface; the detail covers its left half only
    surface = horizontal_plane(0)
    [clipped] = clipped_to_bounds([surface], (0.0, 5.0, 0.0, 10.0, -1.0, 1.0))
    x_min, x_max, _, _, _, _ = clipped.GetBounds()
    assert x_min >= 0.0
    assert x_max <= 5.0 + 1e-9
    assert clipped_to_bounds([surface], (100.0, 110.0, 0.0, 10.0, -1.0, 1.0)) == []


def test_shown_top_surfaces_are_chosen_before_explosion() -> None:
    topography = horizontal_plane(0)
    horizon = horizontal_plane(-500)
    # Exploded: the horizon follows another block, lifted above the topography
    exploded_topography = horizontal_plane(100)
    exploded_horizon = horizontal_plane(200)
    kept = shown_top_surfaces([(exploded_topography, topography), (exploded_horizon, horizon)])
    # The exploded topography is draped where it is shown, the uncovered horizon is not
    assert kept == [exploded_topography]
