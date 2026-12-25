from __future__ import annotations

import asyncio.subprocess
from collections.abc import Mapping
import json
import shlex
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .kube_config import ConfigNode


async def google_auth_credentials(provider: ConfigNode | Mapping[str, Any]) -> SimpleNamespace:

    if 'cmd-path' not in provider or 'cmd-args' not in provider:
        raise ValueError('GoogleAuth via gcloud is supported! Values for cmd-path, cmd-args are required.')

    cmd_args = shlex.split(provider['cmd-args'])
    cmd_exec = asyncio.create_subprocess_exec(provider['cmd-path'],
                                              *cmd_args,
                                              stdin=None,
                                              stdout=asyncio.subprocess.PIPE,
                                              stderr=asyncio.subprocess.PIPE)
    proc = await cmd_exec

    assert proc.stdout is not None
    raw_data = await proc.stdout.read()
    data = json.loads(raw_data.decode('ascii').rstrip())

    await proc.wait()
    return SimpleNamespace(
        token=data['credential']['access_token'],
        expiry=data['credential']['token_expiry']
    )
