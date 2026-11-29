"""MathCAMPS converter v2: exact arithmetic, equations, systems, precision metadata.

Install: pip install pandas sympy
Usage: python mathcamps_converter_v2.py input.json --out-prefix mathcamps_v2
Input must be trusted: SymPy's parse_expr is not a sandbox.
"""
from __future__ import annotations
import argparse
import ast
import json
import math
import re
import traceback
from decimal import Decimal
from typing import Any
import pandas as pd
import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, convert_xor

TRANSFORMATIONS = standard_transformations + (convert_xor,)
IDENT = re.compile(r'^[A-Za-z_]\w*$')
NUMBER = re.compile(r'(?<![\w.])(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?')
ANSWERS = {'integer','decimal','fraction','string','unknown'}


def flatten_mathcamps(data):
    if isinstance(data, pd.DataFrame): return data.to_dict(orient='records')
    if isinstance(data, dict): return [data]
    if not isinstance(data, (list,tuple)): raise TypeError('Expected records or nested lists')
    out=[]
    for item in data: out.extend(flatten_mathcamps(item)) if item is not None else None
    return out


def parse_question_id(identifier, standard=None):
    identifier=str(identifier).strip()
    if standard and identifier.startswith(str(standard)+'-'):
        prefix=str(standard); suffix=identifier[len(prefix)+1:]
    else:
        bits=identifier.rsplit('-',2)
        if len(bits)!=3: raise ValueError(f'Invalid id: {identifier}')
        prefix=bits[0];suffix='-'.join(bits[1:])
    m=re.fullmatch(r'(?:(integer|decimal|fraction|string)-)?(\d+)-(\d+)',suffix,re.I)
    if not m: raise ValueError(f'Invalid id suffix: {identifier}')
    parts=prefix.split('.')
    if len(parts)<4: raise ValueError(f'Invalid standard: {prefix}')
    return dict(grade=parts[0],domain=parts[1],cluster=parts[2],standard_num='.'.join(parts[3:]),
                standard_full=prefix,question_sub_num_id=int(m[2]),question_order=int(m[3]),
                answer_type_hint=m[1].lower() if m[1] else None)


def infer_answer_type(answer, id_type_hint=None, explicit_answer_type=None):
    if explicit_answer_type is not None and str(explicit_answer_type).strip().lower() in ANSWERS:
        return str(explicit_answer_type).strip().lower(),'explicit'
    if id_type_hint in ANSWERS and id_type_hint != 'unknown': return id_type_hint,'id_suffix'
    if answer is None: return 'unknown','inferred'
    s=str(answer).strip()
    if re.fullmatch(r'[+-]?\d+/\d+',s): return 'fraction','inferred'
    if re.fullmatch(r'[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?',s): return 'decimal','inferred'
    if re.fullmatch(r'[+-]?\d+',s): return 'integer','inferred'
    return 'string','inferred'




import re
import ast

IDENT = re.compile(r"[A-Za-z_]\w*")

def convert_mathcamps_to_json(raw_struct_str):
    if not isinstance(raw_struct_str, str) or not raw_struct_str.strip():
        raise ValueError("Empty symbolic structure")

    variables = []
    equations = []
    question = None

    # Extract directives. The lookahead prevents consuming
    # closing brackets belonging to the directive itself.
    pattern = re.compile(
        r"\[\[\s*(var|question)\s+(.*?)\]\](?=\s|$|\[\[)",
        re.S | re.I
    )

    directives = []
    last_end = 0

    for m in pattern.finditer(raw_struct_str):
        unexpected = raw_struct_str[last_end:m.start()]

        if unexpected.strip():
            raise ValueError(
                f"Unexpected text before directive: {repr(unexpected)}"
            )

        directives.append((m.group(1).lower(), m.group(2).strip()))
        last_end = m.end()

    trailing = raw_struct_str[last_end:]

    if trailing.strip():
        raise ValueError(
            f"Unexpected trailing text: {repr(trailing)}"
        )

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
                variables.append({
                    "name": lhs,
                    "expression": rhs
                })
            else:
                equations.append({
                    "lhs": lhs,
                    "rhs": rhs
                })

        elif kind == "question":

            # Format 1:
            # [[question target = expression = ['h']]]
            extended = re.fullmatch(
                r"([A-Za-z_]\w*)\s*=\s*(.*?)\s*=\s*(\[.*\])",
                body,
                re.S
            )

            if extended:
                target = extended.group(1)
                expression = extended.group(2).strip()
                deps_str = extended.group(3)

                if expression:
                    equations.append({
                        "lhs": target,
                        "rhs": expression
                    })

                try:
                    deps = ast.literal_eval(deps_str)
                except (ValueError, SyntaxError) as e:
                    raise ValueError(f"Invalid question dependencies: {deps_str}") from e

            else:
                # Format 2:
                # [[question target = ['attr1', 'attr2']]]
                standard = re.fullmatch(
                    r"([A-Za-z_]\w*)\s*=\s*(\[.*\])",
                    body,
                    re.S
                )

                if standard:
                    target = standard.group(1)
                    deps_str = standard.group(2)

                    try:
                        deps = ast.literal_eval(deps_str)
                    except (ValueError, SyntaxError) as e:
                        raise ValueError(f"Invalid question dependencies: {deps_str}") from e

                else:
                    # Format 3:
                    # [[question target = attr1]]
                    simple = re.fullmatch(
                        r"([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)",
                        body
                    )

                    if not simple:
                        raise ValueError(f"Invalid question: {body}")

                    target = simple.group(1)
                    deps = [simple.group(2)]

            if not isinstance(deps, list) or not all(
                isinstance(x, str) for x in deps
            ):
                raise ValueError("Question dependencies must be a list of strings")

            if question is not None:
                raise ValueError("Multiple question directives found")

            question = {
                "target": target,
                "depends_on": deps
            }
    if question is None:
        raise ValueError("Missing question directive")

    return {
        "variables": variables,
        "equations": equations,
        "question": question
    }


