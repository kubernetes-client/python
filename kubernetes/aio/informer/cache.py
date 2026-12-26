# Copyright 2026 The Kubernetes Authors.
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

"""In-memory store for the asynchronous Kubernetes informer.

This mirrors :mod:`kubernetes.informer.cache` without the thread lock: the
async informer runs on a single event loop, so the cache is only touched
from one task at a time. It is a separate module rather than an import of
the sync one so that using the async client does not import the sync
client package.
"""

import builtins
from collections.abc import Callable, Iterable
from typing import Any


def _meta_namespace_key(obj: Any) -> str:
    """Build a lookup key from object metadata.

    Supports both dict-based objects and generated model objects.
    Returns namespace/name for namespaced objects, just name otherwise.
    """
    if isinstance(obj, dict):
        meta = obj.get("metadata") or {}
        ns = meta.get("namespace") or ""
        name = meta.get("name") or ""
    else:
        meta = getattr(obj, "metadata", None)
        if meta is None:
            return ""
        if hasattr(meta, "namespace"):
            ns = getattr(meta, "namespace", None) or ""
            name = getattr(meta, "name", None) or ""
        else:
            ns = meta.get("namespace") or ""
            name = meta.get("name") or ""
    if ns:
        return "{}/{}".format(ns, name)
    return name


class ObjectCache:
    """In-memory mapping of Kubernetes objects kept by the informer.

    The :class:`SharedInformer` keeps this store synchronised with the API
    server. Consumers read it with :meth:`list`, :meth:`list_keys`,
    :meth:`get` and :meth:`get_by_key` from the event loop, including from
    event handlers.
    """

    def __init__(self, key_func: Callable[[Any], str] | None = None) -> None:
        self._key_func: Callable[[Any], str] = (
            key_func if key_func is not None else _meta_namespace_key
        )
        self._objects: dict[str, Any] = {}

    # --- mutation helpers (called by SharedInformer) ---

    def _put(self, obj: Any) -> None:
        key = self._key_func(obj)
        self._objects[key] = obj

    def _remove(self, obj: Any) -> None:
        key = self._key_func(obj)
        self._objects.pop(key, None)

    def _replace_all(self, objects: Iterable[Any]) -> None:
        self._objects = {self._key_func(o): o for o in objects}

    # --- public read API ---

    def list(self) -> builtins.list[Any]:
        """Return a snapshot list of all cached objects."""
        return list(self._objects.values())

    def list_keys(self) -> builtins.list[str]:
        """Return a snapshot list of all cache keys."""
        return list(self._objects.keys())

    def get(self, obj: Any) -> Any | None:
        """Look up the cached copy of obj. Returns None when absent."""
        key = self._key_func(obj)
        return self.get_by_key(key)

    def get_by_key(self, key: str) -> Any | None:
        """Look up an object by key. Returns None when absent."""
        return self._objects.get(key)
