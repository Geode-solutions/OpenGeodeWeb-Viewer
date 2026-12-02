# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.polygons.attribute.vertex import (
    polygons_attribute_vertex_protocols,
)
from opengeodeweb_viewer.rpc.mesh.polygons.polygons_protocols import VtkMeshPolygonsView

# Local application imports

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

VtkMeshPolygonsAttributeVertexView = (
    polygons_attribute_vertex_protocols.VtkMeshPolygonsAttributeVertexView
)

# Local constants
mesh_id = "12345678901234567890123456789012"


def test_register(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    dataset_factory(data_id=mesh_id, viewable_file="hat.vtp", viewer_elements_type="polygons")

    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "hat.vtp"}],
    )
    server.add_to_viewer(mesh_id)


def test_polygons_vertex_color_map(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    1.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map.jpeg")


def test_polygons_vertex_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    1.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.8,
                    0,
                    0,
                    1.0,
                    1.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.8,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map_range_update.jpeg")


def test_polygons_vertex_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    1.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    0.1,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 0.1,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map_red_shift.jpeg")


def test_polygons_vertex_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Rainbow Desaturated Map
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    0.143,
                    0,
                    0,
                    92 / 255,
                    0.285,
                    0,
                    255 / 255,
                    255 / 255,
                    0.429,
                    0,
                    128 / 255,
                    0,
                    0.571,
                    255 / 255,
                    255 / 255,
                    0,
                    0.714,
                    255 / 255,
                    97 / 255,
                    0,
                    0.857,
                    107 / 255,
                    0,
                    0,
                    1.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map_rainbow_initial.jpeg")

    # Update rainbow range via attribute
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [
                    0.1,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    0.1 + 0.143 * 0.3,
                    0,
                    0,
                    92 / 255,
                    0.1 + 0.285 * 0.3,
                    0,
                    255 / 255,
                    255 / 255,
                    0.1 + 0.429 * 0.3,
                    0,
                    128 / 255,
                    0,
                    0.1 + 0.571 * 0.3,
                    255 / 255,
                    255 / 255,
                    0,
                    0.1 + 0.714 * 0.3,
                    255 / 255,
                    97 / 255,
                    0,
                    0.1 + 0.857 * 0.3,
                    107 / 255,
                    0,
                    0,
                    0.4,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 0.1,
                "maximum": 0.4,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_color_map_rainbow.jpeg")


def test_polygons_vertex_attribute_item(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_register(server, dataset_factory)

    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 1,
                "points": [
                    2.0,
                    0,
                    0,
                    1.0,
                    498.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 2.0,
                "maximum": 498.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_attribute_item.jpeg")


def test_polygons_vertex_no_data(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    dataset_factory(
        data_id=mesh_id,
        viewable_file="polygon_attribute.vtp",
        viewer_elements_type="polygons",
    )

    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "polygon_attribute.vtp"}],
    )
    server.add_to_viewer(mesh_id)

    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "gradient_3d_attribute",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    1.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polygons/vertex_no_data.jpeg")


def test_polygons_vertex_color_map_opacity(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_polygons_vertex_color_map(server, dataset_factory)

    # Opacity must not replace the attribute coloring by the constant color
    server.call(
        VtkMeshPolygonsView.mesh_polygons_prefix
        + VtkMeshPolygonsView.mesh_polygons_schemas_dict["opacity"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "opacity": 0.5}],
    )
    assert server.compare_image("mesh/polygons/vertex_color_map_opacity.jpeg")
