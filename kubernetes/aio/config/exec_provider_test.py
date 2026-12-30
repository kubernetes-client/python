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

import asyncio.subprocess
import json
import sys
from unittest import IsolatedAsyncioTestCase
from unittest.mock import ANY, AsyncMock, MagicMock, patch

from .config_exception import ConfigException
from .exec_provider import ExecProvider
from .kube_config import ConfigNode


def tty_stdout(is_tty):
    stdout = MagicMock()
    stdout.isatty.return_value = is_tty
    return patch('sys.stdout', new=stdout)


class ExecProviderTest(IsolatedAsyncioTestCase):

    def setUp(self):
        self.input_ok = ConfigNode('test', {
            'command': 'aws-iam-authenticator',
            'args': ['token', '-i', 'dummy'],
            'apiVersion': 'client.authentication.k8s.io/v1beta1',
            'env': None
        })
        self.output_ok = """
        {
            "apiVersion": "client.authentication.k8s.io/v1beta1",
            "kind": "ExecCredential",
            "status": {
                "token": "dummy"
            }
        }
        """

        process_patch = patch('kubernetes.aio.config.exec_provider.asyncio.create_subprocess_exec')
        self.exec_mock = process_patch.start()
        self.process_mock = self.exec_mock.return_value
        self.process_mock.stdout.read = AsyncMock(return_value=self.output_ok)
        self.process_mock.stderr.read = AsyncMock(return_value='')
        self.process_mock.wait = AsyncMock(return_value=0)
        # What run() passes as stdin and stderr, depending on whether the
        # test runner has a terminal.
        self.stdin = (None if sys.stdout.isatty()
                      else asyncio.subprocess.DEVNULL)
        self.stderr = (None if sys.stdout.isatty()
                       else asyncio.subprocess.PIPE)

    def tearDown(self):
        patch.stopall()

    def test_missing_input_keys(self):
        exec_configs = [{}, {'command': ''}, {'apiVersion': ''}]
        for exec_config in exec_configs:
            with self.assertRaises(ConfigException) as context:
                ExecProvider(exec_config)
            self.assertIn('exec: malformed request. missing key',
                          context.exception.args[0])

    async def test_error_code_returned(self):
        self.process_mock.stdout.read.return_value = ''
        self.process_mock.wait.return_value = 1
        with self.assertRaisesRegex(ConfigException, 'exec: process returned 1'):
            ep = ExecProvider(self.input_ok)
            await ep.run()

    async def test_error_code_with_bytes_stderr(self):
        self.process_mock.stdout.read.return_value = b''
        self.process_mock.stderr.read.return_value = b'permission denied\n'
        self.process_mock.wait.return_value = 1
        with self.assertRaisesRegex(
                ConfigException, r'^exec: process returned 1\. permission denied$'):
            ep = ExecProvider(self.input_ok)
            await ep.run()

    async def test_nonjson_output_returned(self):
        self.process_mock.stdout.read.return_value = ''
        with self.assertRaisesRegex(ConfigException, 'exec: failed to decode process output'):
            ep = ExecProvider(self.input_ok)
            await ep.run()

    async def test_missing_output_keys(self):
        outputs = [
            """
            {
                "kind": "ExecCredential",
                "status": {
                    "token": "dummy"
                }
            }
            """, """
            {
                "apiVersion": "client.authentication.k8s.io/v1beta1",
                "status": {
                    "token": "dummy"
                }
            }
            """, """
            {
                "apiVersion": "client.authentication.k8s.io/v1beta1",
                "kind": "ExecCredential"
            }
            """
        ]
        for output in outputs:
            self.process_mock.stdout.read.return_value = output
            with self.assertRaisesRegex(ConfigException, 'exec: malformed response. missing key'):
                ep = ExecProvider(self.input_ok)
                await ep.run()

    async def test_mismatched_api_version(self):
        wrong_api_version = 'client.authentication.k8s.io/v1'
        output = """
        {
            "apiVersion": "%s",
            "kind": "ExecCredential",
            "status": {
                "token": "dummy"
            }
        }
        """ % wrong_api_version
        self.process_mock.stdout.read.return_value = output
        with self.assertRaisesRegex(
                ConfigException,
                'exec: plugin api version {} does not match'.format(wrong_api_version)):
            ep = ExecProvider(self.input_ok)
            await ep.run()

    async def test_ok_01(self):
        ep = ExecProvider(self.input_ok)
        result = await ep.run()
        self.assertTrue(isinstance(result, dict))
        self.assertTrue('token' in result)
        self.exec_mock.assert_called_once_with('aws-iam-authenticator', 'token', '-i', 'dummy',
                                               cwd=None, env=ANY, stderr=self.stderr, stdin=self.stdin, stdout=-1)
        self.process_mock.stdout.read.assert_awaited_once()
        self.process_mock.stderr.read.assert_awaited_once()
        self.process_mock.wait.assert_awaited_once()

    async def test_ok_with_args(self):
        input_ok = ConfigNode('test', {
            'command': 'aws-iam-authenticator',
            'apiVersion': 'client.authentication.k8s.io/v1beta1',
            'args': ['token', '-i', 'dummy', '--mock', '90']
        })
        ep = ExecProvider(input_ok)
        result = await ep.run()
        self.assertTrue(isinstance(result, dict))
        self.assertTrue('token' in result)
        self.exec_mock.assert_called_once_with('aws-iam-authenticator', 'token', '-i', 'dummy', '--mock', '90',
                                               cwd=None, env=ANY, stderr=self.stderr, stdin=self.stdin, stdout=-1)
        self.process_mock.stdout.read.assert_awaited_once()
        self.process_mock.stderr.read.assert_awaited_once()
        self.process_mock.wait.assert_awaited_once()

    async def test_ok_with_env(self):

        input_ok = ConfigNode('test', {
            'command': 'aws-iam-authenticator',
            'apiVersion': 'client.authentication.k8s.io/v1beta1',
            'args': ['token', '-i', 'dummy'],
            'env': [{'name': 'EXEC_PROVIDER_ENV_NAME',
                     'value': 'EXEC_PROVIDER_ENV_VALUE'}]})

        ep = ExecProvider(input_ok)
        result = await ep.run()
        self.assertTrue(isinstance(result, dict))
        self.assertTrue('token' in result)

        env_used = self.exec_mock.await_args_list[0][1]['env']
        self.assertEqual(env_used['EXEC_PROVIDER_ENV_NAME'], 'EXEC_PROVIDER_ENV_VALUE')
        self.assertEqual(json.loads(env_used['KUBERNETES_EXEC_INFO']), {'apiVersion':
                                                                        'client.authentication.k8s.io/v1beta1',
                                                                        'kind': 'ExecCredential',
                                                                        'spec': {'interactive': sys.stdout.isatty()}})
        self.exec_mock.assert_called_once_with('aws-iam-authenticator', 'token', '-i', 'dummy',
                                               cwd=None, env=ANY, stderr=self.stderr, stdin=self.stdin, stdout=-1)
        self.process_mock.stdout.read.assert_awaited_once()
        self.process_mock.stderr.read.assert_awaited_once()
        self.process_mock.wait.assert_awaited_once()

    def _input_with_cluster(self, provide_cluster_info=True):
        return ConfigNode('test', {
            'command': 'aws-iam-authenticator',
            'args': ['token', '-i', 'dummy'],
            'apiVersion': 'client.authentication.k8s.io/v1beta1',
            'provideClusterInfo': provide_cluster_info,
        })

    async def test_run_in_dir(self):
        await ExecProvider(self.input_ok, '/some/directory').run()
        self.assertEqual(self.exec_mock.call_args.kwargs['cwd'],
                         '/some/directory')

    async def test_with_cluster_info(self):
        cluster = ConfigNode('cluster', {'server': 'name.company.com'})
        await ExecProvider(self._input_with_cluster(), None, cluster).run()
        self.assertEqual(self._exec_info()['spec']['cluster'],
                         {'server': 'name.company.com'})

    async def test_with_cluster_info_from_exec_extension(self):
        cluster_value = {
            'server': 'name.company.com',
            'extensions': [
                {'name': 'other', 'extension': {'namespace': 'ignored'}},
                {
                    'name': 'client.authentication.k8s.io/exec',
                    'extension': {'namespace': 'myproject',
                                  'name': 'mycluster'},
                },
            ],
        }
        cluster = ConfigNode('cluster', cluster_value)
        await ExecProvider(self._input_with_cluster(), None, cluster).run()
        sent = self._exec_info()['spec']['cluster']
        self.assertEqual(sent['server'], 'name.company.com')
        self.assertEqual(sent['config'],
                         {'namespace': 'myproject', 'name': 'mycluster'})
        # The kubeconfig's own cluster entry is left as it was.
        self.assertNotIn('config', cluster_value)

    async def test_without_provide_cluster_info(self):
        cluster = ConfigNode('cluster', {'server': 'name.company.com'})
        for config in (self.input_ok, self._input_with_cluster(False)):
            with self.subTest(config=config.value):
                await ExecProvider(config, None, cluster).run()
                self.assertNotIn('cluster', self._exec_info()['spec'])

    def _input_with_interactive_mode(self, mode):
        return ConfigNode('test', {
            'command': 'aws-iam-authenticator',
            'args': ['token', '-i', 'dummy'],
            'apiVersion': 'client.authentication.k8s.io/v1beta1',
            'interactiveMode': mode,
        })

    def _exec_info(self):
        env = self.exec_mock.call_args.kwargs['env']
        return json.loads(env['KUBERNETES_EXEC_INFO'])

    async def test_interactive_mode_never_in_terminal(self):
        with tty_stdout(True):
            await ExecProvider(self._input_with_interactive_mode('Never')).run()
        self.assertFalse(self._exec_info()['spec']['interactive'])
        # Like client-go, the plugin gets no stdin rather than the terminal's.
        self.assertEqual(self.exec_mock.call_args.kwargs['stdin'],
                         asyncio.subprocess.DEVNULL)
        # Its stderr is captured for the error message.
        self.assertEqual(self.exec_mock.call_args.kwargs['stderr'],
                         asyncio.subprocess.PIPE)

    async def test_interactive_mode_if_available(self):
        # In a terminal the plugin keeps the terminal's stdin and stderr, so
        # it can show a login prompt; without one, stderr is captured.
        for is_tty, stdin, stderr in (
                (True, None, None),
                (False, asyncio.subprocess.DEVNULL, asyncio.subprocess.PIPE)):
            with self.subTest(is_tty=is_tty):
                with tty_stdout(is_tty):
                    await ExecProvider(
                        self._input_with_interactive_mode('IfAvailable')).run()
                self.assertEqual(self._exec_info()['spec']['interactive'],
                                 is_tty)
                self.assertEqual(self.exec_mock.call_args.kwargs['stdin'],
                                 stdin)
                self.assertEqual(self.exec_mock.call_args.kwargs['stderr'],
                                 stderr)

    async def test_interactive_mode_always_without_terminal(self):
        with tty_stdout(False):
            with self.assertRaisesRegex(ConfigException,
                                        'interactiveMode is Always'):
                await ExecProvider(
                    self._input_with_interactive_mode('Always')).run()
        self.exec_mock.assert_not_called()

    def test_interactive_mode_invalid(self):
        for mode in ('never', 'Sometimes'):
            with self.subTest(mode=mode):
                with self.assertRaisesRegex(ConfigException,
                                            'invalid interactiveMode'):
                    ExecProvider(self._input_with_interactive_mode(mode))


