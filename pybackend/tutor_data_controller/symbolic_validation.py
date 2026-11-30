"""Parse and verify the symbolic structure of a generated question.

These functions are copied from data/mathcamps_converter.py, because the
backend container cannot import the data/ folder. If you change the parser
or the verifier there, change this file as well.

Input must be trusted: SymPy's parse_expr is not a sandbox.
"""
from __future__ import annotations

import ast
import math
import re
from decimal import Decimal
from typing import Any

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    parse_expr,
    standard_transformations,
)

TRANSFORMATIONS = standard_transformations + (convert_xor,)
IDENT = re.compile(r"[A-Za-z_]\w*")
NUMBER = re.compile(r"(?<![\w.])(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?")
ANSWER_TYPES = {"integer", "decimal", "fraction", "string", "unknown"}
MAX_SIGNIFICANT_DIGITS = 6
LENGTH_WORDS = re.compile(r"\b(length|side|distance|width|height)\b", re.I)


def infer_answer_type(answer: Any, explicit_answer_type: str | None = None) -> str:
    """Return a canonical answer type from ANSWER_TYPES."""
    if explicit_answer_type is not None:
        explicit = str(explicit_answer_type).strip().lower()
        if explicit in ANSWER_TYPES:
            return explicit
    if answer is None:
        return "unknown"
    s = str(answer).strip()
    if re.fullmatch(r"[+-]?\d+/\d+", s):
        return "fraction"
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?", s):
        return "decimal"
    if re.fullmatch(r"[+-]?\d+", s):
        return "integer"
    return "string"


def parse_symbolic_struct(raw_struct_str: str) -> dict:
    """Convert [[var]] and [[question]] text to variables, equations and question."""
    if not isinstance(raw_struct_str, str) or not raw_struct_str.strip():
        raise ValueError("Empty symbolic structure")

    variables: list[dict] = []
    equations: list[dict] = []
    question: dict | None = None

    pattern = re.compile(
        r"\[\[\s*(var|question)\s+(.*?)\]\](?=\s|$|\[\[)", re.S | re.I
    )

    directives = []
    last_end = 0
    for m in pattern.finditer(raw_struct_str):
        unexpected = raw_struct_str[last_end:m.start()]
        if unexpected.strip():
            raise ValueError(f"Unexpected text before directive: {unexpected!r}")
        directives.append((m.group(1).lower(), m.group(2).strip()))
        last_end = m.end()

    trailing = raw_struct_str[last_end:]
    if trailing.strip():
        raise ValueError(f"Unexpected trailing text: {trailing!r}")
    if not directives:
        raise ValueError(f"No directives found: {raw_struct_str}")

    for kind, body in directives:
        if kind == "var":
            if "=" not in body:
                raise ValueError(f"Invalid var directive: {body}")
            lhs, rhs = (x.strip() for x in body.split("=", 1))
            if not lhs or not rhs:
                raise ValueError(f"Invalid var directive: {body}")
            if IDENT.fullmatch(lhs):
                variables.append({"name": lhs, "expression": rhs})
            else:
                equations.append({"lhs": lhs, "rhs": rhs})
            continue

        # Format 1: [[question target = expression = ['h']]]
        extended = re.fullmatch(
            r"([A-Za-z_]\w*)\s*=\s*(.*?)\s*=\s*(\[.*\])", body, re.S
        )
        # Format 2: [[question target = ['attr1', 'attr2']]]
        standard = re.fullmatch(r"([A-Za-z_]\w*)\s*=\s*(\[.*\])", body, re.S)
        # Format 3: [[question target = attr1]]
        simple = re.fullmatch(r"([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)", body)

        if extended:
            target = extended.group(1)
            expression = extended.group(2).strip()
            deps_str = extended.group(3)
            if expression:
                equations.append({"lhs": target, "rhs": expression})
            deps = _literal_list(deps_str)
        elif standard:
            target = standard.group(1)
            deps = _literal_list(standard.group(2))
        elif simple:
            target = simple.group(1)
            deps = [simple.group(2)]
        else:
            raise ValueError(f"Invalid question: {body}")

        if not isinstance(deps, list) or not all(isinstance(x, str) for x in deps):
            raise ValueError("Question dependencies must be a list of strings")
        if question is not None:
            raise ValueError("Multiple question directives found")
        question = {"target": target, "depends_on": deps}

    if question is None:
        raise ValueError("Missing question directive")

    return {"variables": variables, "equations": equations, "question": question}


