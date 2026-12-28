# Copyright 2019 The Kubernetes Authors.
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

import hashlib
import json
import logging
import os
import tempfile
from abc import abstractmethod
from collections import defaultdict
from collections.abc import AsyncIterator, Generator, Iterator, KeysView
from functools import partial
from typing import TYPE_CHECKING, Any, cast, overload

from aiohttp.client_exceptions import ContentTypeError
from typing_extensions import Self
from urllib3.exceptions import MaxRetryError, ProtocolError

from kubernetes.aio import __version__

from .exceptions import (
    NotFoundError, ResourceNotFoundError, ResourceNotUniqueError,
    ServiceUnavailableError,
)
from .resource import Resource, ResourceList

if TYPE_CHECKING:
    from .client import DynamicClient

DISCOVERY_PREFIX = 'apis'
logger = logging.getLogger(__name__)


class Discoverer:
    """
        A convenient container for storing discovered API resources. Allows
        easy searching and retrieval of specific resources.

        Subclasses implement the abstract methods with different loading strategies.
    """

    def __init__(self, client: "DynamicClient", cache_file: str | None = None):
        self.client = client
        self._cache: dict[str, Any]
        self.__version: dict[str, Any]
        default_cache_id = self.client.configuration.host
        default_cache_id = default_cache_id.encode('utf-8')
        try:
            default_cachefile_name = 'osrcp-{0}.json'.format(
                hashlib.md5(default_cache_id, usedforsecurity=False).hexdigest())
        except TypeError:
            # usedforsecurity is only supported in 3.9+
            default_cachefile_name = 'osrcp-{0}.json'.format(hashlib.md5(default_cache_id).hexdigest())
        self.__cache_file = cache_file or os.path.join(tempfile.gettempdir(), default_cachefile_name)

    def __await__(self) -> Generator[Any, None, Self]:
        async def closure() -> Self:
            await self.__init_cache()
            return self

        return closure().__await__()

    async def __aenter__(self) -> Self:
        await self.__init_cache()
        return self

    async def __init_cache(self, refresh: bool = False) -> None:
        if refresh or not os.path.exists(self.__cache_file):
            self._cache = {'library_version': __version__}
            refresh = True
        else:
            try:
                with open(self.__cache_file, 'r') as f:
                    decoder = cast(type[json.JSONDecoder], partial(CacheDecoder, self.client))
                    self._cache = json.load(f, cls=decoder)
                if self._cache.get('library_version') != __version__:
                    # Version mismatch, need to refresh cache
                    await self.invalidate_cache()
            except Exception as e:
                logger.error("load cache error: %s", e)
                await self.invalidate_cache()
        await self._load_server_info()
        await self.discover()
        if refresh:
            self._write_cache()

    def _write_cache(self) -> None:
        try:
            with open(self.__cache_file, 'w') as f:
                json.dump(self._cache, f, cls=CacheEncoder)
        except Exception:
            # Failing to write the cache isn't a big enough error to crash on
            pass

    async def invalidate_cache(self) -> None:
        await self.__init_cache(refresh=True)

    @property
    @abstractmethod
    async def api_groups(self) -> KeysView[str]:
        pass

    @abstractmethod
    async def search(self, *, prefix: str | None = None, group: str | None = None,
                     api_version: str | None = None, kind: str | None = None,
                     **kwargs: Any) -> list[Resource | ResourceList]:
        pass

    @abstractmethod
    async def discover(self) -> None:
        pass

    @property
    def version(self) -> dict[str, Any]:
        return self.__version

    async def default_groups(self, request_resources: bool = False) -> dict[str, Any]:
        groups: dict[str, Any] = {
            'api': {'': {
                'v1': (ResourceGroup(True, resources=await self.get_resources_for_api_version('api', '', 'v1', True))
                       if request_resources else ResourceGroup(True))
            }},

            DISCOVERY_PREFIX: {'': {
                'v1': ResourceGroup(True, resources={"List": [ResourceList(self.client)]})
            }}}
        return groups

    async def parse_api_groups(self, request_resources: bool = False,
                               update: bool = False) -> dict[str, Any]:
        """ Discovers all API groups present in the cluster """
        if not self._cache.get('resources') or update:
            self._cache['resources'] = self._cache.get('resources', {})
            response = await self.client.request('GET', '/{}'.format(DISCOVERY_PREFIX))
            groups_response = response.groups

            groups = await self.default_groups(request_resources=request_resources)

            for group in groups_response:
                new_group: dict[str, ResourceGroup] = {}
                for version_raw in group['versions']:
                    version = version_raw['version']
                    resource_group = self._cache.get('resources', {}).get(DISCOVERY_PREFIX,
                                                                          {}).get(group['name'], {}).get(version)
                    preferred = version_raw == group['preferredVersion']
                    resources = resource_group.resources if resource_group else {}
                    if request_resources:
                        resources = await self.get_resources_for_api_version(DISCOVERY_PREFIX, group['name'], version,
                                                                             preferred)
                    new_group[version] = ResourceGroup(preferred, resources=resources)
                groups[DISCOVERY_PREFIX][group['name']] = new_group
            self._cache['resources'].update(groups)
            self._write_cache()

        return cast(dict[str, Any], self._cache['resources'])

    async def _load_server_info(self) -> None:
        def just_json(_: Any, serialized: dict[str, Any]) -> dict[str, Any]:
            return serialized

        if not self._cache.get('version'):
            try:
                self._cache['version'] = {
                    'kubernetes': await self.client.request('get', '/version', serializer=just_json)
                }
            except (ValueError, MaxRetryError) as e:
                if isinstance(e, MaxRetryError) and not isinstance(e.reason, ProtocolError):
                    raise
                if not self.client.configuration.host.startswith("https://"):
                    raise ValueError("Host value %s should start with https:// when talking to HTTPS endpoint" %
                                     self.client.configuration.host)
                else:
                    raise

        self.__version = self._cache['version']

    async def get_resources_for_api_version(
        self, prefix: str, group: str, version: str, preferred: bool,
    ) -> dict[str, list[Resource | ResourceList]]:
        """ returns a dictionary of resources associated with provided (prefix, group, version)"""

        resources: defaultdict[str, list[Resource | ResourceList]] = defaultdict(list)
        subresources: dict[str, dict[str, dict[str, Any]]] = {}

        path = '/'.join(filter(None, [prefix, group, version]))
        try:
            response = await self.client.request('GET', path)
            resources_response = response.resources or []
        except (ServiceUnavailableError, ContentTypeError):
            # Handle both service unavailable errors and content type errors
            # (e.g., when server returns 503 with text/plain)
            resources_response = []

        resources_raw = list(filter(lambda resource: '/' not in resource['name'], resources_response))
        subresources_raw = list(filter(lambda resource: '/' in resource['name'], resources_response))
        for subresource in subresources_raw:
            # Handle resources with >2 parts in their name
            resource, name = subresource['name'].split('/', 1)
            if not subresources.get(resource):
                subresources[resource] = {}
            subresources[resource][name] = subresource

        for resource in resources_raw:
            # Prevent duplicate keys
            for key in ('prefix', 'group', 'api_version', 'client', 'preferred'):
                resource.pop(key, None)

            resourceobj = Resource(
                prefix=prefix,
                group=group,
                api_version=version,
                client=self.client,
                preferred=preferred,
                subresources=subresources.get(resource['name']),
                **resource
            )
            resources[resource['kind']].append(resourceobj)

            resource_list = ResourceList(self.client, group=group, api_version=version, base_kind=resource['kind'])
            resource_list.set_base_resource(resourceobj)
            resources[resource_list.kind].append(resource_list)
        return resources

    @overload
    async def get(self, *, prefix: str | None = None, group: str | None = None,
                  api_version: str | None = None,
                  kind: str | None = None) -> Resource | ResourceList:
        ...

    @overload
    async def get(self, **kwargs: Any) -> Resource | ResourceList:
        ...

    async def get(self, **kwargs: Any) -> Resource | ResourceList:
        """ Same as search, but will throw an error if there are multiple or no
            results. If there are multiple results and only one is an exact match
            on api_version, that resource will be returned.
        """
        results = await self.search(**kwargs)
        # If there are multiple matches, prefer exact matches on api_version
        if len(results) > 1 and kwargs.get('api_version'):
            results = [
                result for result in results if result.group_version == kwargs['api_version']
            ]
        # If there are multiple matches, prefer non-List kinds
        if len(results) > 1 and not all([isinstance(x, ResourceList) for x in results]):
            results = [result for result in results if not isinstance(result, ResourceList)]
        if len(results) == 1:
            return results[0]
        elif not results:
            raise ResourceNotFoundError('No matches found for {}'.format(kwargs))
        else:
            raise ResourceNotUniqueError('Multiple matches found for {}: {}'.format(kwargs, results))


