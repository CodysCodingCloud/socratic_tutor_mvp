"""
MathCAMPS data conversion and validation pipeline.

Dependencies:
    pip install pandas sympy

Security:
    SymPy's parse_expr evaluates Python-like expressions internally. Only use this
    module with trusted MathCAMPS symbolic expressions, not arbitrary user input.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable

import pandas as pd
import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    parse_expr,
    rationalize,
    standard_transformations,
)

TRANSFORMATIONS = standard_transformations + (convert_xor, rationalize)

ANSWER_TYPES = {"integer", "decimal", "fraction", "string", "unknown"}
TYPE_MARKERS = {"integer", "decimal", "fraction", "string"}


# ---------------------------------------------------------------------------
# Input normalization
# ---------------------------------------------------------------------------

def flatten_mathcamps(data: Any) -> list[dict[str, Any]]:
    """
    Flatten MathCAMPS records into one list of problem dictionaries.

    Accepts:
      * a flat list of dictionaries;
      * a nested list/tuple of groups of dictionaries;
      * a pandas DataFrame.
    """
    if isinstance(data, pd.DataFrame):
        return data.to_dict(orient="records")

    if not isinstance(data, (list, tuple)):
        raise TypeError("Input must be a DataFrame, list, or tuple.")

    flattened: list[dict[str, Any]] = []

    def visit(item: Any) -> None:
        if isinstance(item, dict):
            flattened.append(item)
        elif isinstance(item, (list, tuple)):
            for child in item:
                visit(child)
        elif item is None:
            return
        else:
            raise TypeError(
                f"Expected a problem dictionary or nested list, got {type(item).__name__}."
            )

    visit(data)
    return flattened


# ---------------------------------------------------------------------------
# Symbolic-structure parsing and SymPy evaluation
# ---------------------------------------------------------------------------

def convert_mathcamps_to_json(raw_struct_str: Any) -> dict[str, Any]:
    """
    Convert a MathCAMPS symbolic-structure string into a JSON-compatible object.

    Question entries may be variable names (['a']) or full expressions
    (['a + b']). Expressions are preserved for evaluation by SymPy.
    """
    if raw_struct_str is None or (
        isinstance(raw_struct_str, float) and pd.isna(raw_struct_str)
    ):
        raise ValueError("Symbolic structure is empty.")

    if not isinstance(raw_struct_str, str):
        raw_struct_str = str(raw_struct_str)

    variables: list[dict[str, str]] = []
    for match in re.finditer(
        r"\[\[\s*var\s+([A-Za-z_]\w*)\s*=\s*(.*?)\s*\]\]",
        raw_struct_str,
        flags=re.DOTALL,
    ):
        name = match.group(1).strip()
        expression = match.group(2).strip()
        if not expression:
            raise ValueError(f"Variable {name!r} has an empty expression.")
        variables.append({"name": name, "expression": expression})

    question_matches = list(re.finditer(
        r"\[\[\s*question\s+([A-Za-z_]\w*)\s*=\s*\[(.*?)\]\s*\]\]",
        raw_struct_str,
        flags=re.DOTALL,
    ))
    if not question_matches:
        raise ValueError("No [[question ...]] directive was found.")

    question_match = question_matches[-1]
    target = question_match.group(1).strip()
    dependency_text = question_match.group(2).strip()

    # Preserve each quoted expression in full, including operators and spaces.
    dependencies = re.findall(r"['\"]([^'\"]*)['\"]", dependency_text)
    if not dependencies and dependency_text:
        raise ValueError(
            f"Could not parse question expression(s) from {dependency_text!r}."
        )
    dependencies = [item.strip() for item in dependencies if item.strip()]

    return {
        "variables": variables,
        "question": {"target": target, "depends_on": dependencies},
    }


def _evaluate_expression(expression: str, environment: dict[str, Any]) -> Any:
    """Evaluate one trusted expression with prior variables available by name."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("Cannot evaluate an empty expression.")

    result = parse_expr(
        expression,
        local_dict=dict(environment),
        transformations=TRANSFORMATIONS,
        evaluate=True,
    )

    # Numeric/symbolic expressions must be fully resolved before being accepted.
    if isinstance(result, sp.Basic) and result.free_symbols:
        unresolved = ", ".join(sorted(str(symbol) for symbol in result.free_symbols))
        raise ValueError(f"Expression contains unresolved symbols: {unresolved}")

    return sp.simplify(result) if isinstance(result, sp.Basic) else result