def _clean_decimal_token(token, max_sig=12):
    """Remove obvious binary-float tails, only if extremely close to short decimal.
    Does not truncate genuine high-precision inputs with no identifiable tail.
    """
    digits=len(re.sub('[^0-9]','',token.split('e')[0].split('E')[0]).lstrip('0'))
    if digits<14: return token,False
    original=Decimal(token)
    for places in range(4,max_sig+1):
        rounded=round(original, places)
        if rounded!=original and abs(rounded-original) <= Decimal('2e-14')*max(abs(original),Decimal(1)):
            return format(rounded,'f'),True
    return token,False


def _exactify(expr, cleanup=True):
    changes=[]
    def repl(m):
        token=m.group(0)
        revised,changed=_clean_decimal_token(token) if cleanup else (token,False)
        if changed: changes.append({'original':token,'normalized':revised})
        return f'Rational("{revised}")'
    return NUMBER.sub(repl,expr),changes


def _parse(expr,env=None,cleanup=True):
    formatted,changes=_exactify(str(expr),cleanup)
    local={'Rational':sp.Rational,'sqrt':sp.sqrt,'Abs':sp.Abs,'pi':sp.pi,'E':sp.E}
    if env: local.update(env)
    value=parse_expr(formatted,local_dict=local,transformations=TRANSFORMATIONS,evaluate=True)
    return value,changes


def _serialize_scalar(x):
    x=sp.simplify(x)
    return str(x) if x.is_Rational is not True else (str(x.p) if x.q==1 else f'{x.p}/{x.q}')

# count=5
def evaluate_json_struct(data, *, return_metadata=False, positive_only=False , is_real=False):
    if isinstance(data,str): data=json.loads(data)
    env={}; equations=[]; normalization=[]
    variables=data.get('variables',[]); deps=data['question']['depends_on']; target=data['question']['target']
    # Identify unknowns from question expressions, excluding assigned values.
    assignments=[]
    for v in variables:
        name=v['name']; expr=v['expression']
        value,changes=_parse(expr,env); normalization.extend(changes)
        if value.free_symbols: equations.append(sp.Eq(sp.Symbol(name),value,evaluate=False))
        else:
            env[name]=sp.simplify(value)
        assignments.append(name)
    for eq in data.get('equations',[]):
        lhs,ch1=_parse(eq['lhs'],env); rhs,ch2=_parse(eq['rhs'],env)
        normalization.extend(ch1+ch2)
        equations.append(sp.Eq(lhs,rhs,evaluate=False))
    # An assigned name that occurs on the right can be an unknown in an equation.
    # For legacy equations encoded as [[var 16 = ...]], parsing already made an equation.
    if equations:
        query_symbols=[]
        for d in deps:
            expr,_=_parse(d,env)
            query_symbols.extend(sorted(expr.free_symbols,key=str))
        unknowns=list(dict.fromkeys(query_symbols))
        if not unknowns: raise ValueError('Equation question has no unknown symbols')
        # global count
        # if count>0:
        #     print(data, '\n\n')
        #     count = count-1
        if is_real:
            symbol_mapping = {
                sym: sp.Symbol(sym.name, real=True) 
                for sym in unknowns
            }
            equations = [eq.subs(symbol_mapping) for eq in equations]
            unknowns = [symbol_mapping[sym] for sym in unknowns]
            # print("real")
        solutions=sp.solve(equations,unknowns,dict=True)
        if not solutions: raise ValueError('No solution to equation(s)')
        if positive_only:
            solutions=[s for s in solutions if all(sp.ask(sp.Q.positive(s.get(u))) is True for u in unknowns)]
        if len(solutions)!=1 or any(u not in solutions[0] for u in unknowns):
            raise ValueError(f'Ambiguous solutions: {solutions}; add constraints to select one')
        solution=solutions[0]
        values={d:sp.simplify(_parse(d,{**env,**{str(k):v for k,v in solution.items()}})[0]) for d in deps}
    else:
        values={}
        for d in deps:
            val,changes=_parse(d,env); normalization.extend(changes)
            if val.free_symbols: raise ValueError(f'Unresolved symbols: {val.free_symbols}')
            values[d]=sp.simplify(val)
    result=values[deps[0]] if len(deps)==1 else values
    output={target:result}
    return (output,{'normalized_decimal_literals':normalization,'equation_count':len(equations)}) if return_metadata else output


