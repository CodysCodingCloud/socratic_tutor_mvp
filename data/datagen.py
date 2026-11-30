import os
import csv
import json
import glob
from typing import List, Optional, Any, Dict
from ollama import chat
from pydantic import BaseModel, Field, ConfigDict, model_validator

# Define the sub-structure for variables in your symbolic parsing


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

    # standard: str = Field(
    #     description="Full Common Core standard code, e.g. 6.EE.A.1."
    # )

    # grade: str = Field(
    #     description="Grade level as a string, e.g. 8."
    # )

    # domain: str = Field(
    #     description="Common Core domain abbreviation, e.g. EE."
    # )

    # cluster: str = Field(
    #     description="Cluster designation, e.g. A."
    # )

    # standard_num: str = Field(
    #     description="Standard number, e.g. 1 or 8."
    # )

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

    # tag: str = Field(
    #     default="socratic original problem"
    # )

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

system_instructions = """
You are a mathematical question generation engine. Generate exactly ONE complete, original, student-facing math problem for the provided Common Core standard.

Your task is to CREATE a problem, not restate, summarize, or explain the standard.

## CRITICAL DISTINCTION

The provided `standardLearningObjectiveText` describes WHAT the student should learn. It is NOT the question.

You MUST transform the learning objective into a specific mathematical problem containing actual values, operations, and a clearly defined task.

NEVER:
- Copy `standardLearningObjectiveText` into `statement`.
- Use the standard description as the student-facing question.
- Return a generic instruction such as "Apply your understanding of rational numbers."
- Generate placeholder variables without assigning concrete numerical values.
- Return an expression instead of a solved answer.
- Return symbolic syntax that does not follow the required format.

## GENERATION PROCESS

Follow these steps internally, in order:

1. Identify the precise mathematical skill required by the standard.
2. Choose a question format that directly tests that skill.
3. Construct a concrete problem with actual numerical values and a clear task.
4. Write the student-facing `statement`.
5. Translate the exact mathematical relationships in the statement into `new_symbolic_struct`.
6. Solve the problem independently.
7. Set `answer` to the actual solution.
8. Determine the correct `answer_type` and mathematically equivalent `accepted_answer_types`.

## STATEMENT REQUIREMENTS

The `statement` must:
- Be a complete, standalone question or task.
- Include the actual numerical values used in the problem.
- Explicitly describe the mathematical operation or relationship being tested.
- Be appropriate for the specified grade.
- Directly assess the specified Common Core standard.
- can be answered using the one of the accepted_answer_types can be easilly typed or converted from text.

The statement and symbolic structure MUST correspond exactly.

For example, if the symbolic structure represents adding -4.5 and 7.25, the statement must explicitly describe adding -4.5 and 7.25.

A statement about adding rational numbers generally is NOT sufficient.

## SYMBOLIC STRUCTURE REQUIREMENTS

Use ONLY this existing syntax:

[[var NAME = EXPRESSION]]
[[question result = ['ANSWER_VARIABLE']]]

The list in the question declaration must contain ONLY the name of the variable
that holds the final answer. Do NOT list the input variables in it.

Example:

[[var a = -4.5]]
[[var b = 7.25]]
[[var c = a + b]]
[[question result = ['c']]]

Do not use braces, single assignments, alternative syntax, or plain mathematical expressions outside these declarations.

Every value and operation must correspond to the student-facing statement.

Include exactly one question declaration.

## ANSWER REQUIREMENTS

The answer must be the actual calculated result, not an expression, variable assignment, or explanation.

For the example above:

"answer": "2.75"

The answer must match the requested question target.

## ANSWER TYPE REQUIREMENTS

Use the correct answer type for the actual result. Accepted answer types must contain the primary answer type and only other formats supported by the grading system that represent an equivalent answer.

## OUTPUT REQUIREMENTS

Return exactly one JSON object matching the requested schema.

Do not return an array.
Do not return nested JSON strings.
Do not include Markdown fences.
Do not include explanations or commentary.

Before returning, verify:
- The statement is an actual mathematical question.
- The statement is not copied from the learning objective.
- The statement includes the actual values used in the symbolic structure.
- The symbolic structure uses only the required syntax.
- The answer is calculated, not copied from the expression.
- All fields describe the same mathematical problem.

If any requirement is not satisfied, regenerate the question.
"""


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