def evaluate_json_struct(json_data: Any) -> dict[str, Any]:
    """
    Evaluate a parsed symbolic structure.

    Each question dependency is evaluated as an expression against previously
    evaluated variables. For example, ['a + b'] evaluates a + b rather than
    looking for a variable literally named 'a + b'.
    """
    if isinstance(json_data, str):
        data = json.loads(json_data)
    else:
        data = json_data

    if not isinstance(data, dict):
        raise TypeError("Parsed symbolic structure must be a dictionary.")

    environment: dict[str, Any] = {}
    for variable in data.get("variables", []):
        name = variable["name"]
        if name in environment:
            raise ValueError(f"Duplicate variable name: {name!r}")
        environment[name] = _evaluate_expression(variable["expression"], environment)

    question = data.get("question")
    if not isinstance(question, dict):
        raise ValueError("Symbolic structure is missing its question object.")

    target = question.get("target")
    dependencies = question.get("depends_on", [])
    if not target:
        raise ValueError("Question target is missing.")
    if not dependencies:
        raise ValueError("Question has no expressions to evaluate.")

    evaluated_expressions: dict[str, Any] = {}
    for expression in dependencies:
        evaluated_expressions[expression] = _evaluate_expression(expression, environment)

    if len(dependencies) == 1:
        return {target: evaluated_expressions[dependencies[0]]}

    return {target: evaluated_expressions}


def _single_computed_value(evaluated: dict[str, Any]) -> Any:
    """Extract a scalar answer when the question has exactly one dependency."""
    if len(evaluated) != 1:
        raise ValueError("Expected exactly one question target.")
    value = next(iter(evaluated.values()))
    if isinstance(value, dict):
        raise ValueError("Question has multiple dependencies; no single answer can be inferred.")
    return value


# ---------------------------------------------------------------------------
# ID parsing and answer-type inference
# ---------------------------------------------------------------------------

def parse_question_id(identifier: Any, standard: Any = None) -> dict[str, Any]:
    """
    Parse IDs such as:
        6.EE.A.1-1-0
        7.NS.A.3-decimal-0-1
        7.NS.A.3-fraction-0-0

    The standard column is preferred to identify the standard prefix. The
    trailing numeric fields are interpreted as question_sub_num_id and
    question_order. An optional type marker can occur before those fields.
    """
    if identifier is None or pd.isna(identifier):
        raise ValueError("Question ID is missing.")

    identifier = str(identifier).strip()
    standard_text = (
        str(standard).strip()
        if standard is not None and not pd.isna(standard)
        else None
    )

    suffix: str | None = None
    if standard_text and identifier.startswith(standard_text + "-"):
        suffix = identifier[len(standard_text) + 1:]

    if suffix is None:
        # Fallback: split from the right, preserving the standard portion.
        parts = identifier.rsplit("-", 2)
        if len(parts) != 3:
            raise ValueError(f"Question ID does not match expected format: {identifier!r}")
        prefix, sub_id, order = parts
        suffix = f"{sub_id}-{order}"
        if standard_text is None:
            standard_text = prefix

    suffix_match = re.fullmatch(
        r"(?:(?P<type_hint>integer|decimal|fraction|string)-)?"
        r"(?P<sub_id>\d+)-(?P<order>\d+)",
        suffix,
        flags=re.IGNORECASE,
    )
    if not suffix_match:
        raise ValueError(
            f"Question ID suffix must be [type-]sub_id-order: {identifier!r}"
        )

    if not standard_text:
        raise ValueError(f"Could not determine standard from ID {identifier!r}")

    standard_parts = standard_text.split(".")
    if len(standard_parts) < 4:
        raise ValueError(f"Standard does not match expected grade.domain.cluster.number format: {standard_text!r}")

    return {
        "grade": standard_parts[0],
        "domain": standard_parts[1],
        "cluster": standard_parts[2],
        "standard_num": ".".join(standard_parts[3:]),
        "standard_full": standard_text,
        "question_sub_num_id": int(suffix_match.group("sub_id")),
        "question_order": int(suffix_match.group("order")),
        "answer_type_hint": (
            suffix_match.group("type_hint").lower()
            if suffix_match.group("type_hint")
            else None
        ),
    }


