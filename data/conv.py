from __future__ import annotations

import json
import re
import os
from typing import Any, Iterable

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
        converted = convert_mathcamps_to_new(data)

        validation_sum = validation_summary(converted)
        print(converted["answer_verification_status"].value_counts())
        export_converted_data(converted, json_path= f"{file}.conv.{type}")
        export_converted_data(validation_sum, json_path= f"{file}.validation.{type}")

base_data_fldr="mathcamps_data"
files = ["6.EE.A.1","6.NS.B.3","7.NS.A.2","8.EE.A.2",
"6.EE.B.7","7.NS.A.1-decimal","7.NS.A.3-decimal","8.EE.C.7",
"6.NS.B.2","7.NS.A.1-fraction","7.NS.A.3-fraction","8.EE.C.8"]
for fn in files:
    fn_p=os.path.join(base_data_fldr,fn)
    covnert_evaluate_and_save(fn_p)