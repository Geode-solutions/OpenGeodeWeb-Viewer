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
class ViewerFilters:
    """The filter chain of a data in one viewer: a filter acts on its viewer only."""

    # The output shown by the viewer, the input of its mappers: the filter of the data pipeline,
    # shared by the viewers, until a filter is active in this one
    filter: vtkGeometryFilter = field(default_factory=vtkGeometryFilter)
    slice_filter: vtkAppendFilter | None = None
    clipping_filter: vtkExtractGeometry | vtkTableBasedClipDataSet | None = None
    # The planes of clipping_filter
    clipping_planes: list[Plane] = field(default_factory=list)
    threshold_filters: list[vtkThreshold] = field(default_factory=list)
    shrink_filter: vtkShrinkFilter | None = None
    explode_factor: float = 0.0
    # The blocks of the filtered output, which the display attributes of the viewer key on
    block_data_sets: list[vtkDataObject | None] = field(default_factory=list)