def _literal_list(deps_str: str) -> Any:
    try:
        return ast.literal_eval(deps_str)
    except (ValueError, SyntaxError) as e:
        raise ValueError(f"Invalid question dependencies: {deps_str}") from e


def _clean_decimal_token(token: str, max_sig: int = 12) -> tuple[str, bool]:
    """Remove binary-float tails only when the value is very close to a short decimal."""
    digits = len(
        re.sub("[^0-9]", "", token.split("e")[0].split("E")[0]).lstrip("0")
    )
    if digits < 14:
        return token, False
    original = Decimal(token)
    for places in range(4, max_sig + 1):
        rounded = round(original, places)
        if rounded != original and abs(rounded - original) <= Decimal("2e-14") * max(
            abs(original), Decimal(1)
        ):
            return format(rounded, "f"), True
    return token, False


def _exactify(expr: str, cleanup: bool = True) -> str:
    def repl(m: re.Match) -> str:
        token = m.group(0)
        revised = _clean_decimal_token(token)[0] if cleanup else token
        return f'Rational("{revised}")'

    return NUMBER.sub(repl, expr)


def _parse(expr: Any, env: dict | None = None, cleanup: bool = True) -> sp.Expr:
    formatted = _exactify(str(expr), cleanup)
    local = {
        "Rational": sp.Rational,
        "sqrt": sp.sqrt,
        "Abs": sp.Abs,
        "pi": sp.pi,
        "E": sp.E,
    }
    if env:
        local.update(env)
    return parse_expr(
        formatted, local_dict=local, transformations=TRANSFORMATIONS, evaluate=True
    )


def evaluate_struct(
    data: dict, *, positive_only: bool = False, is_real: bool = False
) -> Any:
    """Solve the parsed structure and return the value of the question target."""
    env: dict = {}
    equations = []
    deps = data["question"]["depends_on"]

    for v in data.get("variables", []):
        value = _parse(v["expression"], env)
        if value.free_symbols:
            equations.append(sp.Eq(sp.Symbol(v["name"]), value, evaluate=False))
        else:
            env[v["name"]] = sp.simplify(value)

    for eq in data.get("equations", []):
        equations.append(
            sp.Eq(_parse(eq["lhs"], env), _parse(eq["rhs"], env), evaluate=False)
        )

    if equations:
        query_symbols = []
        for d in deps:
            query_symbols.extend(sorted(_parse(d, env).free_symbols, key=str))
        unknowns = list(dict.fromkeys(query_symbols))
        if not unknowns:
            raise ValueError("Equation question has no unknown symbols")
        if is_real:
            mapping = {s: sp.Symbol(s.name, real=True) for s in unknowns}
            equations = [eq.subs(mapping) for eq in equations]
            unknowns = [mapping[s] for s in unknowns]
        solutions = sp.solve(equations, unknowns, dict=True)
        if not solutions:
            raise ValueError("No solution to equation(s)")
        if positive_only:
            solutions = [
                s
                for s in solutions
                if all(sp.ask(sp.Q.positive(s.get(u))) is True for u in unknowns)
            ]
        if len(solutions) != 1 or any(u not in solutions[0] for u in unknowns):
            raise ValueError(
                f"Ambiguous solutions: {solutions}; add constraints to select one"
            )
        solved_env = {**env, **{str(k): v for k, v in solutions[0].items()}}
        values = {d: sp.simplify(_parse(d, solved_env)) for d in deps}
    else:
        values = {}
        for d in deps:
            val = _parse(d, env)
            if val.free_symbols:
                raise ValueError(f"Unresolved symbols: {val.free_symbols}")
            values[d] = sp.simplify(val)

    return values[deps[0]] if len(deps) == 1 else values


def _as_mapping(text: str) -> dict | None:
    try:
        node = ast.parse(str(text).strip(), mode="eval").body
        if not isinstance(node, ast.Dict):
            return None
        out = {}
        for key, value in zip(node.keys, node.values):
            if isinstance(key, ast.Name):
                name = key.id
            elif isinstance(key, ast.Constant):
                name = str(key.value)
            else:
                return None
            out[name] = sp.sympify(ast.unparse(value), rational=True)
        return out
    except (SyntaxError, ValueError, TypeError, sp.SympifyError):
        return None