class LazyDiscoverer(Discoverer):
    """ A convenient container for storing discovered API resources. Allows
        easy searching and retrieval of specific resources.

        Resources for the cluster are loaded lazily.
    """

    def __init__(self, client: "DynamicClient", cache_file: str | None):
        self.__resources: dict[str, Any] | None = None
        Discoverer.__init__(self, client, cache_file)
        self.__update_cache = False

    async def discover(self) -> None:
        self.__resources = await self.parse_api_groups(request_resources=False)

    def __maybe_write_cache(self) -> None:
        if self.__update_cache:
            self._write_cache()
            self.__update_cache = False

    @property
    async def api_groups(self) -> KeysView[str]:
        groups = await self.parse_api_groups(request_resources=False, update=True)
        return cast(KeysView[str], groups['apis'].keys())

    async def search(self, *, prefix: str | None = None, group: str | None = None,
                     api_version: str | None = None, kind: str | None = None,
                     **kwargs: Any) -> list[Resource | ResourceList]:
        resources = cast(dict[str, Any], self.__resources)
        # In first call, ignore ResourceNotFoundError and set default value for results
        try:
            results = await self.__search(
                self.__build_search(prefix, group, api_version, kind, **kwargs),
                resources, [],
            )
        except ResourceNotFoundError:
            results = []
        if not results:
            await self.invalidate_cache()
            resources = cast(dict[str, Any], self.__resources)
            results = await self.__search(
                self.__build_search(prefix, group, api_version, kind, **kwargs),
                resources, [],
            )
        self.__maybe_write_cache()
        return results

    async def __search(self, parts: list[Any], resources: dict[str, Any],
                       req_params: list[str]) -> list[Resource | ResourceList]:
        part = parts[0]
        if part != '*':
            resource_part = resources.get(part)
            if not resource_part:
                return []
            elif isinstance(resource_part, ResourceGroup):
                if len(req_params) != 2:
                    raise ValueError("prefix and group params should be present, have %s" % req_params)
                # Check if we've requested resources for this group
                if not resource_part.resources:
                    prefix, group, version = req_params[0], req_params[1], part
                    try:
                        resource_part.resources = await self.get_resources_for_api_version(
                            prefix, group, part, resource_part.preferred)
                    except NotFoundError:
                        raise ResourceNotFoundError

                    self._cache['resources'][prefix][group][version] = resource_part
                    self.__update_cache = True
                return await self.__search(parts[1:], resource_part.resources, req_params)
            elif isinstance(resource_part, dict):
                # In this case parts [0] will be a specified prefix, group, version
                # as we recurse
                return await self.__search(parts[1:], resource_part, req_params + [part])
            else:
                if parts[1] != '*' and isinstance(parts[1], dict):
                    return [
                        _resource for _resource in resource_part
                        if all(getattr(_resource, term) == value for term, value in parts[1].items())
                    ]
                else:
                    return cast(list[Resource | ResourceList], resource_part)
        else:
            matches: list[Resource | ResourceList] = []
            for key in resources.keys():
                matches.extend(await self.__search([key] + parts[1:], resources, req_params))
            return matches

    @staticmethod
    def __build_search(prefix: str | None = None, group: str | None = None,
                       api_version: str | None = None, kind: str | None = None,
                       **kwargs: Any) -> list[Any]:
        if not group and api_version and '/' in api_version:
            group, api_version = api_version.split('/')

        items = [prefix, group, api_version, kind, kwargs]
        return list(map(lambda x: x or '*', items))

    async def __aiter__(self) -> AsyncIterator[list[Resource | ResourceList]]:
        resources = cast(dict[str, Any], self.__resources)
        for prefix, groups in resources.items():
            for group, versions in groups.items():
                for version, rg in versions.items():
                    # Request resources for this groupVersion if we haven't yet
                    if not rg.resources:
                        rg.resources = await self.get_resources_for_api_version(
                            prefix, group, version, rg.preferred)
                        self._cache['resources'][prefix][group][version] = rg
                        self.__update_cache = True
                    for _, resource in rg.resources.items():
                        yield resource
        self.__maybe_write_cache()


