# Standard library imports
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

# Third party imports
from vtkmodules.vtkFiltersGeometry import vtkGeometryFilter

if TYPE_CHECKING:
    from vtkmodules.vtkCommonDataModel import vtkDataObject
    from vtkmodules.vtkFiltersCore import vtkAppendFilter, vtkThreshold
    from vtkmodules.vtkFiltersExtraction import vtkExtractGeometry
    from vtkmodules.vtkFiltersGeneral import vtkShrinkFilter, vtkTableBasedClipDataSet

    from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane


@dataclass
class SceneFilters:
    """The filter chain of a data in one scene: a filter acts on its scene only."""

    # The filtered output of the scene, the input of its mappers
    filter: vtkGeometryFilter = field(default_factory=vtkGeometryFilter)
    slice_filter: vtkAppendFilter | None = None
    clipping_filter: vtkExtractGeometry | vtkTableBasedClipDataSet | None = None
    # The planes of clipping_filter
    clipping_planes: list[Plane] = field(default_factory=list)
    threshold_filters: list[vtkThreshold] = field(default_factory=list)
    shrink_filter: vtkShrinkFilter | None = None
    explode_factor: float = 0.0
    # The blocks of the filtered output, which the display attributes of the scene key on
    block_data_sets: list[vtkDataObject | None] = field(default_factory=list)
