from __future__ import annotations

import json
import re
import os
from typing import Any, Iterable
import glob
import traceback
import pandas as pd
import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    parse_expr,
    rationalize,
    standard_transformations,
)
from mathcamps_converter import (
    convert_mathcamps_to_new,
    validation_summary,
    export_converted_data,
)
sp.core.cache.clear_cache()
TRANSFORMATIONS = standard_transformations + (convert_xor, rationalize)
ANSWER_TYPES = {"integer", "decimal", "fraction", "string", "unknown"}
TYPE_MARKERS = {"integer", "decimal", "fraction", "string"}

# DATA
file_6a1 = "./mathcamps_data/6.EE.A.1.json"
main_df = pd.read_json(file_6a1)

def covnert_evaluate_and_save(file,type="json"):
    # main_df = pd.read_json(f"{file}.{type}")
    fn = f"{file}.{type}"
    with open(fn, "r") as f:
        data = json.load(f)
        # print(f"converting {file}")
        converted = convert_mathcamps_to_new(data)
        # print(f"validating {file}")

        validation_sum = validation_summary(converted)
        # print(converted["answer_verification_status"].value_counts())
        export_converted_data(converted, json_path= f"{file}.conv.{type}")
        export_converted_data(validation_sum, json_path= f"{file}.validation.{type}")

def normalize_data(fn):
    try:
        questions_array=None
        full_fn= f"{fn}.json"
        with open(full_fn, "r", encoding="utf-8") as f:
            questions_array = json.load(f)
            for i, q_set in enumerate(questions_array):
                for j, item in enumerate(q_set):
                    # print("item:",item,q_set)
                    standard_prefix = os.path.splitext(os.path.basename(full_fn))[0]
                    item["id"] = f"{standard_prefix}-{i+300}-{j}"
        if questions_array:
            with open(full_fn,'w',encoding='utf-8') as f:
                json.dump(questions_array,f,indent=2,ensure_ascii=False,default=str)
    except Exception as e:
        print(f"Error: {e}")
        traceback.print_exc()
        raise Exception

def iterate_files():
    base_data_fldr="mathcamps_data"
    files = ["6.EE.A.1","6.NS.B.3","7.NS.A.2","8.EE.A.2",
    "6.EE.B.7","7.NS.A.1-decimal","7.NS.A.3-decimal","8.EE.C.7",
    "6.NS.B.2","7.NS.A.1-fraction","7.NS.A.3-fraction","8.EE.C.8"]
    for fn in files:
        fn_p=os.path.join(base_data_fldr,fn)
        covnert_evaluate_and_save(fn_p)

def iterate_new_files():
    json_glob_pattern_new ="./new_question_data/*.json"
    # Skip the output files of this script, so that it can run more than once.
    json_files = sorted(
        f for f in glob.glob(json_glob_pattern_new)
        if not f.endswith((".conv.json", ".validation.json"))
    )
    for fn in json_files:
        fn_p=fn[:-5]
        print(fn_p)
        normalize_data(fn_p)
        covnert_evaluate_and_save(fn_p)


if __name__ == "__main__":
    try:
        print("running")
        # iterate_files()
        iterate_new_files()
    except Exception as e:
        print(e)
        traceback.print_exc()