def _as_mapping(text):
    try:
        node=ast.parse(str(text).strip(),mode='eval').body
        if not isinstance(node,ast.Dict): return None
        out={}
        for key,value in zip(node.keys,node.values):
            if isinstance(key,ast.Name): name=key.id
            elif isinstance(key,ast.Constant): name=str(key.value)
            else: return None
            out[name]=sp.sympify(ast.unparse(value),rational=True)
        return out
    except (SyntaxError,ValueError,TypeError,SympifyError): return None

# Alias for compatibility with environments that do not expose SympifyError at module scope.
SympifyError=sp.SympifyError


def _sig_decimal(x,sig):
    if sp.simplify(x)==0: return '0'
    d=Decimal(str(sp.N(x,max(30,sig+10))))
    power=d.adjusted()-sig+1
    quant=Decimal(1).scaleb(power)
    return format(d.quantize(quant).normalize(),'f')


def _decimal_tolerance(expected, sig):
    magnitude=abs(float(expected))
    power=math.floor(math.log10(magnitude)) if magnitude else 0
    return sp.Rational(1,2)*sp.Pow(10,power-sig+1)


def _verify(source,computed,answer_type, sig, allowed):
    if source is None or str(source).strip()=='': return 'not_evaluated','Missing source answer','missing'
    if isinstance(computed,dict):
        expected=_as_mapping(source)
        if expected is None: return 'not_evaluated','Source answer is not a readable variable-value mapping','unparsed_mapping'
        if set(expected)!=set(computed): return 'fail','Solution variables differ','exact'
        good=all(sp.simplify(expected[k]-computed[k])==0 for k in expected)
        return ('pass' if good else 'fail'),f'System comparison: expected {expected}; computed {computed}','exact'
    if answer_type=='string': return 'not_evaluated','Non-numeric string answer','unparsed_string'
    try: expected=_parse(str(source),cleanup=False)[0]
    except Exception as exc: return 'error',f'Answer parse failed: {exc}','error'
    if expected.free_symbols: return 'not_evaluated','Non-numeric expected answer','symbolic'
    diff=sp.simplify(expected-computed)
    if diff==0: return 'pass','Exact mathematical equality','exact'
    # Exact fractional evaluation permitted regardless of declared decimal output.
    if answer_type=='decimal' and 'fraction' in allowed and '/' in str(source):
        return 'fail',f'Fractions are permitted but {expected} != {computed}','exact_fraction'
    if answer_type=='decimal':
        # Compare to the precision of the provided decimal, capped at configured max.
        supplied=len(re.sub('[^0-9]','',str(source).split('.')[1].split('e')[0].split('E')[0]).rstrip('0')) if '.' in str(source) else sig
        effective=min(sig,max(1,supplied))
        tol=_decimal_tolerance(expected,effective)
        if abs(diff)<=tol:
            return 'pass',f'Decimal agrees within {effective} significant digits; absolute difference {abs(diff)}','decimal_precision'
        return 'fail',f'Decimal mismatch: source {expected}, computed {computed}, difference {abs(diff)} > tolerance {tol}','decimal_precision'
    return 'fail',f'Exact mismatch: source {expected}, computed {computed}','exact'


def _accepted_types(row, inferred):
    allowed=row.get('accepted_answer_types')
    if isinstance(allowed,str):
        try: allowed=json.loads(allowed)
        except json.JSONDecodeError: allowed=[x.strip() for x in allowed.split(',')]
    if not allowed or not isinstance(allowed,list): allowed=[inferred]
    if row.get('allow_fraction_answer') is True and 'fraction' not in allowed: allowed.append('fraction')
    return allowed