def infer_answer_type(
    answer: Any,
    id_type_hint: Any = None,
    explicit_answer_type: Any = None,
) -> tuple[str, str]:
    """
    Infer answer type using this precedence:
      1. explicit answer_type field;
      2. type marker in the ID;
      3. answer's textual representation;
      4. unknown.
    """
    if explicit_answer_type is not None and not pd.isna(explicit_answer_type):
        explicit = str(explicit_answer_type).strip().lower()
        if explicit not in ANSWER_TYPES:
            raise ValueError(f"Unsupported explicit answer_type: {explicit!r}")
        return explicit, "explicit"

    if id_type_hint is not None and not pd.isna(id_type_hint):
        hint = str(id_type_hint).strip().lower()
        if hint in TYPE_MARKERS:
            return hint, "id_suffix"

    if answer is None or (isinstance(answer, float) and pd.isna(answer)):
        return "unknown", "inferred"

    text = str(answer).strip()
    if not text:
        return "unknown", "inferred"
    if re.fullmatch(r"[+-]?\d+/\d+", text):
        return "fraction", "inferred"
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?", text):
        return "decimal", "inferred"
    if re.fullmatch(r"[+-]?\d+", text):
        return "integer", "inferred"
    return "string", "inferred"


# ---------------------------------------------------------------------------
# Answer normalization and verification
# ---------------------------------------------------------------------------

def normalize_sympy_answer(value: Any, answer_type: str) -> str | None:
    """
    Serialize a computed value for storage.

    The exact SymPy result should be retained in memory for comparisons.
    This function only creates a database-friendly representation.
    """
    if value is None:
        return None

    answer_type = str(answer_type).lower()
    if answer_type not in ANSWER_TYPES:
        raise ValueError(f"Unsupported answer type: {answer_type!r}")

    if answer_type == "string":
        return str(value)

    if not isinstance(value, sp.Basic):
        if answer_type == "unknown":
            return str(value)
        raise ValueError(f"Expected a SymPy value for answer type {answer_type!r}.")

    value = sp.simplify(value)

    if answer_type == "integer":
        if value.is_integer is not True:
            raise ValueError(f"Computed value {value} is not an integer.")
        return str(value)

    if answer_type == "fraction":
        if value.is_Rational is not True:
            raise ValueError(f"Computed value {value} is not rational.")
        return f"{value.p}/{value.q}"

    if answer_type == "decimal":
        if value.is_number is not True:
            raise ValueError(f"Computed value {value} is not numeric.")
        return str(sp.N(value, 15))

    if answer_type == "unknown":
        if value.is_Rational:
            return str(value.p) if value.q == 1 else f"{value.p}/{value.q}"
        return str(value)

    return str(value)


