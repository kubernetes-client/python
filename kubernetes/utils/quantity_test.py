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

    def test_format_quantity_uses_the_decimal_form_of_a_float(self):
        # Decimal(0.3) is the binary fraction 0.2999999999999999888977697537,
        # so the shortest decimal form has to be used instead.
        self.assertEqual(format_quantity(0.3, "m"), "300m")
        self.assertEqual(format_quantity(0.1, ""), "0.1")
        self.assertEqual(format_quantity(1024.0, "Ki"), "1Ki")
        self.assertEqual(format_quantity(0.5, "m"), "500m")

    def test_format_quantity_rejects_types_it_cannot_read(self):
        for value in (True, False, "100", "abc", None, [1], {"a": 1}):
            with self.assertRaises(TypeError):
                format_quantity(value, "Ki")

    def test_format_quantity_rejects_a_non_finite_quantize(self):
        for quantize in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
            with self.assertRaises(ValueError):
                format_quantity(Decimal(1024), "Ki", quantize=quantize)

    def test_format_quantity_quantizes_a_float(self):
        self.assertEqual(
            format_quantity(0.3, "m", quantize=Decimal("0.01")), "300.00m"
        )

    def test_format_quantity_quantizes_without_a_suffix(self):
        value = Decimal("1.2345")
        self.assertEqual(format_quantity(value, "", quantize=Decimal("0.01")), "1.23")
        self.assertEqual(format_quantity(value, "", quantize=Decimal(0)), "1")
        self.assertEqual(format_quantity(value, ""), "1.2345")

    def test_format_quantity_rejects_an_unknown_suffix(self):
        # An unknown suffix is a ValueError, not the KeyError a bare dict lookup
        # would raise.
        for suffix in ("K", "x", "Kxxi", "i"):
            with self.subTest(suffix=suffix):
                with self.assertRaises(ValueError):
                    format_quantity(Decimal(1000), suffix)

    def test_format_quantity_still_round_trips(self):
        self.assertEqual(parse_quantity(format_quantity(Decimal(1024), "Ki")), Decimal(1024))
        self.assertEqual(format_quantity(Decimal(1536), "Ki"), "1.5Ki")


class TestParseQuantity(unittest.TestCase):
    def test_parses_canonical_quantities(self):
        cases = {
            "1": Decimal("1"),
            "0": Decimal("0"),
            "100m": Decimal("0.1"),
            "1500m": Decimal("1.5"),
            "1k": Decimal("1000"),
            "1M": Decimal("1000000"),
            "1Ki": Decimal("1024"),
            "1.5Ki": Decimal("1536.0"),
            "0.5Gi": Decimal("536870912.0"),
            "-1Gi": Decimal("-1073741824"),
            "1n": Decimal("0.000000001"),
            "1u": Decimal("0.000001"),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), expected)

    def test_rejects_exponent_notation_with_a_suffix(self):
        cases = (
            "1e3n",
            "1e3m",
            "1e3k",
            "1e3Ki",
            "1e-3n",
            "1.5e3M",
            "1e+3n",
            "0.1e2k",
            "1E3k",
            " 1e3k",
            "1e3E",
            "1_0k",
        )
        for value in cases:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_quantity(value)

    def test_parses_exponent_notation_without_a_suffix(self):
        cases = {
            "1e3": Decimal("1e3"),
            "1E3": Decimal("1E3"),
            "1.5e3": Decimal("1.5e3"),
            "1e+3": Decimal("1e+3"),
            "1e-3": Decimal("1e-3"),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), expected)

    def test_rejects_numbers_go_does_not_parse_without_a_suffix(self):
        cases = (
            "1_000",
            "1_0",
            "1e1_0",
            "\uff11\uff12",  # fullwidth digits
            "\u0661\u0662",  # Arabic-Indic digits
            "Infinity",
            "NaN",
            "1e",
            "e3",
            "1e3.5",
        )
        for value in cases:
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError,
                                            "Invalid number format"):
                    parse_quantity(value)

    def test_parses_plain_numbers_without_a_suffix(self):
        cases = {
            "0": Decimal("0"),
            "100": Decimal("100"),
            "+1": Decimal("1"),
            "-1": Decimal("-1"),
            ".5": Decimal("0.5"),
            "5.": Decimal("5"),
            "1.25": Decimal("1.25"),
            " 100": Decimal("100"),
            "100 ": Decimal("100"),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), expected)

    def test_parses_plain_decimal_notation_with_a_suffix(self):
        cases = {
            "1k": Decimal("1000"),
            "1Ki": Decimal("1024"),
            " 100Mi": Decimal("104857600"),
            "+1.5Mi": Decimal("1572864.0"),
            "-2m": Decimal("-0.002"),
            ".5k": Decimal("500.0"),
            "1.k": Decimal("1000"),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), expected)

    def test_rejects_an_uppercase_k_suffix(self):
        # The API server only accepts an uppercase K as the binary "Ki", so a
        # manifest using "1K" is refused by the cluster.
        with self.assertRaises(ValueError):
            parse_quantity("1K")

        with self.assertRaises(ValueError):
            parse_quantity("1.5K")

        self.assertEqual(parse_quantity("1k"), Decimal("1000"))
        self.assertEqual(parse_quantity("1Ki"), Decimal("1024"))

    def test_rounds_values_finer_than_nano(self):
        # resource.ParseQuantity rounds away from zero at nano precision, so
        # these match what the API server stores and returns.
        cases = {
            "0.1n": Decimal("0.000000001"),
            "-0.1n": Decimal("-0.000000001"),
            "0.5n": Decimal("0.000000001"),
            "-0.5n": Decimal("-0.000000001"),
            "0.0000000001": Decimal("0.000000001"),
            "0.0000000004": Decimal("0.000000001"),
            "1.0000000001": Decimal("1.000000001"),
            "-1.0000000001": Decimal("-1.000000001"),
            "1.5e-10": Decimal("0.000000001"),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), expected)

    def test_leaves_nano_precision_alone(self):
        cases = {
            "1n": Decimal("0.000000001"),
            "1.000000001": Decimal("1.000000001"),
            "123456789012345678901234567890": Decimal(
                "123456789012345678901234567890"
            ),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), expected)

    def test_float_input_keeps_the_decimal_the_user_wrote(self):
        # Decimal(0.1) carries the binary noise tail, which the nano rounding then
        # inflated to 0.100000001.
        for value in (0.1, 0.2, 1.1, -0.1):
            with self.subTest(value=value):
                self.assertEqual(parse_quantity(value), Decimal(str(value)))

    def test_rounds_numeric_input_finer_than_nano(self):
        self.assertEqual(
            parse_quantity(Decimal("0.0000000001")), Decimal("0.000000001")
        )
        self.assertEqual(parse_quantity(0.0000000001), Decimal("0.000000001"))

if __name__ == "__main__":
    unittest.main()
