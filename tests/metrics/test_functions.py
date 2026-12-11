"""The functions a value expression may call (slice E3 added them to the lake's compiler) and the SQL they give."""
from __future__ import annotations

import pytest

from msu_alpha.lake import bindings as B


def test_a_call_is_parsed_with_its_arguments_and_a_wrong_count_is_refused():
    assert B.parse_value("sqrt(a - 1)") == ("fn:sqrt", ("-", ("comp", "a"), ("num", "1")))
    assert B.parse_value("div0(a, b + 1)") == ("fn:div0", ("comp", "a"), ("+", ("comp", "b"), ("num", "1")))
    assert B.parse_value("pow(a, $x) / 2")[1] == ("fn:pow", ("comp", "a"), ("param", "x"))
    for bad in ("sqrt(a, b)", "div0(a)", "sqrt(a"):
        with pytest.raises(B.BindingError):
            B.parse_value(bad)
    assert B.parse_value("sqrt") == ("comp", "sqrt")                 # a name without a bracket is a component


@pytest.mark.parametrize("expr, row, want", [
    ("sqrt(a)", (9.0, 0.0), 3.0), ("sqrt(a)", (-1.0, 0.0), None), ("ln(a)", (0.0, 0.0), None), ("exp(a)", (0.0, 0.0), 1.0),
    ("div0(a, b)", (3.0, 0.0), 0.0), ("div0(a, b)", (3.0, 2.0), 1.5), ("a / b", (3.0, 0.0), None), ("pow(a, 2)", (3.0, 0.0), 9.0),
    ("pow(a, 2)", (0.0, 0.0), None), ("abs(a - b)", (1.0, 4.0), 3.0), ("max2(a, b)", (1.0, 4.0), 4.0), ("(1 - div0(a, b)) * (1 - div0(a, b))", (1.0, 2.0), 0.25),
])
def test_a_function_is_total_where_it_is_not_defined_the_value_is_null_never_an_engine_error(expr, row, want):
    duckdb = pytest.importorskip("duckdb")
    sql = B.Compiler({}, views=[])._expr_sql(B.parse_value(expr)).replace("c_a", "?").replace("c_b", "?")
    args = []
    for tok in B.Compiler({}, views=[])._expr_sql(B.parse_value(expr)).replace("c_a", "\0a").replace("c_b", "\0b").split("\0")[1:]:
        args.append(row[0] if tok[0] == "a" else row[1])
    got = duckdb.connect(":memory:").execute(f"SELECT {sql}", args).fetchone()[0]
    assert got == want if want is None else got == pytest.approx(want)
