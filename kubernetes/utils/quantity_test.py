# Copyright 2024 The Kubernetes Authors.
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

import unittest
from decimal import Decimal

from kubernetes.utils.quantity import format_quantity, parse_quantity


class TestFormatQuantity(unittest.TestCase):
    def test_format_quantity_rejects_non_finite_values(self):
        # "NaNMi" and "InfinityMi" are not quantities the API server accepts,
        # and parse_quantity() refuses to read them back.
        for value in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
            with self.assertRaises(ValueError):
                format_quantity(value, "Mi")

            with self.assertRaises(ValueError):
                format_quantity(value, "")

    def test_format_quantity_rejects_non_finite_floats(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                format_quantity(value, "Mi")

    def test_format_quantity_accepts_a_float(self):
        # parse_quantity() takes an int, a float or a Decimal, so format_quantity()
        # should not fail with a TypeError on the float case.
        self.assertEqual(format_quantity(1024.0, "Ki"), "1Ki")
        self.assertEqual(format_quantity(2048, "Ki"), "2Ki")
        self.assertEqual(format_quantity(Decimal(2048), "Ki"), "2Ki")

    def test_format_quantity_still_round_trips(self):
        self.assertEqual(parse_quantity(format_quantity(Decimal(1024), "Ki")), Decimal(1024))
        self.assertEqual(format_quantity(Decimal(1536), "Ki"), "1.5Ki")


if __name__ == "__main__":
    unittest.main()
