# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.polyhedra.attribute.vertex import (
    polyhedra_attribute_vertex_protocols,
)

# Local application imports

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

VtkMeshPolyhedraAttributeVertexView = (
    polyhedra_attribute_vertex_protocols.VtkMeshPolyhedraAttributeVertexView
)

# Local constants
mesh_id = "12345678901234567890123456789012"


def test_register(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    dataset_factory(
        data_id=mesh_id,
        viewable_file="polyhedron_attribute.vtu",
        viewer_elements_type="polyhedra",
    )

    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "polyhedron_attribute.vtu"}],
    )
    server.add_to_viewer(mesh_id)


def test_polyhedra_vertex_color_map(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
                "item": 0,
                "points": [
                    1.0,
                    0,
                    0,
                    1.0,
                    11.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 1.0,
                "maximum": 11.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_color_map.jpeg")


def test_polyhedra_vertex_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
                "item": 0,
                "points": [
                    1.0,
                    0,
                    0,
                    1.0,
                    11.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 1.0,
                "maximum": 11.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
                "item": 0,
                "points": [
                    10.0,
                    0,
                    0,
                    1.0,
                    11.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 10.0,
                "maximum": 11.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_color_map_range_update.jpeg")


def test_polyhedra_vertex_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
                "item": 0,
                "points": [
                    1.0,
                    0,
                    0,
                    1.0,
                    11.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 1.0,
                "maximum": 11.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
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

    assert server.compare_image("mesh/polyhedra/vertex_color_map_red_shift.jpeg")


def test_polyhedra_vertex_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
                "item": 0,
                "points": [
                    1.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    1.0 + 0.143 * 10,
                    0,
                    0,
                    92 / 255,
                    1.0 + 0.285 * 10,
                    0,
                    255 / 255,
                    255 / 255,
                    1.0 + 0.429 * 10,
                    0,
                    128 / 255,
                    0,
                    1.0 + 0.571 * 10,
                    255 / 255,
                    255 / 255,
                    0,
                    1.0 + 0.714 * 10,
                    255 / 255,
                    97 / 255,
                    0,
                    1.0 + 0.857 * 10,
                    107 / 255,
                    0,
                    0,
                    11.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 1.0,
                "maximum": 11.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_color_map_rainbow_initial.jpeg")

    # Update rainbow range via attribute
    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_vertices",
                "item": 0,
                "points": [
                    2.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    2.0 + 0.143 * 6,
                    0,
                    0,
                    92 / 255,
                    2.0 + 0.285 * 6,
                    0,
                    255 / 255,
                    255 / 255,
                    2.0 + 0.429 * 6,
                    0,
                    128 / 255,
                    0,
                    2.0 + 0.571 * 6,
                    255 / 255,
                    255 / 255,
                    0,
                    2.0 + 0.714 * 6,
                    255 / 255,
                    97 / 255,
                    0,
                    2.0 + 0.857 * 6,
                    107 / 255,
                    0,
                    0,
                    8.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 2.0,
                "maximum": 8.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_color_map_rainbow.jpeg")


def test_polyhedra_vertex_attribute_item(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    server.call(
        VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_prefix
        + VtkMeshPolyhedraAttributeVertexView.mesh_polyhedra_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 1,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    10.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 10.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/vertex_attribute_item.jpeg")
