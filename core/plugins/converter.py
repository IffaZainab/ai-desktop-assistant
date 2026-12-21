"""Calculator, unit conversion and currency conversion."""
import ast
import operator
import re
import time

from core.plugins.netutil import fetch_json
from core.plugins.reminders import _digits          # "forty five" -> "45"
from core.registry import tool

# ====================== calculator ======================

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.FloorDiv: operator.floordiv}

_WORD_OPS = [
    (r"\bto the power of\b|\bpower\b", "**"),
    (r"\bmultiplied by\b|\btimes\b|\bx\b", "*"),
    (r"\bdivided by\b|\bover\b", "/"),
    (r"\bplus\b", "+"),
    (r"\bminus\b", "-"),
    (r"\bmodulo\b|\bmod\b", "%"),
]


def _eval(node):
    """Evaluates only numbers and + - * / % ** (nothing else can run)."""
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("power too big")
        return _OPS[type(node.op)](left, right)
    raise ValueError("unsupported")


def _to_expression(text: str):
    """'15 percent of 240' -> '(15/100)* 240'. Returns None if it is not maths."""
    t = _digits(str(text).lower().replace(",", "").replace("?", ""))
    t = re.sub(r"^(?:the|a|an)\s+", "", t.strip())
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:percent|%)\s*of\b", r"(\1/100)*", t)
    t = re.sub(r"square root of\s+(\d+(?:\.\d+)?)", r"(\1)**0.5", t)
    t = re.sub(r"\bsquared\b", "**2", t)
    t = re.sub(r"\bcubed\b", "**3", t)
    for pattern, symbol in _WORD_OPS:
        t = re.sub(pattern, f" {symbol} ", t)
    t = t.replace("^", "**").strip()
    if (not re.fullmatch(r"[\d\s.+\-*/()%]+", t) or not re.search(r"\d", t)
            or not re.search(r"[+\-*/%]", t)):
        return None
    return t


def _num(x) -> str:
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    if isinstance(x, int):
        return f"{x:,}"
    if abs(x) >= 0.01:
        return f"{round(x, 2):,}"
    return f"{x:.3g}"


@tool(
    description="Does maths: arithmetic, percentages, powers and square roots.",
    args='{"expression": "15 percent of 240"}',
    examples=[("What is 15 percent of 240?", {"expression": "15 percent of 240"})],
    triggers=("plus", "minus", "times", "divided", "percent", "calculate", "multipl",
              "power", "squared", "root", "+", "-", "*", "/"),
    patterns=[
        (r"^(?:please\s+)?(?:calculate|compute|solve|what(?:'s| is)|how much is)\s+(.+)$",
         lambda m: {"expression": m.group(1)} if _to_expression(m.group(1)) else None),
    ],
)
def calculate(expression: str) -> str:
    expr = _to_expression(str(expression))
    if not expr:
        return "I couldn't understand that calculation."
    try:
        result = _eval(ast.parse(expr, mode="eval"))
    except ZeroDivisionError:
        return "You can't divide by zero."
    except Exception:
        return "I couldn't work that out."
    return f"The answer is {_num(result)}."


# ====================== units ======================

_UNITS = {}


def _u(category, factor, singular, plural, *aliases):
    for name in (singular, plural, *aliases):
        _UNITS[name.lower()] = (category, factor, singular, plural)