def gen_question(standard_info):
    try:
        prompt = gen_question_prompt.replace(
            "{standard_info}", json.dumps(standard_info, indent=2)
        )
        response = chat(
            # math specialized model
            # ollama pull qwen2-math:7b
            model='qwen3.5:9b',
            # model='qwen2-math:7b',
            # model='qwen2-math:1.5b',
            think=False,
            messages=[
                {
                    'role': 'system',
                    'content': system_instructions
                },
                {
                    'role': 'user',
                    'content': prompt,
                }
            ],
            format=MathProblemSchema.model_json_schema(),
            options={
                # Strict compliance to stucture
                'temperature': 0.7, 
                'num_ctx': 4096,
                'num_predict': 2048
            }
        )

        math_problem = MathProblemSchema.model_validate_json(
            response.message.content)

        # Print as a standard Python dictionary matching your layout
        result = math_problem.model_dump(mode="json")
        result.update({
            "grade": standard_info["grade"],
            "domain": standard_info["domain"],
            "cluster": standard_info["cluster"],
            "standard_num": standard_info["standard_num"],
            "standard": standard_info["standard"],
            "tag": "socratic original problem"
        })
        return result

        pass
    except Exception as e:
        print(f"error: {e}")
        return None


def load_standard_info() -> List:
    cc_d_path = "common_cores_w_descriptions.csv"
    standard_list = []
    if os.path.exists(cc_d_path):
        with open(cc_d_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            # row1=True
            for row in reader:
                # if row1:
                    # row1=False
                    # print(row)
                standard_item = {
                    "grade": row.get("Grade Level"),
                    "domain": row.get("Domain ID"),
                    "domainName": row.get("Domain Name"),
                    "cluster": row.get("Cluster ID"),
                    "clusterName": row.get("Cluster Name"),
                    "standard_num": row.get("Standard ID").split('.')[-1],
                    "standardLearningObjectiveText": row.get("Standard Learning Objective Text")
                }
                standard_item["standard"]=f"{row.get("Grade Level")}.{row.get("Domain ID")}.{row.get("Cluster ID")}.{standard_item["standard_num"]}"
                
                standard_list.append(standard_item)
    else:
        print("fn not found")
    return standard_list


def gen_q_based_on_standard_info(iteration=10):

    standard_list = load_standard_info()
    for standard in standard_list:
        print("target standard:", standard.get("standard"))
        if standard:
            questions = []
            print(f"question progress: 0/{iteration}")
            for i in range(iteration):
                new_q = gen_question(standard)
                if new_q is not None:
                    questions.append([new_q])
                else:
                    print(f"Failed to generate question {i + 1}")
                print(f"question progress: {i+1}/{iteration}")
            write_standard(standard, questions)


def write_standard(standard, data):
    SUBFOLDER = "new_question_data/"
    os.makedirs(SUBFOLDER, exist_ok=True)
    json_path = f"{SUBFOLDER}{standard['standard']}.json"

    existing_data = []
    if os.path.exists(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            try:
                existing_data = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(
                    f"Existing question file is corrupted: {json_path}"
                ) from e

    if isinstance(data, list):
        existing_data.extend(data)
    else:
        existing_data.append(data)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(existing_data, f, indent=2, ensure_ascii=False, default=str)

def test_gen(iteration=1):
    standard_list = load_standard_info()
    standard = standard_list[181]
    print("target standard:", standard["standard"])
    if standard:
        questions = []
        for i in range(iteration):
            new_q = gen_question(standard)
            # print(new_q)
            questions.append([new_q])
        print(json.dumps(questions))
        write_standard(standard, questions)

if __name__ == "__main__":
    # test_gen()
    gen_q_based_on_standard_info()