def convert_mathcamps_to_new(input_data, *, max_significant_digits=6, positive_roots_for_context=True):
    try:
        print("convert_mathcamps_to_new")
        if not isinstance(max_significant_digits,int) or max_significant_digits<1: raise ValueError('max_significant_digits must be a positive integer')
        rows=[]
        for source in flatten_mathcamps(input_data):
            # print("flattened")
            row=dict(source)
            row.update(parse_question_id(row['id'],row.get('standard')))
            kind,origin=infer_answer_type(row.get('answer'),row['answer_type_hint'],row.get('answer_type'))
            row.update(answer_type=kind,answer_type_source=origin)
            row['is_followup']=row['question_order']!=0
            marker=f"{row['answer_type_hint']}-" if row['answer_type_hint'] else ''
            row['parent_id']=(f"{row['standard_full']}-{marker}{row['question_sub_num_id']}-0" if row['is_followup'] else None)
            raw=row.get('new symbolic struct',row.get('new_symbolic_struct')) or row.get('symbolic-struct')
            row.update(symbolic_struct_source=raw,parsed_symbolic_struct=None,parsed_symbolic_struct_json=None,
                    computed_answer_sympy=None,computed_answer=None,computed_answer_fraction=None,
                    answer_verification_status='not_evaluated',answer_verification_detail='',
                    answer_verification_method=None,decimal_precision_applied=False,
                    max_significant_digits=max_significant_digits if kind=='decimal' else None,
                    normalized_decimal_literals=[],equation_count=0)
            allowed=_accepted_types(row,kind); row['accepted_answer_types']=allowed
            try:
                parsed=convert_mathcamps_to_json(raw)
                row['parsed_symbolic_struct']=parsed
                row['parsed_symbolic_struct_json']=json.dumps(parsed,ensure_ascii=False)
                # Only use contextual positivity for roots where the statement explicitly indicates a length.
                positive=positive_roots_for_context and bool(re.search(r'\b(length|side|distance|width|height)\b',str(row.get('statement','')),re.I))
                # check if real
                is_real = row.get('accepted_answer_types') in [["integer"], ["number"], "integer", "number"]
                evaluated,metadata=evaluate_json_struct(parsed,return_metadata=True,positive_only=positive,is_real=is_real)
                row.update(metadata)
                computed=next(iter(evaluated.values()))
                if isinstance(computed,dict):
                    row['computed_answer_sympy']=str(computed)
                    row['computed_answer']=str({k:_serialize_scalar(v) for k,v in computed.items()})
                else:
                    row['computed_answer_sympy']=_serialize_scalar(computed)
                    row['computed_answer_fraction']=_serialize_scalar(computed) if computed.is_Rational else None
                    if kind=='decimal':
                        if 'fraction' in allowed and row.get('prefer_exact_fraction') is True and computed.is_Rational:
                            row['computed_answer']=_serialize_scalar(computed)
                        else:
                            row['computed_answer']=_sig_decimal(computed,max_significant_digits)
                            row['decimal_precision_applied']=True
                    else:
                        row['computed_answer']=_serialize_scalar(computed)
                status,detail,method=_verify(row.get('answer'),computed,kind,max_significant_digits,allowed)
                row.update(answer_verification_status=status,answer_verification_detail=detail,answer_verification_method=method)
            except Exception as exc:
                print(exc)
                traceback.print_exc()
                row.update(answer_verification_status='error',answer_verification_detail=f'{type(exc).__name__}: {exc}')
            rows.append(row)
        return pd.DataFrame(rows)

    except Exception as e:
        print(e)
        traceback.print_exc()
        raise Exception


def validation_summary(df):
    return df['answer_verification_status'].value_counts().rename_axis('answer_verification_status').reset_index(name='count')


def export_converted_data(df,csv_path='mathcamps_converted.csv',json_path='mathcamps_converted.json'):
    out=df.copy()
    for col in out.columns:
        out[col]=out[col].map(lambda x:json.dumps(x,ensure_ascii=False) if isinstance(x,(dict,list)) else x)
    out.to_csv(csv_path,index=False)
    with open(json_path,'w',encoding='utf-8') as f:
        json.dump([{k:(None if (v is None or (isinstance(v,float) and pd.isna(v))) else v) for k,v in record.items()} for record in df.to_dict(orient='records')],f,indent=2,ensure_ascii=False,default=str)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('input_json')
    ap.add_argument('--out-prefix',default='mathcamps_converted_v2')
    ap.add_argument('--max-significant-digits',type=int,default=6)
    args=ap.parse_args()
    with open(args.input_json,encoding='utf-8') as f: data=json.load(f)
    result=convert_mathcamps_to_new(data,max_significant_digits=args.max_significant_digits)
    export_converted_data(result,args.out_prefix+'.csv',args.out_prefix+'.json')
    print(validation_summary(result).to_string(index=False))