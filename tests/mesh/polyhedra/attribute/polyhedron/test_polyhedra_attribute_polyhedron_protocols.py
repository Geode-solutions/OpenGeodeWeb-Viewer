# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.polyhedra.attribute.polyhedron import (
    polyhedra_attribute_polyhedron_protocols,
)

# Local application imports

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

VtkMeshPolyhedraAttributePolyhedronView = (
    polyhedra_attribute_polyhedron_protocols.VtkMeshPolyhedraAttributePolyhedronView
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


def test_polyhedra_polyhedron_color_map(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 0,
                "points": [
                    3.0,
                    0,
                    0,
                    1.0,
                    6.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 3.0,
                "maximum": 6.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map.jpeg")


def test_polyhedra_polyhedron_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 0,
                "points": [
                    3.0,
                    0,
                    0,
                    1.0,
                    6.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 3.0,
                "maximum": 6.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 0,
                "points": [
                    5.0,
                    0,
                    0,
                    1.0,
                    6.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 5.0,
                "maximum": 6.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map_range_update.jpeg")


def test_polyhedra_polyhedron_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 0,
                "points": [
                    3.0,
                    0,
                    0,
                    1.0,
                    6.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 3.0,
                "maximum": 6.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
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

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map_red_shift.jpeg")


def test_polyhedra_polyhedron_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Rainbow Desaturated Map
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 0,
                "points": [
                    3.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    3.0 + 0.143 * 3,
                    0,
                    0,
                    92 / 255,
                    3.0 + 0.285 * 3,
                    0,
                    255 / 255,
                    255 / 255,
                    3.0 + 0.429 * 3,
                    0,
                    128 / 255,
                    0,
                    3.0 + 0.571 * 3,
                    255 / 255,
                    255 / 255,
                    0,
                    3.0 + 0.714 * 3,
                    255 / 255,
                    97 / 255,
                    0,
                    3.0 + 0.857 * 3,
                    107 / 255,
                    0,
                    0,
                    6.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 3.0,
                "maximum": 6.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map_rainbow_initial.jpeg")

    # Update rainbow range via attribute
    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 0,
                "points": [
                    3.5,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    3.5 + 0.143 * 2,
                    0,
                    0,
                    92 / 255,
                    3.5 + 0.285 * 2,
                    0,
                    255 / 255,
                    255 / 255,
                    3.5 + 0.429 * 2,
                    0,
                    128 / 255,
                    0,
                    3.5 + 0.571 * 2,
                    255 / 255,
                    255 / 255,
                    0,
                    3.5 + 0.714 * 2,
                    255 / 255,
                    97 / 255,
                    0,
                    3.5 + 0.857 * 2,
                    107 / 255,
                    0,
                    0,
                    5.5,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 3.5,
                "maximum": 5.5,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_color_map_rainbow.jpeg")


def test_polyhedra_polyhedron_attribute_item(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    server.call(
        VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_prefix
        + VtkMeshPolyhedraAttributePolyhedronView.mesh_polyhedra_attribute_polyhedron_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "toto_on_polyhedra",
                "item": 1,
                "points": [
                    3.0,
                    0,
                    0,
                    1.0,
                    6.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 3.0,
                "maximum": 6.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/polyhedra/polyhedron_attribute_item.jpeg")
