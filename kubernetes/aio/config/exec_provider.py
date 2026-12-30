# Copyright 2018 The Kubernetes Authors.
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

import asyncio
import asyncio.subprocess
import json
import os
import sys
from typing import TYPE_CHECKING, Any

from .config_exception import ConfigException

if TYPE_CHECKING:
    from .kube_config import ConfigNode


async def _read_all(stream: asyncio.StreamReader | None) -> bytes:
    """Read a subprocess pipe to the end, or return b'' if it isn't piped."""
    if stream is None:
        return b''
    return await stream.read()


class ExecProvider(object):
    """
    Implementation of the proposal for out-of-tree client authentication providers
    as described here --
    https://github.com/kubernetes/community/blob/master/contributors/design-proposals/auth/kubectl-exec-plugins.md

    Missing from implementation:

    * TLS cert support
    * caching
    """

    def __init__(self, exec_config: ConfigNode, cwd: str | None = None,
                 cluster: ConfigNode | None = None) -> None:
        """
        cwd is the directory the plugin runs in, normally the one the
        kubeconfig was read from. cluster is the kubeconfig's cluster, sent to
        the plugin in KUBERNETES_EXEC_INFO when provideClusterInfo is set.
        """
        for key in ['command', 'apiVersion']:
            if key not in exec_config:
                raise ConfigException(
                    'exec: malformed request. missing key \'%s\'' % key)
        self.api_version: str = exec_config['apiVersion']
        self.args: list[str] = [exec_config['command']]
        if exec_config.safe_get('args'):
            self.args.extend(exec_config['args'])
        self.env: dict[str, str] = os.environ.copy()
        if exec_config.safe_get('env'):
            additional_vars = {}
            for item in exec_config['env']:
                name = item['name']
                value = item['value']
                additional_vars[name] = value
            self.env.update(additional_vars)
        self.cluster: ConfigNode | None
        if exec_config.safe_get('provideClusterInfo'):
            self.cluster = cluster
        else:
            self.cluster = None
        self.cwd: str | None = cwd or None
        # client-go defaults a missing interactiveMode to IfAvailable and
        # rejects any other value it doesn't know.
        self.interactive_mode: str = (
            exec_config.safe_get('interactiveMode') or 'IfAvailable')
        if self.interactive_mode not in ('Never', 'IfAvailable', 'Always'):
            raise ConfigException(
                'exec: invalid interactiveMode %r, expected Never, '
                'IfAvailable or Always' % self.interactive_mode)

    async def run(self, previous_response: dict[str, Any] | None = None) -> dict[str, Any]:
        # Validate the run can be executed on Windows
        if type(asyncio.get_event_loop()).__name__ == '_WindowsSelectorEventLoop':
            raise ConfigException(
                'exec: _WindowsSelectorEventLoop does NOT support subprocesses, see README.md'
            )

        has_terminal = hasattr(sys.stdout, 'isatty') and sys.stdout.isatty()
        # Same rules as client-go: Never keeps the plugin away from the
        # terminal, and Always fails when there is no terminal to use.
        if self.interactive_mode == 'Always' and not has_terminal:
            raise ConfigException(
                'exec: interactiveMode is Always but there is no terminal')
        is_interactive = has_terminal and self.interactive_mode != 'Never'
        kubernetes_exec_info: dict[str, Any] = {
            'apiVersion': self.api_version,
            'kind': 'ExecCredential',
            'spec': {
                'interactive': is_interactive
            }
        }
        if previous_response:
            kubernetes_exec_info['spec']['response'] = previous_response
        if self.cluster:
            # A copy, so the plugin config isn't written into the kubeconfig.
            cluster_info = dict(self.cluster.value)
            for extension in cluster_info.get('extensions') or []:
                if extension.get('name') == 'client.authentication.k8s.io/exec':
                    cluster_info['config'] = extension.get('extension')
                    break
            kubernetes_exec_info['spec']['cluster'] = cluster_info
        self.env['KUBERNETES_EXEC_INFO'] = json.dumps(kubernetes_exec_info)

        # None inherits the terminal's stdin; a non-interactive plugin gets
        # /dev/null instead, like Go's nil Stdin in client-go. An interactive
        # plugin also keeps the terminal's stderr, as in the sync provider, so
        # a login prompt it writes there is shown; otherwise stderr is
        # captured for the error message.
        stdin = None if is_interactive else asyncio.subprocess.DEVNULL
        stderr_pipe = None if is_interactive else asyncio.subprocess.PIPE
        cmd_exec = asyncio.create_subprocess_exec(*self.args,
                                                  cwd=self.cwd,
                                                  env=self.env,
                                                  stdin=stdin,
                                                  stdout=asyncio.subprocess.PIPE,
                                                  stderr=stderr_pipe)
        proc = await cmd_exec
        assert proc.stdout is not None
        # Read both pipes at the same time: a plugin that fills the stderr
        # pipe before it closes stdout would otherwise wait forever.
        stdout, stderr = await asyncio.gather(
            proc.stdout.read(), _read_all(proc.stderr))
        exit_code = await proc.wait()

        if exit_code != 0:
            msg = 'exec: process returned %d' % exit_code
            stderr = stderr.strip()
            if stderr:
                stderr_text = (
                    stderr.decode('utf-8', errors='replace')
                    if isinstance(stderr, bytes)
                    else stderr
                )
                msg += '. %s' % stderr_text
            raise ConfigException(msg)
        try:
            data = json.loads(stdout)
        except ValueError as de:
            raise ConfigException(
                'exec: failed to decode process output: %s' % de)
        for key in ('apiVersion', 'kind', 'status'):
            if key not in data:
                raise ConfigException(
                    'exec: malformed response. missing key \'%s\'' % key)
        if data['apiVersion'] != self.api_version:
            raise ConfigException(
                'exec: plugin api version %s does not match %s' %
                (data['apiVersion'], self.api_version))
        return data['status']
