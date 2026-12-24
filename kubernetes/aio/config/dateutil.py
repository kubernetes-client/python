# Copyright 2017 The Kubernetes Authors.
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
import math
import re


class TimezoneInfo(datetime.tzinfo):
    def __init__(self, h: float, m: float) -> None:
        if h != 0:
            minutes = math.copysign(abs(m), h)
        elif math.copysign(1, h) < 0:
            minutes = -abs(m)
        else:
            minutes = m
        self._delta = datetime.timedelta(hours=h, minutes=minutes)
        self._name = "UTC"
        if self._delta != datetime.timedelta(0):
            sign = "-" if self._delta < datetime.timedelta(0) else "+"
            self._name += "%s%02d:%02d" % (sign, abs(h), abs(m))

    def utcoffset(self, dt: datetime.datetime | None) -> datetime.timedelta:
        return self._delta

    def tzname(self, dt: datetime.datetime | None) -> str:
        return self._name

    def dst(self, dt: datetime.datetime | None) -> datetime.timedelta:
        return datetime.timedelta(0)


UTC = TimezoneInfo(0, 0)

# ref https://www.ietf.org/rfc/rfc3339.txt
_re_rfc3339 = re.compile(r"(\d\d\d\d)-(\d\d)-(\d\d)"        # full-date
                         r"[ Tt]"                           # Separator
                         r"(\d\d):(\d\d):(\d\d)([.,]\d+)?"  # partial-time
                         r"([zZ ]|[-+]\d\d?:\d\d)?",        # time-offset
                         re.VERBOSE + re.IGNORECASE)
_re_timezone = re.compile(r"([-+])(\d\d?):?(\d\d)?")

MICROSEC_PER_SEC = 1000000


def parse_rfc3339(s: str | datetime.datetime) -> datetime.datetime:
    if isinstance(s, datetime.datetime):
        if not s.tzinfo:
            return s.replace(tzinfo=UTC)
        return s
    
    m = _re_rfc3339.fullmatch(s.strip())
    if m is None:
        raise ValueError(
            f"Invalid RFC3339 datetime: {s!r} "
            "(expected YYYY-MM-DDTHH:MM:SS[.frac][Z|±HH:MM])"
        )
    
    groups = m.groups()
    dt = [0] * 7
    for x in range(6):
        dt[x] = int(groups[x])
    
    us = 0
    if groups[6] is not None:
        # Read the digits rather than going through a float, which loses a
        # microsecond for fractions such as .000249. Digits past the sixth
        # are dropped, as before.
        us = int(groups[6][1:7].ljust(6, "0"))
    
    tz = UTC
    if groups[7] is not None and groups[7] not in ('Z', 'z', ' '):
        tz_match = _re_timezone.search(groups[7])
        if tz_match is None:
            raise ValueError(
                f"Invalid timezone format in RFC3339 string {s!r}: "
                f"timezone part {groups[7]!r} does not match expected "
                f"format (±HH:MM)"
            )
        tz_groups = tz_match.groups()
        hour = int(tz_groups[1])
        minute = 0
        if tz_groups[0] == "-":
            hour *= -1
        if tz_groups[2]:
            minute = int(tz_groups[2])
            if tz_groups[0] == "-":
                minute *= -1
        tz = TimezoneInfo(hour, minute)
    
    try:
        return datetime.datetime(
            year=dt[0], month=dt[1], day=dt[2],
            hour=dt[3], minute=dt[4], second=dt[5],
            microsecond=us, tzinfo=tz)
    except ValueError as e:
        raise ValueError(
            f"Invalid date/time values in RFC3339 string {s!r}: {e}"
        ) from e



def format_rfc3339(date_time: datetime.datetime) -> str:
    if date_time.tzinfo is None:
        date_time = date_time.replace(tzinfo=UTC)
    date_time = date_time.astimezone(UTC)
    return date_time.strftime('%Y-%m-%dT%H:%M:%SZ')
