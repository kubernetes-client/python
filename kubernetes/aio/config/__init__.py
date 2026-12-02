# Copyright 2016 The Kubernetes Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
from __future__ import annotations

import os
import warnings
from os.path import exists, expanduser
from typing import TYPE_CHECKING, Any, cast

from .config_exception import ConfigException
from .incluster_config import load_incluster_config
from .kube_config import (
    KUBE_CONFIG_DEFAULT_LOCATION, list_kube_config_contexts, load_kube_config,
    load_kube_config_from_dict, new_client_from_config,
    new_client_from_config_dict, refresh_token,
)

if TYPE_CHECKING:
    from typing_extensions import TypedDict, Unpack

    from kubernetes.aio.client import Configuration

    class _LoadConfigKwargs(TypedDict, total=False):
        config_file: str | None
        kube_config_path: str | None
        context: str | None
        client_configuration: Configuration | None
        persist_config: bool
        temp_file_path: str | os.PathLike[str] | None
        try_refresh_token: bool

__all__ = [
    "ConfigException",
    "load_incluster_config",
    "KUBE_CONFIG_DEFAULT_LOCATION",
    "list_kube_config_contexts",
    "load_kube_config",
    "load_kube_config_from_dict",
    "new_client_from_config",
    "new_client_from_config_dict",
    "refresh_token",
    "load_config",
]


async def load_config(**kwargs: Unpack[_LoadConfigKwargs]) -> None:
    """
    Wrapper function to load the kube_config.
    It will initially try to load_kube_config from provided path,
    then check if the KUBE_CONFIG_DEFAULT_LOCATION exists
    If neither exists, it will fall back to load_incluster_config
    and inform the user accordingly.

    :param kwargs: A combination of all possible kwargs that
    can be passed to either load_kube_config or
    load_incluster_config functions.
    """
    # Each key is forwarded to whichever loader is picked below, which a
    # type checker cannot follow through the branches.
    loader_kwargs = cast("dict[str, Any]", kwargs)
    if "config_file" in loader_kwargs.keys():
        await load_kube_config(**loader_kwargs)
    elif "kube_config_path" in loader_kwargs.keys():
        loader_kwargs["config_file"] = loader_kwargs.pop(
            "kube_config_path", None)
        await load_kube_config(**loader_kwargs)
    elif exists(expanduser(KUBE_CONFIG_DEFAULT_LOCATION)):
        await load_kube_config(**loader_kwargs)
    else:
        warnings.warn(
            "kube_config_path not provided and "
            "default location ({0}) does not exist. "
            "Using inCluster Config. "
            "This might not work.".format(KUBE_CONFIG_DEFAULT_LOCATION)
        )
        load_incluster_config(**loader_kwargs)
