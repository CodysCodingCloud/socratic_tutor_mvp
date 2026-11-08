import os
import csv
import json
import glob
from typing import List, Optional, Any, Dict
from ollama import chat
from pydantic import BaseModel, Field, ConfigDict

# Define the sub-structure for variables in your symbolic parsing


class VariableDef(BaseModel):
    name: str
    expression: str

# Define the sub-structure for the question configuration


class QuestionConfig(BaseModel):
    target: str
    depends_on: List[str]

# Define the nested parsed symbolic structure mapping


class ParsedSymbolicStruct(BaseModel):
    variables: List[VariableDef]
    equations: List[Any] = Field(default_factory=list)
    question: QuestionConfig

# Core blueprint matching your required schema format


class MathProblemSchema(BaseModel):
    # id: str = Field(
    # description="Unique question identifier, e.g., '6.EE.A.1-0-0'")
    standard: str = Field(description="CCSS Standard code, e.g., '6.EE.A.1'")
    grade: str = Field(description="Grade level as a string",
                       json_schema_extra={"example": "8"})
    domain: str = Field(description="Standard domain abbreviation, e.g., 'EE'")
    cluster: str = Field(description="Cluster designation, e.g., 'A'")
    standard_num: str = Field(description="The final standard number string")
    statement: str = Field(
        description="The actual math question text presented to students")
    new_symbolic_struct: str = Field(
        # alias="new symbolic struct", # Handles spaces in JSON keys seamlessly
        description="The multi-line string notation showing Python variable execution syntax",
        json_schema_extra={"examples": ["[[var a = 5 ** 4]]\n[[question result = ['a']]]",
                                        "[[var 37 = (40 * s) - (91 * q)]]\n[[var 121 = (30 * s) + (12 * q)]]\n[[question x = ['q', 's']]]",
                                        "[[var w = 22/3 * 22/19]]\n[[var x = w * 23/17]]\n[[question y = ['x']]]"]}
    )
    answer: str = Field(
        description="The string representation of the final correct answer")
    tag: str = Field(default="socratic original problem")
    # answer_type_hint: Optional[str] = Field(default=None)
    answer_type: str = Field(
        description="The data type of the answer, e.g., 'integer', 'float', 'fraction'")
    # answer_type_source: str = Field(default="inferred")
    # is_followup: bool = Field(default=False)
    # parent_id: Optional[str] = Field(default=None)
    # parsed_symbolic_struct: ParsedSymbolicStruct
    # parsed_symbolic_struct_json: str = Field(description="The exact JSON string serialized version of parsed_symbolic_struct")
    accepted_answer_types: List[str] = Field(
        description="List of valid string data types accepted for grading")

    # This config ensures Pydantic can output using 'new symbolic struct' with spaces if requested
    model_config = ConfigDict(
        populate_by_name=True)


system_instructions = """
You are a strict math problem generation engine. You must output data that perfectly connects the question 'statement', the tracking fields, and the execution code fields.

Observe how the fields mirror each other completely:
    {
        "grade": "8",
        "domain": "EE",
        "cluster": "C",
        "standard_num": "8",
        "standard": "8.EE.C.8",
        "symbolic-struct": "[[var 37 = ((40 * s) - (91 * q))]]\n[[var 121 = ((30 * s) + (12 * q))]]\n[[question y = ['q', 's']]]",
        "statement": "Let's find the values of variables q and s by solving the following system of equations:\n\n1. (40 * s) - (91 * q) = 37\n2. (30 * s) + (12 * q) = 121",
        "new symbolic struct": "[[var 37 = (40 * s) - (91 * q)]]\n[[var 121 = (30 * s) + (12 * q)]]\n[[question x = ['q', 's']]]",
        "answer": "{q: 373/321, s: 2291/642}",
    }
"""

gen_question_prompt = """
Generate a math problem for the Common Core State Standard for the following grade, domain, and cluster {standard_info}
"""


def gen_question(standard_info):
    response = chat(
        # math specialized model
        # model='qwen2-math:7b',
        model='qwen2-math:1.5b',
        messages=[
            {
                'role': 'system',
                'content': system_instructions
            },
            {
                'role': 'user',
                'content': gen_question_prompt.format(standard_info=standard_info),
            }
        ],
        format=MathProblemSchema.model_json_schema(),
        options={
            # Strict compliance to stucture
            'temperature': 0.0
        }
    )

    math_problem = MathProblemSchema.model_validate_json(
        response.message.content)

    # Print as a standard Python dictionary matching your layout
    problem = math_problem.model_dump(by_alias=True, mode="json")
    return problem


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


def gen_q_based_on_standard_info():

    standard_list = load_standard_info()
    # for standard in standard_info:
    # pass
    # print(standard_list)
    standard = standard_list[180]
    print("target standard:", standard)
    if standard:
        new_q = gen_question(standard)
        print(new_q)
if __name__ == "__main__":
    gen_q_based_on_standard_info()
