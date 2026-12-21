import os

from opengeodeweb_viewer.app import MICROSERVICES_AUTH_ENV


def server_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Environment of a test server: the shell's, without its instance token, in test mode."""
    env = {name: value for name, value in os.environ.items() if name != MICROSERVICES_AUTH_ENV}
    return {**env, "PYTHON_ENV": "test", **(extra or {})}