def verify_sympy_answer(
    original_answer: Any,
    computed_answer: Any,
    answer_type: str,
) -> tuple[str, str]:
    """
    Compare the source answer with a computed SymPy answer.

    Returns (status, detail), where status is one of:
      pass, fail, not_evaluated, error
    """
    if original_answer is None or (
        isinstance(original_answer, float) and pd.isna(original_answer)
    ):
        return "not_evaluated", "Source answer is missing."

    answer_type = str(answer_type or "unknown").lower()
    expected_text = str(original_answer).strip()

    if answer_type == "string":
        if isinstance(computed_answer, str):
            actual_text = computed_answer.strip()
            if expected_text == actual_text:
                return "pass", "String answers match."
            return "fail", f"Expected {expected_text!r}; computed {actual_text!r}."
        return "not_evaluated", "String answer cannot be verified against a non-string computed result."

    if isinstance(computed_answer, dict):
        return "not_evaluated", "Multiple dependencies produced a mapping rather than one answer."

    try:
        expected = parse_expr(
            expected_text,
            transformations=TRANSFORMATIONS,
            evaluate=True,
        )
        if not isinstance(expected, sp.Basic):
            return "not_evaluated", "Source answer did not parse as a SymPy expression."

        # Enforce answer-type constraints on the source answer as well as the result.
        if answer_type == "integer":
            if expected.is_integer is not True:
                return "fail", f"Source answer {expected_text!r} is not an integer."
            if not isinstance(computed_answer, sp.Basic) or computed_answer.is_integer is not True:
                return "fail", f"Computed result {computed_answer!s} is not an integer."
        elif answer_type == "fraction":
            if expected.is_Rational is not True:
                return "fail", f"Source answer {expected_text!r} is not rational."
            if not isinstance(computed_answer, sp.Basic) or computed_answer.is_Rational is not True:
                return "fail", f"Computed result {computed_answer!s} is not rational."
        elif answer_type == "decimal":
            if expected.is_number is not True:
                return "fail", f"Source answer {expected_text!r} is not numeric."
            if not isinstance(computed_answer, sp.Basic) or computed_answer.is_number is not True:
                return "fail", f"Computed result {computed_answer!s} is not numeric."

        difference = sp.simplify(expected - computed_answer)
        if difference == 0 or difference.is_zero is True:
            return "pass", f"Source answer and computed result are equivalent ({expected} = {computed_answer})."
        if difference.is_zero is False:
            return "fail", f"Source answer is {expected}; computed result is {computed_answer}."
        return "not_evaluated", f"SymPy could not establish equality: {expected} versus {computed_answer}."

    except Exception as exc:
        return "error", f"Could not verify answer: {type(exc).__name__}: {exc}"


# ---------------------------------------------------------------------------
# Full conversion pipeline
# ---------------------------------------------------------------------------