_u("length", 0.001, "millimeter", "millimeters", "millimetre", "millimetres", "mm")
_u("length", 0.01, "centimeter", "centimeters", "centimetre", "centimetres", "cm")
_u("length", 1, "meter", "meters", "metre", "metres", "m")
_u("length", 1000, "kilometer", "kilometers", "kilometre", "kilometres", "km")
_u("length", 0.0254, "inch", "inches")
_u("length", 0.3048, "foot", "feet", "ft")
_u("length", 0.9144, "yard", "yards", "yd")
_u("length", 1609.344, "mile", "miles", "mi")
_u("mass", 1e-6, "milligram", "milligrams", "mg")
_u("mass", 0.001, "gram", "grams", "g")
_u("mass", 1, "kilogram", "kilograms", "kg", "kilo", "kilos")
_u("mass", 0.45359237, "pound", "pounds", "lb", "lbs")
_u("mass", 0.028349523, "ounce", "ounces", "oz")
_u("mass", 1000, "tonne", "tonnes", "ton", "tons", "metric ton", "metric tons")
_u("volume", 0.001, "milliliter", "milliliters", "millilitre", "millilitres", "ml")
_u("volume", 1, "liter", "liters", "litre", "litres", "l")
_u("volume", 3.785411784, "gallon", "gallons")
_u("volume", 0.2365882365, "cup", "cups")
_u("volume", 0.0147867648, "tablespoon", "tablespoons", "tbsp")
_u("volume", 0.00492892159, "teaspoon", "teaspoons", "tsp")
_u("volume", 0.473176473, "pint", "pints")
_u("volume", 0.946352946, "quart", "quarts")
_u("speed", 1 / 3.6, "kilometer per hour", "kilometers per hour",
   "kilometre per hour", "kilometres per hour", "km/h", "kmh", "kph")
_u("speed", 0.44704, "mile per hour", "miles per hour", "mph")
_u("speed", 1, "meter per second", "meters per second", "m/s", "mps")
_u("speed", 0.514444, "knot", "knots")
_u("data", 1, "byte", "bytes")
_u("data", 1024, "kilobyte", "kilobytes", "kb")
_u("data", 1024 ** 2, "megabyte", "megabytes", "mb")
_u("data", 1024 ** 3, "gigabyte", "gigabytes", "gb")
_u("data", 1024 ** 4, "terabyte", "terabytes", "tb")
_u("temperature", "c", "degree Celsius", "degrees Celsius", "celsius", "centigrade", "c")
_u("temperature", "f", "degree Fahrenheit", "degrees Fahrenheit", "fahrenheit", "f")
_u("temperature", "k", "kelvin", "kelvins")

_TO_C = {"c": lambda v: v, "f": lambda v: (v - 32) * 5 / 9, "k": lambda v: v - 273.15}
_FROM_C = {"c": lambda v: v, "f": lambda v: v * 9 / 5 + 32, "k": lambda v: v + 273.15}


def _clean_unit(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text).lower().strip(" .?"))
    return re.sub(r"^(?:the|a|an|one|degrees?|deg)\s+", "", text)


def _lookup(unit):
    u = _clean_unit(unit)
    for candidate in (u, u.rstrip("s"), u.removesuffix("es")):
        if candidate in _UNITS:
            return _UNITS[candidate]
    return None


# ====================== currency ======================

# code: (singular, plural, other names people say)
_CURRENCIES = {
    "USD": ("US dollar", "US dollars", "dollar", "dollars", "usd", "american dollar", "american dollars", "buck", "bucks"),
    "PKR": ("Pakistani rupee", "Pakistani rupees", "rupee", "rupees", "pkr"),
    "INR": ("Indian rupee", "Indian rupees", "inr"),
    "EUR": ("euro", "euros", "eur"),
    "GBP": ("British pound", "British pounds", "pound", "pounds", "gbp", "sterling", "pound sterling", "pounds sterling"),
    "SAR": ("Saudi riyal", "Saudi riyals", "riyal", "riyals", "sar"),
    "AED": ("UAE dirham", "UAE dirhams", "dirham", "dirhams", "aed"),
    "JPY": ("Japanese yen", "Japanese yen", "yen", "jpy"),
    "CNY": ("Chinese yuan", "Chinese yuan", "yuan", "rmb", "cny", "renminbi"),
    "CAD": ("Canadian dollar", "Canadian dollars", "cad"),
    "AUD": ("Australian dollar", "Australian dollars", "aud"),
    "CHF": ("Swiss franc", "Swiss francs", "franc", "francs", "chf"),
    "TRY": ("Turkish lira", "Turkish lira", "lira"),
    "BDT": ("Bangladeshi taka", "Bangladeshi taka", "taka", "bdt"),
}
_CURRENCY_NAMES = {}
for _code, _names in _CURRENCIES.items():
    for _name in (*_names, _code):
        _CURRENCY_NAMES[_name.lower()] = _code

_rates = {"time": 0.0, "data": {}}


