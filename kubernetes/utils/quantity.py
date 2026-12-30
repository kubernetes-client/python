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
import math
import re
from decimal import ROUND_UP, Decimal, DecimalException, InvalidOperation, localcontext

_EXPONENTS = {
    "n": -3,
    "u": -2,
    "m": -1,
    "k": 1,
    "M": 2,
    "G": 3,
    "T": 4,
    "P": 5,
    "E": 6,
}

# Only these prefixes exist in base 1024 (Ki, Mi, Gi, Ti, Pi, Ei).
_BINARY_PREFIXES = "KMGTPE"

_PLAIN_DECIMAL_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
# Without a suffix the number may also carry a decimal exponent ("1e3").
_DECIMAL_WITH_EXPONENT_RE = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")

# A quantity cannot hold more precision than one nano unit, and the API server
# rounds anything finer up to it.
_NANO = Decimal("0.000000001")


def _round_up_to_nano(value: Decimal) -> Decimal:
    """Round a value finer than 1n up to the nearest nano unit.

    ``resource.ParseQuantity`` rounds away from zero at nano precision, so
    ``0.1n`` comes back as ``1n`` and ``-0.1n`` as ``-1n``.
    """
    value_exponent = value.as_tuple().exponent
    nano_exponent = _NANO.as_tuple().exponent
    if (
        not isinstance(value_exponent, int)
        or not isinstance(nano_exponent, int)
        or value_exponent >= nano_exponent
    ):
        return value
    with localcontext() as ctx:
        # quantize needs room for every digit of the result, and the default
        # context precision would silently round large values on the way.
        ctx.prec = max(len(value.as_tuple().digits) + 12, 34)
        return value.quantize(_NANO, rounding=ROUND_UP)


def parse_quantity(quantity: str | int | float | Decimal) -> Decimal:
    """
    Parse kubernetes canonical form quantity like 200Mi to a decimal number.
    Supported SI suffixes:
    base1024: Ki | Mi | Gi | Ti | Pi | Ei
    base1000: n | u | m | "" | k | M | G | T | P | E

    See https://github.com/kubernetes/apimachinery/blob/master/pkg/api/resource/quantity.go

    Input:
    quantity: string. kubernetes canonical form quantity

    Returns:
    Decimal

    Raises:
    ValueError on invalid or unknown input
    """
    if isinstance(quantity, (int, float, Decimal)):
        if isinstance(quantity, float) and not math.isfinite(quantity):
            raise ValueError("Invalid number format: {}".format(quantity))
        # A float carries the binary noise tail that the user never wrote, and the
        # rounding below would inflate it into the result. str() gives the shortest
        # decimal that round-trips, which is what format_quantity() uses too.
        val = Decimal(str(quantity)) if isinstance(quantity, float) else Decimal(quantity)
        if not val.is_finite():
            raise ValueError("Invalid number format: {}".format(quantity))
        return _round_up_to_nano(val)

    quantity = str(quantity)
    number: str | Decimal = quantity
    suffix = None
    if len(quantity) >= 2 and quantity[-1] == "i":
        if quantity[-2] in _BINARY_PREFIXES:
            number = quantity[:-2]
            suffix = quantity[-2:]
    elif len(quantity) >= 1 and quantity[-1] in _EXPONENTS:
        number = quantity[:-1]
        suffix = quantity[-1:]

    # Decimal() also reads forms that resource.ParseQuantity rejects, such as
    # "1_000", "Infinity" or non-ASCII digits, so check the number first. A
    # number with a suffix can't have an exponent ("1e3k" is invalid).
    number_re = (_PLAIN_DECIMAL_RE if suffix is not None
                 else _DECIMAL_WITH_EXPONENT_RE)
    if not number_re.fullmatch(str(number).strip()):
        raise ValueError("Invalid number format: {}".format(number))

    try:
        number = Decimal(number)
        if not number.is_finite():
            raise ValueError("Invalid number format: {}".format(number))
    except InvalidOperation:
        raise ValueError("Invalid number format: {}".format(number))

    if suffix is None:
        return _round_up_to_nano(number)

    if suffix.endswith("i"):
        base = 1024
        exponent = Decimal(_BINARY_PREFIXES.index(suffix[0]) + 1)
    elif len(suffix) == 1:
        base = 1000
        exponent = Decimal(_EXPONENTS[suffix[0]])
    else:
        raise ValueError("{} has unknown suffix".format(quantity))

    try:
        return _round_up_to_nano(number * (base ** exponent))
    except DecimalException as exc:
        raise ValueError("Invalid quantity: {}".format(quantity)) from exc