class ExecProviderProcessTest(IsolatedAsyncioTestCase):
    """Runs a real plugin process instead of a mock."""

    def _plugin(self, script):
        return ExecProvider(ConfigNode('test', {
            'command': sys.executable,
            'args': ['-c', script],
            'apiVersion': 'client.authentication.k8s.io/v1beta1',
            'interactiveMode': 'Never',
        }))

    async def test_plugin_that_fills_the_stderr_pipe(self):
        # The plugin writes more to stderr than a pipe holds before it writes
        # its credential, so stderr has to be read while stdout is.
        script = (
            "import json, sys\n"
            "sys.stderr.write('x' * 1000000)\n"
            "sys.stderr.flush()\n"
            "print(json.dumps({'apiVersion': "
            "'client.authentication.k8s.io/v1beta1', "
            "'kind': 'ExecCredential', 'status': {'token': 'dummy'}}))\n"
        )
        status = await asyncio.wait_for(self._plugin(script).run(), 30)
        self.assertEqual(status, {'token': 'dummy'})

    async def test_failing_plugin_stderr_in_the_error(self):
        script = "import sys\nsys.stderr.write('permission denied')\nsys.exit(3)\n"
        with self.assertRaisesRegex(
                ConfigException,
                'exec: process returned 3. permission denied'):
            await asyncio.wait_for(self._plugin(script).run(), 30)