def _currency(unit):
    u = _clean_unit(unit)
    for candidate in (u, u.rstrip("s")):
        if candidate in _CURRENCY_NAMES:
            return _CURRENCY_NAMES[candidate]
    return None


def _usd_rates() -> dict:
    """Free exchange rates (no key), refreshed every 6 hours. Includes PKR."""
    if _rates["data"] and time.time() - _rates["time"] < 6 * 3600:
        return _rates["data"]
    try:
        data = fetch_json("https://open.er-api.com/v6/latest/USD")
        if data.get("result") != "success":
            raise ValueError("bad answer")
        _rates.update(time=time.time(), data=data["rates"])
    except Exception:
        if not _rates["data"]:
            raise
    return _rates["data"]


def _money(x: float) -> str:
    return f"{round(x):,}" if abs(x - round(x)) < 0.005 else f"{x:,.2f}"


def _name(names, value: float) -> str:
    return names[0] if value == 1 else names[1]


def _args(amount_and_unit: str, to_unit: str):
    """Builds the tool arguments, or None if these are not units we know."""
    t = _digits(amount_and_unit.lower().strip())
    m = re.match(r"^(\d[\d,]*(?:\.\d+)?)\s*(.+)$", t)
    amount, unit = (m.group(1), m.group(2)) if m else ("1", t)
    for u in (unit, to_unit):
        if not (_lookup(u) or _currency(u)):
            return None
    return {"amount": amount, "from_unit": unit, "to_unit": to_unit}


@tool(
    description="Converts units (length, weight, volume, temperature, speed, data) and currencies (dollars, rupees, euros...).",
    args='{"amount": 50, "from_unit": "dollars", "to_unit": "rupees"}',
    examples=[("Convert 50 dollars to rupees.", {"amount": 50, "from_unit": "dollars", "to_unit": "rupees"}),
              ("How many kilometers is 5 miles?", {"amount": 5, "from_unit": "miles", "to_unit": "kilometers"})],
    triggers=("convert", "dollar", "rupee", "euro", "pound", "riyal", "dirham", "yen", "mile",
              "kilomet", "meter", "metre", "inch", "feet", "foot", "kg", "gram", "celsius",
              "fahrenheit", "liter", "litre", "gallon", "mph"),
    patterns=[
        (r"^(?:please\s+)?convert\s+(.+?)\s+(?:to|into|in)\s+(.+)$",
         lambda m: _args(m.group(1), m.group(2))),
        (r"^(?:how much is|what(?:'s| is))\s+(.+?)\s+(?:in|to|into)\s+(.+)$",
         lambda m: _args(m.group(1), m.group(2))),
        (r"^how (?:many|much)\s+(.+?)\s+(?:are in|is in|in)\s+(.+)$",
         lambda m: _args(m.group(2), m.group(1))),
        (r"^(\d[\d,.]*\s*.+?)\s+(?:in|to|into)\s+(.+)$",
         lambda m: _args(m.group(1), m.group(2))),
    ],
)
def convert(amount, from_unit: str, to_unit: str) -> str:
    try:
        value = float(str(amount).replace(",", ""))
    except ValueError:
        return "How much should I convert?"

    src_cur, dst_cur = _currency(from_unit), _currency(to_unit)
    if src_cur and dst_cur:
        try:
            rates = _usd_rates()
            result = value / rates[src_cur] * rates[dst_cur]
        except Exception:
            return "I couldn't get the exchange rate. Please check your internet connection."
        return (f"{_money(value)} {_name(_CURRENCIES[src_cur], value)} is "
                f"{_money(result)} {_name(_CURRENCIES[dst_cur], result)}.")

    src, dst = _lookup(from_unit), _lookup(to_unit)
    if not src or not dst:
        return f"I don't know how to convert {from_unit} to {to_unit}."
    if src[0] != dst[0]:
        return f"I can't convert {src[3]} to {dst[3]}."
    if src[0] == "temperature":
        result = _FROM_C[dst[1]](_TO_C[src[1]](value))
    else:
        result = value * src[1] / dst[1]
    return f"{_num(value)} {_name(src[2:], value)} is {_num(result)} {_name(dst[2:], result)}."