import os
import csv
import json
import glob
from typing import List, Optional, Any, Dict
# from ollama import chat
from pydantic import BaseModel, Field, ConfigDict, model_validator

gen_question_prompt = """
Generate exactly ONE original mathematics question for the following
Common Core State Standard.

STANDARD INFORMATION:
{standard_info}

GENERATION REQUIREMENTS:

1. Identify the exact mathematical skill being assessed.
2. Determine an appropriate question format for that skill.
3. Generate a question as a statement that directly assesses the standard appropriate for a child of that grade.
4. Ensure the question can be completely represented using the existing symbolic-struct syntax.
5. Ensure both symbolic representations are compatible with the existing mathematical validator.
6. Independently solve the question.
7. Verify that the statement, symbolic structures, and answer are mathematically consistent.

IMPORTANT:

Do not force an algebraic question when a numerical, geometric,
statistical, or other question format is more appropriate.

However, the mathematical relationships must be expressible using
the supported [[var]] and [[question]] syntax.

Do not invent new symbolic syntax.

Return only the required JSON object.
"""

class VariableDef(BaseModel):
    name: str = Field(
        description="Identifier on the left side of a [[var]] declaration."
    )
    expression: str = Field(
        description="Mathematical expression assigned to the variable. "
                    "May reference other variables or unknowns."
    )


class QuestionConfig(BaseModel):
    target: str = Field(
        description="Output identifier used by the [[question]] declaration."
    )
    depends_on: List[str] = Field(
        description="Variables or unknowns required to determine the requested answer."
    )


class ParsedSymbolicStruct(BaseModel):
    variables: List[VariableDef] = Field(
        default_factory=list
    )
    equations: List[Any] = Field(
        default_factory=list,
        description="Equations extracted by the existing symbolic parser."
    )
    question: QuestionConfig


class MathProblemSchema(BaseModel):

    statement: str = Field(
        description="Complete student-facing mathematical question."
    )

    new_symbolic_struct: str = Field(
        # alias="new symbolic struct",
        description=(
            "The complete multiline mathematical representation "
            "using only supported [[var]] and [[question]] syntax. "
            "Must correspond exactly to the student-facing statement."
        ),
        json_schema_extra={
            "examples": [
                "[[var a = 5 ** 4]]\n[[question result = ['a']]]",
                "[[var 37 = (40 * s) - (91 * q)]]\n"
                "[[var 121 = (30 * s) + (12 * q)]]\n"
                "[[question x = ['q', 's']] ]",
                "[[var w = 22/3 * 22/19]]\n"
                "[[var x = w * 23/17]]\n"
                "[[question y = ['x']]]"
            ]
        }
    )

    answer: str = Field(
        description=(
            "String representation of the mathematically correct "
            "final answer, compatible with the existing answer validator."
        )
    )


    answer_type: str = Field(
        description=(
            "Canonical answer type, e.g. integer, float, fraction, "
            "decimal, string, or equation."
        )
    )

    accepted_answer_types: List[str] = Field(
        description=(
            "All answer formats that the grading system should accept. "
            "Must include answer_type."
        )
    )

    @model_validator(mode="after")
    def ensure_answer_type_is_accepted(self):
        if self.answer_type not in self.accepted_answer_types:
            self.accepted_answer_types.append(self.answer_type)

        return self

    model_config = ConfigDict(
        populate_by_name=True,
        extra="forbid"
    )

