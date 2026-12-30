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

import datetime
import json
import logging
import math
import sys
import threading
import time
from http import HTTPStatus

import urllib3

from .electionconfig import Config
from .leaderelectionrecord import LeaderElectionRecord

logger = logging.getLogger("leaderelection")

"""
This package implements leader election using an annotation in a Kubernetes object.
The onstarted_leading function is run in a thread and when it returns, if it does
it might not be safe to run it again in a process.

At first all candidates are considered followers. The one to create a lock or update
an existing lock first becomes the leader and remains so until it keeps renewing its
lease.
"""

# Renew attempts still running, by id of their lock. An attempt keeps its
# lock alive until it removes its own entry, so the id cannot be reused.
_renew_attempts: dict[int, threading.Thread] = {}


class LeaderElection:
    def __init__(self, election_config: Config) -> None:
        if election_config is None:
            sys.exit("argument config not passed")

        # Latest record observed in the created lock object
        self.observed_record: LeaderElectionRecord | None = None

        # The configuration set for this candidate
        self.election_config: Config = election_config

        # Latest update time of the lock
        self.observed_time_milliseconds: int = 0

    # Point of entry to Leader election
    def run(self) -> None:
        # Try to create/ acquire a lock
        if self.acquire():
            logger.info("{} successfully acquired lease".format(self.election_config.lock.identity))

            # Start leading and call OnStartedLeading()
            leading_failed = threading.Event()
            threading.Thread(target=self.run_onstarted_leading, args=(leading_failed,), daemon=True).start()

            self.renew_loop(leading_failed)

            # Failed to update lease, run OnStoppedLeading callback
            self.election_config.onstopped_leading()

    def run_onstarted_leading(self, leading_failed: threading.Event) -> None:
        # Run the callback in this thread, recording whether it raised. Without
        # this the exception is swallowed by the worker thread and the lease keeps
        # being renewed even though the work it protects is no longer running.
        try:
            self.election_config.onstarted_leading()
        except Exception:
            logger.exception("onstarted_leading raised an exception, stopping leading")
            leading_failed.set()

    def acquire(self) -> bool:
        # Follower
        logger.info("{} is a follower".format(self.election_config.lock.identity))
        retry_period = self.election_config.retry_period

        # A renew attempt that outlived renew_deadline in an earlier election
        # on this lock may still be waiting on its request. Let it finish
        # first, so that it does not race with the attempts below.
        attempt = _renew_attempts.get(id(self.election_config.lock))
        if attempt is not None:
            logger.info("Waiting for the renew attempt left from the last run")
            attempt.join()

        while True:
            succeeded = self.try_acquire_or_renew()

            if succeeded:
                return True

            time.sleep(retry_period)

    def renew_loop(self, leading_failed: threading.Event | None = None) -> None:
        # Leader
        logger.info("Leader has entered renew loop and will try to update lease continuously")

        retry_period = self.election_config.retry_period
        renew_deadline = self.election_config.renew_deadline

        while True:
            # onstarted_leading raised, so stop renewing a lease that no longer
            # protects anything and let run() call onstopped_leading.
            if leading_failed is not None and leading_failed.is_set():
                return

            deadline = time.monotonic() + renew_deadline
            succeeded: bool | None = False

            while time.monotonic() < deadline:
                succeeded = self.try_renew(deadline)

                # The attempt is still running at the deadline. Stop leading
                # now instead of sleeping or starting another attempt.
                if succeeded is None:
                    logger.info("Renew request hung past renew_deadline")
                    return
                if succeeded:
                    break
                remaining = deadline - time.monotonic()
                time.sleep(max(min(retry_period, remaining), 0))

            if succeeded:
                time.sleep(retry_period)
                continue

            # failed to renew, return
            return

    def try_renew(self, deadline: float) -> bool | None:
        # The lock request can hang without a reply, as the client sets no
        # request timeout by default. Run the attempt in its own thread and
        # wait for it only until the renew deadline, so a hung request cannot
        # keep this candidate leading past it.
        # deadline is a time.monotonic() value. Returns None if the attempt is
        # still running at the deadline.
        key = id(self.election_config.lock)
        outcome: list[bool | BaseException] = []

        def attempt() -> None:
            try:
                outcome.append(self.try_acquire_or_renew())
            except BaseException as e:
                outcome.append(e)
            finally:
                if _renew_attempts.get(key) is threading.current_thread():
                    _renew_attempts.pop(key, None)

        thread = threading.Thread(target=attempt, daemon=True)
        _renew_attempts[key] = thread
        try:
            thread.start()
        except BaseException:
            _renew_attempts.pop(key, None)
            raise
        thread.join(max(deadline - time.monotonic(), 0))

        if thread.is_alive():
            return None
        result = outcome[0]
        if isinstance(result, BaseException):
            raise result
        return result

    def try_acquire_or_renew(self) -> bool:
        now_timestamp = time.time()
        now = datetime.datetime.fromtimestamp(now_timestamp)

        # Check if lock is created. A transport error raised by the lock, such
        # as a refused connection while the API server restarts, fails only
        # this attempt, as an error returned by the lock does. An invalid URL
        # in the configuration is not a transport error and propagates.
        try:
            lock_result = self.election_config.lock.get(self.election_config.lock.name,
                                                        self.election_config.lock.namespace)
        except urllib3.exceptions.LocationValueError:
            raise
        except urllib3.exceptions.HTTPError as e:
            logger.info("Error retrieving resource lock {} as {!r}".format(
                self.election_config.lock.name, e))
            return False

        # create a default Election record for this candidate
        leader_election_record = LeaderElectionRecord(self.election_config.lock.identity,
                                                     str(self.election_config.lease_duration), str(now), str(now))

        # A lock is not created with that name, try to create one
        if lock_result[0] is False:
            error = lock_result[1]
            # The error body comes straight from the API server, but anything
            # sitting in front of it (ingress, load balancer, proxy) can answer
            # with an HTML page, an empty payload or some other non-JSON body.
            # Only a clean 404 means the lock is absent and may be created;
            # everything else is retried on the next period instead of taking
            # the whole leader election down.
            error_code = None
            try:
                if error.body is not None:
                    error_code = json.loads(error.body)['code']
            except (ValueError, TypeError, KeyError, AttributeError):
                error_code = None
            if error_code != HTTPStatus.NOT_FOUND:
                logger.info(
                    "Error retrieving resource lock {} as {}".format(
                        self.election_config.lock.name,
                        error.reason))
                return False

            logger.info("{} is trying to create a lock".format(leader_election_record.holder_identity))
            try:
                create_status = self.election_config.lock.create(name=self.election_config.lock.name,
                                                                 namespace=self.election_config.lock.namespace,
                                                                 election_record=leader_election_record)
            except urllib3.exceptions.LocationValueError:
                raise
            except urllib3.exceptions.HTTPError as e:
                logger.info("{} Failed to create lock as {!r}".format(
                    leader_election_record.holder_identity, e))
                return False

            if create_status is False:
                logger.info("{} Failed to create lock".format(leader_election_record.holder_identity))
                return False

            self.observed_record = leader_election_record
            self.observed_time_milliseconds = int(time.time() * 1000)
            return True

        old_election_record = lock_result[1]

        # A lock exists with that name
        # Validate old_election_record
        if old_election_record is None:
            # try to update lock with proper annotation and election record
            return self.update_lock(leader_election_record)

        if (old_election_record.holder_identity is None or old_election_record.lease_duration is None
                or old_election_record.acquire_time is None or old_election_record.renew_time is None):
            # try to update lock with proper annotation and election record
            leader_election_record.leader_transitions = old_election_record.leader_transitions + 1
            return self.update_lock(leader_election_record)

        # Report transitions
        if self.observed_record and self.observed_record.holder_identity != old_election_record.holder_identity:
            logger.info("Leader has switched to {}".format(old_election_record.holder_identity))

        observed_record = self.observed_record
        if observed_record is None or old_election_record.__dict__ != observed_record.__dict__:
            observed_record = old_election_record
            self.observed_record = old_election_record
            self.observed_time_milliseconds = int(time.time() * 1000)

        # Use the duration recorded by the holder, or our own if that is not a
        # positive finite number.
        try:
            lease_duration = float(str(observed_record.lease_duration))
        except ValueError:
            lease_duration = 0
        if not 0 < lease_duration < math.inf:
            lease_duration = self.election_config.lease_duration

        # If This candidate is not the leader and lease duration is yet to finish
        if (self.election_config.lock.identity != observed_record.holder_identity
                and self.observed_time_milliseconds + lease_duration * 1000 > int(now_timestamp * 1000)):
            logger.info("yet to finish lease_duration, lease held by {} and has not expired".format(old_election_record.holder_identity))
            return False

        # If this candidate is the Leader
        if self.election_config.lock.identity == observed_record.holder_identity:
            # Leader updates renewTime, but keeps acquire_time unchanged
            leader_election_record.acquire_time = observed_record.acquire_time
            leader_election_record.leader_transitions = observed_record.leader_transitions
        else:
            leader_election_record.leader_transitions = observed_record.leader_transitions + 1

        return self.update_lock(leader_election_record)

    def update_lock(self, leader_election_record: LeaderElectionRecord) -> bool:
        # Update object with latest election record
        try:
            update_status = self.election_config.lock.update(self.election_config.lock.name,
                                                             self.election_config.lock.namespace,
                                                             leader_election_record)
        except urllib3.exceptions.LocationValueError:
            raise
        except urllib3.exceptions.HTTPError as e:
            logger.info("{} failed to acquire lease as {!r}".format(
                leader_election_record.holder_identity, e))
            return False

        if update_status is False:
            logger.info("{} failed to acquire lease".format(leader_election_record.holder_identity))
            return False

        self.observed_record = leader_election_record
        self.observed_time_milliseconds = int(time.time() * 1000)
        logger.info("leader {} has successfully acquired lease".format(leader_election_record.holder_identity))
        return True
