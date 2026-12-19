# Copyright 2021 The Kubernetes Authors.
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

import logging
import sys
from collections.abc import Callable
from typing import Any, Literal, Protocol

from kubernetes.client.exceptions import ApiException

from .leaderelectionrecord import LeaderElectionRecord

logger = logging.getLogger("leaderelection")


class ResourceLock(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def namespace(self) -> str: ...
    @property
    def identity(self) -> str: ...

    def get(
        self, name: str, namespace: str
    ) -> (
        tuple[Literal[True], LeaderElectionRecord | None]
        | tuple[Literal[False], ApiException]
    ): ...

    def create(
        self, name: str, namespace: str, election_record: LeaderElectionRecord
    ) -> bool: ...

    def update(
        self, name: str, namespace: str, updated_record: LeaderElectionRecord
    ) -> bool: ...


class Config:
    # Validate config, exit if an error is detected
    def __init__(
        self,
        lock: ResourceLock,
        lease_duration: float,
        renew_deadline: float,
        retry_period: float,
        onstarted_leading: Callable[[], Any],
        onstopped_leading: Callable[[], Any] | None,
    ) -> None:
        self.jitter_factor: float = 1.2

        if lock is None:
            sys.exit("lock cannot be None")
        self.lock: ResourceLock = lock

        if lease_duration <= renew_deadline:
            sys.exit("lease_duration must be greater than renew_deadline")

        if renew_deadline <= self.jitter_factor * retry_period:
            sys.exit("renewDeadline must be greater than retry_period*jitter_factor")

        if lease_duration < 1:
            sys.exit("lease_duration must be greater than one")

        if renew_deadline < 1:
            sys.exit("renew_deadline must be greater than one")

        if retry_period < 1:
            sys.exit("retry_period must be greater than one")

        self.lease_duration: float = lease_duration
        self.renew_deadline: float = renew_deadline
        self.retry_period: float = retry_period

        if onstarted_leading is None:
            sys.exit("callback onstarted_leading cannot be None")
        self.onstarted_leading: Callable[[], Any] = onstarted_leading

        self.onstopped_leading: Callable[[], Any]
        if onstopped_leading is None:
            self.onstopped_leading = self.on_stoppedleading_callback
        else:
            self.onstopped_leading = onstopped_leading

    # Default callback for when the current candidate if a leader, stops leading
    def on_stoppedleading_callback(self) -> None:
        logger.info("stopped leading")