class EagerDiscoverer(Discoverer):
    """ A convenient container for storing discovered API resources. Allows
        easy searching and retrieval of specific resources.

        All resources are discovered for the cluster upon object instantiation.
    """

    __resources: dict[str, Any] | None

    def update(self, resources: dict[str, Any]) -> None:
        self.__resources = resources

    def __init__(self, client: "DynamicClient", cache_file: str | None):
        self.__resources = None
        Discoverer.__init__(self, client, cache_file)

    async def discover(self) -> None:
        self.__resources = await self.parse_api_groups(request_resources=True)

    @property
    async def api_groups(self) -> KeysView[str]:
        """ list available api groups """
        groups = await self.parse_api_groups(request_resources=True, update=True)
        return cast(KeysView[str], groups['apis'].keys())

    async def search(self, *, prefix: str | None = None, group: str | None = None,
                     api_version: str | None = None, kind: str | None = None,
                     **kwargs: Any) -> list[Resource | ResourceList]:
        """ Takes keyword arguments and returns matching resources. The search
            will happen in the following order:
                prefix: The api prefix for a resource, ie, /api, /oapi, /apis. Can usually be ignored
                group: The api group of a resource. Will also be extracted from api_version if it is present there
                api_version: The api version of a resource
                kind: The kind of the resource
                arbitrary arguments (see below), in random order

            The arbitrary arguments can be any valid attribute for an Resource object
        """
        resources = cast(dict[str, Any], self.__resources)
        results = self.__search(
            self.__build_search(prefix, group, api_version, kind, **kwargs),
            resources,
        )
        if not results:
            await self.invalidate_cache()
            resources = cast(dict[str, Any], self.__resources)
            results = self.__search(
                self.__build_search(prefix, group, api_version, kind, **kwargs),
                resources,
            )
        return results

    @staticmethod
    def __build_search(prefix: str | None = None, group: str | None = None,
                       api_version: str | None = None, kind: str | None = None,
                       **kwargs: Any) -> list[Any]:
        if not group and api_version and '/' in api_version:
            group, api_version = api_version.split('/')

        items = [prefix, group, api_version, kind, kwargs]
        return list(map(lambda x: x or '*', items))

    def __search(self, parts: list[Any],
                 resources: dict[str, Any]) -> list[Resource | ResourceList]:
        part = parts[0]
        resource_part = resources.get(part)

        if part != '*' and resource_part:
            if isinstance(resource_part, ResourceGroup):
                return self.__search(parts[1:], resource_part.resources)
            elif isinstance(resource_part, dict):
                return self.__search(parts[1:], resource_part)
            else:
                if parts[1] != '*' and isinstance(parts[1], dict):
                    return [
                        _resource for _resource in resource_part
                        if all(getattr(_resource, term) == value for term, value in parts[1].items())
                    ]
                else:
                    return cast(list[Resource | ResourceList], resource_part)
        elif part == '*':
            matches: list[Resource | ResourceList] = []
            for key in resources.keys():
                matches.extend(self.__search([key] + parts[1:], resources))
            return matches
        return []

    def __iter__(self) -> Iterator[list[Resource | ResourceList]]:
        resources_by_prefix = cast(dict[str, Any], self.__resources)
        for _, groups in resources_by_prefix.items():
            for _, versions in groups.items():
                for _, rg in versions.items():
                    for _, resource in rg.resources.items():
                        yield resource