def _decimal_tolerance(expected: sp.Expr, sig: int) -> sp.Expr:
    magnitude = abs(float(expected))
    power = math.floor(math.log10(magnitude)) if magnitude else 0
    return sp.Rational(1, 2) * sp.Pow(10, power - sig + 1)


def verify_answer(
    source: Any, computed: Any, answer_type: str, allowed: list[str],
    sig: int = MAX_SIGNIFICANT_DIGITS,
) -> tuple[str, str]:
    """Compare the given answer with the computed one.

    Returns (status, detail). Status is "pass", "fail", "not_evaluated" or "error".
    """
    if source is None or str(source).strip() == "":
        return "not_evaluated", "Missing source answer"
    if isinstance(computed, dict):
        expected = _as_mapping(source)
        if expected is None:
            return "not_evaluated", "Source answer is not a readable variable-value mapping"
        if set(expected) != set(str(k) for k in computed):
            return "fail", "Solution variables differ"
        good = all(sp.simplify(expected[k] - computed[k]) == 0 for k in expected)
        return ("pass" if good else "fail"), f"System comparison: expected {expected}; computed {computed}"
    if answer_type == "string":
        return "not_evaluated", "Non-numeric string answer"
    try:
        expected = _parse(str(source), cleanup=False)
    except Exception as exc:
        return "error", f"Answer parse failed: {exc}"
    if expected.free_symbols:
        return "not_evaluated", "Non-numeric expected answer"
    diff = sp.simplify(expected - computed)
    if diff == 0:
        return "pass", "Exact mathematical equality"
    if answer_type == "decimal" and "fraction" in allowed and "/" in str(source):
        return "fail", f"Fractions are permitted but {expected} != {computed}"
    if answer_type == "decimal":
        s = str(source)
        supplied = (
            len(re.sub("[^0-9]", "", s.split(".")[1].split("e")[0].split("E")[0]).rstrip("0"))
            if "." in s
            else sig
        )
        effective = min(sig, max(1, supplied))
        tol = _decimal_tolerance(expected, effective)
        if abs(diff) <= tol:
            return "pass", f"Decimal agrees within {effective} significant digits"
        return "fail", f"Decimal mismatch: source {expected}, computed {computed}, difference {abs(diff)} > tolerance {tol}"
    return "fail", f"Exact mismatch: source {expected}, computed {computed}"


def check_question(
    statement: str, symbolic_struct: str, answer: str,
    answer_type: str | None, accepted_answer_types: list[str],
) -> dict:
    """Parse the structure and verify the answer. This never raises.

    Returns the parsed structure in database format, the canonical answer
    type, the equation count, and the verification status ("pass", "fail"
    or "unchecked", which are the values the database validator accepts).

    If the structure cannot be parsed, the result has no
    parsedSymbolicStruct or equationCount key, and the status is
    "unchecked". Both fields are optional in the database validator.
    """
    kind = infer_answer_type(answer, answer_type)

    try:
        parsed = parse_symbolic_struct(symbolic_struct)
    except Exception as exc:
        return {
            "answer_type": kind,
            "answerVerificationStatus": "unchecked",
            "answerVerificationDetail": (
                f"Symbolic structure parse failed: {type(exc).__name__}: {exc}"
            ),
        }

    try:
        positive = bool(LENGTH_WORDS.search(statement or ""))
        is_real = accepted_answer_types in (["integer"], ["number"])
        computed = evaluate_struct(parsed, positive_only=positive, is_real=is_real)
        status, detail = verify_answer(answer, computed, kind, accepted_answer_types)
    except Exception as exc:
        status, detail = "error", f"{type(exc).__name__}: {exc}"

    db_status = status if status in ("pass", "fail") else "unchecked"

    return {
        "parsedSymbolicStruct": {
            "variables": parsed["variables"],
            "equations": parsed["equations"],
            "question": {
                "target": parsed["question"]["target"],
                "dependsOn": parsed["question"]["depends_on"],
            },
        },
        "equationCount": len(parsed["equations"]),
        "answer_type": kind,
        "answerVerificationStatus": db_status,
        "answerVerificationDetail": detail,
    }