def convert_mathcamps_to_new(input_data: Any) -> pd.DataFrame:
    """
    Convert nested or flat MathCAMPS records into a normalized DataFrame.

    Expected source columns include:
        id, standard, symbolic-struct, new symbolic struct, answer, tag

    The parser uses 'new symbolic struct' first and falls back to
    'symbolic-struct'. Existing source fields are retained.
    """
    records = flatten_mathcamps(input_data)
    if not records:
        return pd.DataFrame()

    output_rows: list[dict[str, Any]] = []

    for source in records:
        row = dict(source)
        identifier = row.get("id")
        standard = row.get("standard")

        parsed_id = parse_question_id(identifier, standard)
        row.update(parsed_id)

        answer_type, answer_type_source = infer_answer_type(
            answer=row.get("answer"),
            id_type_hint=parsed_id.get("answer_type_hint"),
            explicit_answer_type=row.get("answer_type"),
        )
        row["answer_type"] = answer_type
        row["answer_type_source"] = answer_type_source
        row["is_followup"] = parsed_id["question_order"] != 0

        # Follow-up parent heuristic: same ID prefix and sub-ID, with order 0.
        if row["is_followup"]:
            marker = parsed_id.get("answer_type_hint")
            parent_suffix = (
                f"{marker}-" if marker else ""
            ) + f"{parsed_id['question_sub_num_id']}-0"
            row["parent_id"] = f"{parsed_id['standard_full']}-{parent_suffix}"
        else:
            row["parent_id"] = None

        raw_structure = row.get("new symbolic struct")
        if raw_structure is None or (
            isinstance(raw_structure, float) and pd.isna(raw_structure)
        ):
            raw_structure = row.get("symbolic-struct")

        row["symbolic_struct_source"] = raw_structure
        row["parsed_symbolic_struct"] = None
        row["computed_answer_sympy"] = None
        row["computed_answer"] = None
        row["answer_verification_status"] = "not_evaluated"
        row["answer_verification_detail"] = ""

        try:
            parsed = convert_mathcamps_to_json(raw_structure)
            row["parsed_symbolic_struct"] = parsed

            evaluated = evaluate_json_struct(parsed)
            computed = _single_computed_value(evaluated)
            row["computed_answer_sympy"] = str(computed)
            row["computed_answer"] = normalize_sympy_answer(computed, answer_type)

            status, detail = verify_sympy_answer(
                original_answer=row.get("answer"),
                computed_answer=computed,
                answer_type=answer_type,
            )
            row["answer_verification_status"] = status
            row["answer_verification_detail"] = detail

        except Exception as exc:
            row["answer_verification_status"] = "error"
            row["answer_verification_detail"] = (
                f"{type(exc).__name__}: {exc}"
            )

        # Store parsed structure as JSON text for easier SQL insertion/export.
        if isinstance(row["parsed_symbolic_struct"], dict):
            row["parsed_symbolic_struct_json"] = json.dumps(
                row["parsed_symbolic_struct"],
                ensure_ascii=False,
            )
        else:
            row["parsed_symbolic_struct_json"] = None

        output_rows.append(row)

    return pd.DataFrame(output_rows)


def validation_summary(converted_df: pd.DataFrame) -> pd.DataFrame:
    """Return counts of answer-verification outcomes."""
    if converted_df.empty or "answer_verification_status" not in converted_df:
        return pd.DataFrame(columns=["answer_verification_status", "count"])

    return (
        converted_df["answer_verification_status"]
        .value_counts(dropna=False)
        .rename_axis("answer_verification_status")
        .reset_index(name="count")
    )


def export_converted_data(
    converted_df: pd.DataFrame,
    csv_path: str = "mathcamps_converted.csv",
    json_path: str = "mathcamps_converted.json",
) -> None:
    """
    Export the converted data.

    CSV is convenient for staging/import. JSON preserves nested parsed objects
    more naturally; the parsed_symbolic_struct_json column is also included.
    """
    export_df = converted_df.copy()

    # Keep the DataFrame exportable even when source rows contain SymPy objects.
    if "computed_answer_sympy" in export_df:
        export_df["computed_answer_sympy"] = export_df["computed_answer_sympy"].map(
            lambda value: str(value) if value is not None else None
        )
    if "parsed_symbolic_struct" in export_df:
        export_df["parsed_symbolic_struct"] = export_df[
            "parsed_symbolic_struct"
        ].map(
            lambda value: json.dumps(value, ensure_ascii=False)
            if isinstance(value, (dict, list))
            else value
        )

    export_df.to_csv(csv_path, index=False)
    export_df.to_json(json_path, orient="records", indent=2, force_ascii=False)


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Import your sampledata variable or load it from a JSON file:
    #
    # with open("mathcamps_raw.json", "r", encoding="utf-8") as f:
    #     sampledata = json.load(f)
    #
    # converted = convert_mathcamps_to_new(sampledata)
    # print(validation_summary(converted).to_string(index=False))
    # print(converted[[
    #     "id", "answer_type", "is_followup", "parent_id",
    #     "answer", "computed_answer", "answer_verification_status",
    #     "answer_verification_detail",
    # ]].to_string(index=False))
    # export_converted_data(converted)
    #
    # Set sampledata to your loaded nested list before running this file.
    print(
        "MathCAMPS conversion module loaded. Import convert_mathcamps_to_new() "
        "and pass it your nested sampledata list."
    )