class ResourceGroup:
    """Helper class for Discoverer container"""
    def __init__(self, preferred: bool,
                 resources: dict[str, list[Resource | ResourceList]] | None = None):
        self.preferred = preferred
        self.resources = resources or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            '_type': 'ResourceGroup',
            'preferred': self.preferred,
            'resources': self.resources,
        }


class CacheEncoder(json.JSONEncoder):

    def default(self, o: Any) -> Any:
        return o.to_dict()


class CacheDecoder(json.JSONDecoder):
    def __init__(self, client: "DynamicClient", *args: Any, **kwargs: Any):
        self.client = client
        json.JSONDecoder.__init__(self, object_hook=self.object_hook, *args, **kwargs)

    def object_hook(self, obj: dict[str, Any]) -> Any:
        if '_type' not in obj:
            return obj
        _type = obj.pop('_type')
        if _type == 'Resource':
            return Resource(client=self.client, **obj)
        elif _type == 'ResourceList':
            return ResourceList(self.client, **obj)
        elif _type == 'ResourceGroup':
            resources = self.object_hook(obj['resources'])
            self._link_lists(resources)
            return ResourceGroup(obj['preferred'], resources=resources)
        return obj

    @staticmethod
    def _link_lists(resources: dict[str, list[Resource | ResourceList]]) -> None:
        """ Give each list its base resource again. Resources that share a kind
            are stored in the same order as their lists.
        """
        for kind, found in resources.items():
            base_resources = [r for r in found if not isinstance(r, ResourceList)]
            lists = [r for r in resources.get(f'{kind}List', []) if isinstance(r, ResourceList)]
            for base_resource, resource_list in zip(base_resources, lists):
                resource_list.set_base_resource(base_resource)