def format_quantity(
    quantity_value: Decimal | int | float, suffix: str, quantize: Decimal | None = None
) -> str:
    """
    Takes a decimal and produces a string value in kubernetes' canonical quantity form,
    like "200Mi".Users can specify an additional decimal number to quantize the output.

    Example -  Relatively increase pod memory limits:

    # retrieve my_pod
    current_memory: Decimal = parse_quantity(my_pod.spec.containers[0].resources.limits.memory)
    desired_memory = current_memory * 1.2
    desired_memory_str = format_quantity(desired_memory, suffix="Gi", quantize=Decimal(1))
    # patch pod with desired_memory_str

    'quantize=Decimal(1)' ensures that the result does not contain any fractional digits.

    Supported SI suffixes:
    base1024: Ki | Mi | Gi | Ti | Pi | Ei
    base1000: n | u | m | "" | k | M | G | T | P | E

    See https://github.com/kubernetes/apimachinery/blob/master/pkg/api/resource/quantity.go

    Input:
    quantity_value: Decimal, int or float.
                        Quantity as a number which is supposed to converted to a
                        string with SI suffix.
    suffix: string.     The desired suffix/unit-of-measure of the output string
    quantize: Decimal.  Can be used to round/quantize the value before the string
                        is returned. Defaults to None.

    Returns:
    string. Canonical Kubernetes quantity string containing the SI suffix.

    Raises:
    TypeError if the quantity is not a Decimal, an int or a float, and if it is
    a bool.
    ValueError if the quantity or the quantize value is not finite, or if the SI
    suffix is not supported.
    """

    # `parse_quantity()` accepts an int, a float or a Decimal, so do the same
    # here, one branch per type instead of coercing whatever arrives: a str or
    # a bool would otherwise be turned into a number silently ("100" and True
    # both produced nonsense), and "abc" raised InvalidOperation.
    if isinstance(quantity_value, bool) or not isinstance(
        quantity_value, (Decimal, int, float)
    ):
        raise TypeError(
            "quantity_value must be a Decimal, an int or a float, not {}".format(
                type(quantity_value).__name__
            )
        )

    # A float has to go through its shortest decimal form: Decimal(0.3) is the
    # binary fraction 0.299999999999999988897769753748, which formats as
    # "299.9999999999999888977697537m" instead of "300m".
    if isinstance(quantity_value, float):
        if not math.isfinite(quantity_value):
            raise ValueError(f"Invalid quantity: {quantity_value}")
        quantity_value = Decimal(str(quantity_value)).normalize()
    elif isinstance(quantity_value, int):
        quantity_value = Decimal(quantity_value)

    # "NaNMi" and "InfinityMi" are not quantities the API server accepts, and
    # `parse_quantity()` itself refuses to read them back.
    if not quantity_value.is_finite():
        raise ValueError(f"Invalid quantity: {quantity_value}")

    if quantize is not None and not quantize.is_finite():
        raise ValueError(f"Invalid quantize: {quantize}")

    if not suffix:
        if quantize is not None:
            quantity_value = quantity_value.quantize(quantize)
        return format(quantity_value, "f")

    if len(suffix) == 2 and suffix.endswith("i"):
        if suffix[0] not in _BINARY_PREFIXES:
            raise ValueError(f"{quantity_value} has unknown suffix")
        base = 1024
        exponent = Decimal(_BINARY_PREFIXES.index(suffix[0]) + 1)
    elif len(suffix) == 1 and suffix[0] in _EXPONENTS:
        base = 1000
        exponent = Decimal(_EXPONENTS[suffix[0]])
    else:
        raise ValueError(f"{quantity_value} has unknown suffix")

    different_scale = quantity_value / (Decimal(base) ** exponent)
    if quantize is not None:
        different_scale = different_scale.quantize(quantize)
    return format(different_scale, "f") + suffix
