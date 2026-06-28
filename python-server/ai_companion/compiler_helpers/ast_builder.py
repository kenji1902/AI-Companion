"""
Higher-level AST builder API for the Pipeline Compiler.

Eliminates the 10-20 lines of raw ast.* construction per line of generated code.
All emitters should use these helpers instead of direct ast.* calls.

Usage:
    from .compiler_helpers.ast_builder import (
        assign, call, subsc, dict_lit, if_not_in,
        getattr_chain, safe_get, list_lit, tuple_lit,
        name, constant, compare, if_stmt, function_def,
        with_stmt, try_stmt, aug_assign, bin_op,
    )
"""

import ast


# ── Primitive builders ──

def name(id_: str, ctx: str = "load") -> ast.Name:
    """Create an ast.Name node. ctx: 'load' | 'store' | 'del'."""
    ctx_map = {"load": ast.Load(), "store": ast.Store(), "del": ast.Del()}
    return ast.Name(id=id_, ctx=ctx_map.get(ctx, ast.Load()))


def constant(value) -> ast.Constant:
    """Create an ast.Constant node."""
    return ast.Constant(value=value)


def attribute(value, attr: str, ctx: str = "load") -> ast.Attribute:
    """Create an ast.Attribute node, e.g. obj.attr."""
    ctx_map = {"load": ast.Load(), "store": ast.Store(), "del": ast.Del()}
    return ast.Attribute(
        value=value if isinstance(value, ast.AST) else name(value),
        attr=attr,
        ctx=ctx_map.get(ctx, ast.Load()),
    )


# ── Expression builders ──

def call(func, *args, **kwargs) -> ast.Call:
    """Create an ast.Call node.
    
    Args:
        func: Function name (str) or ast.AST node
        *args: Positional arguments (each can be str or ast.AST)
        **kwargs: Keyword arguments as {str: value}
    """
    func_node = func if isinstance(func, ast.AST) else name(func)
    arg_nodes = []
    for a in args:
        arg_nodes.append(a if isinstance(a, ast.AST) else constant(a))
    keyword_nodes = []
    for k, v in kwargs.items():
        keyword_nodes.append(ast.keyword(
            arg=k,
            value=v if isinstance(v, ast.AST) else constant(v),
        ))
    return ast.Call(
        func=func_node,
        args=arg_nodes,
        keywords=keyword_nodes,
    )


def assign(targets, value, unpack=False) -> ast.Assign:
    """Create an ast.Assign node.
    
    Args:
        targets: Variable name(s) — str, ast.AST, or list of str/ast.AST
        value: Value expression (str or ast.AST)
        unpack: When True and targets is a list, emit tuple unpacking:
                (a, b, c) = expr  instead of  a = b = c = expr
    """
    if isinstance(targets, str):
        target_nodes = [name(targets, "store")]
    elif isinstance(targets, list):
        if unpack and len(targets) > 1:
            # Tuple unpacking: (a, b, c) = expr
            elts = [t if isinstance(t, ast.AST) else name(t, "store") for t in targets]
            target_nodes = [ast.Tuple(elts=elts, ctx=ast.Store())]
        else:
            target_nodes = []
            for t in targets:
                target_nodes.append(t if isinstance(t, ast.AST) else name(t, "store"))
    elif isinstance(targets, ast.AST):
        target_nodes = [targets]
    else:
        target_nodes = [name(str(targets), "store")]
    val_node = value if isinstance(value, ast.AST) else constant(value)
    return ast.Assign(targets=target_nodes, value=val_node)


def subsc(obj, key) -> ast.Subscript:
    """Create an ast.Subscript node, e.g. obj[key].
    
    Args:
        obj: Container expression (str or ast.AST)
        key: Index/key expression (str or ast.AST)
    """
    obj_node = obj if isinstance(obj, ast.AST) else name(obj)
    key_node = key if isinstance(key, ast.AST) else constant(key)
    return ast.Subscript(value=obj_node, slice=key_node, ctx=ast.Load())


def subsc_store(obj, key) -> ast.Subscript:
    """Create an ast.Subscript node in store context, e.g. obj[key] = value."""
    obj_node = obj if isinstance(obj, ast.AST) else name(obj)
    key_node = key if isinstance(key, ast.AST) else constant(key)
    return ast.Subscript(value=obj_node, slice=key_node, ctx=ast.Store())


def dict_lit(pairs: dict) -> ast.Dict:
    """Create an ast.Dict literal from a Python dict {str: value}.
    
    Values can be str, int, float, bool, None, or ast.AST nodes.
    """
    keys = []
    values = []
    for k, v in pairs.items():
        keys.append(constant(k))
        values.append(v if isinstance(v, ast.AST) else constant(v))
    return ast.Dict(keys=keys, values=values)


def list_lit(items: list) -> ast.List:
    """Create an ast.List literal."""
    elts = [i if isinstance(i, ast.AST) else constant(i) for i in items]
    return ast.List(elts=elts, ctx=ast.Load())


def tuple_lit(items: list) -> ast.Tuple:
    """Create an ast.Tuple literal."""
    elts = [i if isinstance(i, ast.AST) else constant(i) for i in items]
    return ast.Tuple(elts=elts, ctx=ast.Load())


def bin_op(left, op: str, right) -> ast.BinOp:
    """Create a binary operation node.
    
    Supported ops: '+', '-', '*', '/', '//', '%', '**', '|', '&', '^', '<<', '>>'
    """
    op_map = {
        '+': ast.Add(), '-': ast.Sub(), '*': ast.Mult(), '/': ast.Div(),
        '//': ast.FloorDiv(), '%': ast.Mod(), '**': ast.Pow(),
        '|': ast.BitOr(), '&': ast.BitAnd(), '^': ast.BitXor(),
        '<<': ast.LShift(), '>>': ast.RShift(),
    }
    left_node = left if isinstance(left, ast.AST) else constant(left)
    right_node = right if isinstance(right, ast.AST) else constant(right)
    return ast.BinOp(left=left_node, op=op_map.get(op, ast.Add()), right=right_node)


def aug_assign(target, op: str, value) -> ast.AugAssign:
    """Create an augmented assignment, e.g. x += 1.
    
    Supported ops: same as bin_op.
    """
    op_map = {
        '+': ast.Add(), '-': ast.Sub(), '*': ast.Mult(), '/': ast.Div(),
        '//': ast.FloorDiv(), '%': ast.Mod(), '**': ast.Pow(),
        '|': ast.BitOr(), '&': ast.BitAnd(), '^': ast.BitXor(),
        '<<': ast.LShift(), '>>': ast.RShift(),
    }
    target_node = target if isinstance(target, ast.AST) else name(target, "store")
    val_node = value if isinstance(value, ast.AST) else constant(value)
    return ast.AugAssign(target=target_node, op=op_map.get(op, ast.Add()), value=val_node)


# ── Comparison & condition builders ──

def compare(left, ops, comparators) -> ast.Compare:
    """Create an ast.Compare node.
    
    Args:
        left: Left operand (str or ast.AST)
        ops: Operator string or list — '==', '!=', '<', '>', '<=', '>=', 'in', 'not in', 'is', 'is not'
        comparators: Right operand(s) — str, ast.AST, or list
    """
    op_map = {
        '==': ast.Eq(), '!=': ast.NotEq(),
        '<': ast.Lt(), '>': ast.Gt(), '<=': ast.LtE(), '>=': ast.GtE(),
        'in': ast.In(), 'not in': ast.NotIn(),
        'is': ast.Is(), 'is not': ast.IsNot(),
    }
    left_node = left if isinstance(left, ast.AST) else name(left)
    if isinstance(ops, str):
        op_nodes = [op_map.get(ops, ast.Eq())]
    else:
        op_nodes = [op_map.get(o, ast.Eq()) for o in ops]
    
    def _to_comparator(val):
        """Convert a value to an AST comparator node.
        Strings starting with '_' are converted to variable references
        since they're typically variable names, not string literals.
        """
        if isinstance(val, ast.AST):
            return val
        if isinstance(val, str) and val.startswith('_') and not val.startswith('__'):
            return name(val)
        return constant(val)
    
    if isinstance(comparators, list):
        comp_nodes = [_to_comparator(c) for c in comparators]
    else:
        comp_nodes = [_to_comparator(comparators)]
    
    return ast.Compare(left=left_node, ops=op_nodes, comparators=comp_nodes)


# ── Statement builders ──

def if_stmt(test, body, orelse=None) -> ast.If:
    """Create an if/else statement.
    
    Args:
        test: Condition (str or ast.AST)
        body: List of statements or single statement
        orelse: Optional else body
    """
    test_node = test if isinstance(test, ast.AST) else name(test)
    body_list = body if isinstance(body, list) else [body]
    else_list = orelse if isinstance(orelse, list) else (orelse or [])
    return ast.If(
        test=test_node,
        body=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in body_list],
        orelse=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in else_list],
    )


def for_loop(target, iter_expr, body, orelse=None) -> ast.For:
    """Create a for loop."""
    target_node = target if isinstance(target, ast.AST) else name(target, "store")
    iter_node = iter_expr if isinstance(iter_expr, ast.AST) else name(iter_expr)
    body_list = body if isinstance(body, list) else [body]
    else_list = orelse if isinstance(orelse, list) else (orelse or [])
    return ast.For(
        target=target_node,
        iter=iter_node,
        body=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in body_list],
        orelse=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in else_list],
    )


def function_def(name_: str, args: list, body, decorator_list=None, returns=None) -> ast.FunctionDef:
    """Create a function definition.
    
    Args:
        name_: Function name
        args: List of argument names (str)
        body: List of statements
    """
    body_list = body if isinstance(body, list) else [body]
    return ast.FunctionDef(
        name=name_,
        args=ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg=a, annotation=None) for a in args],
            vararg=None,
            kwonlyargs=[],
            kw_defaults=[],
            kwarg=None,
            defaults=[],
        ),
        body=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in body_list],
        decorator_list=decorator_list or [],
        returns=returns,
    )


def lambda_def(args: list, body_expr) -> ast.Lambda:
    """Create a lambda function.
    
    Args:
        args: List of argument names (str)
        body_expr: The expression (str or ast.AST)
    """
    body_node = body_expr if isinstance(body_expr, ast.AST) else name(body_expr)
    return ast.Lambda(
        args=ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg=a, annotation=None) for a in args],
            vararg=None,
            kwonlyargs=[],
            kw_defaults=[],
            kwarg=None,
            defaults=[],
        ),
        body=body_node,
    )


def with_stmt(items: list, body) -> ast.With:
    """Create a with statement.
    
    Args:
        items: List of (context_expr, optional_vars) tuples
        body: List of statements
    """
    with_items = []
    for ctx_expr, var_name in items:
        ctx_node = ctx_expr if isinstance(ctx_expr, ast.AST) else name(ctx_expr)
        var_node = name(var_name, "store") if var_name else None
        with_items.append(ast.withitem(context_expr=ctx_node, optional_vars=var_node))
    body_list = body if isinstance(body, list) else [body]
    return ast.With(
        items=with_items,
        body=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in body_list],
    )


def try_stmt(body, handlers=None, orelse=None, finalbody=None) -> ast.Try:
    """Create a try/except/finally statement."""
    body_list = body if isinstance(body, list) else [body]
    handlers_list = handlers or []
    else_list = orelse if isinstance(orelse, list) else (orelse or [])
    finally_list = finalbody if isinstance(finalbody, list) else (finalbody or [])
    return ast.Try(
        body=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in body_list],
        handlers=[h if isinstance(h, ast.ExceptHandler) else h for h in handlers_list],
        orelse=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in else_list],
        finalbody=[b if isinstance(b, ast.AST) else ast.Expr(value=constant(b)) for b in finally_list],
    )


# ── Pattern shortcuts ──

def if_not_in(key, container, body_stmts) -> ast.If:
    """Create 'if key not in container: body_stmts' pattern."""
    return if_stmt(
        test=compare(key, "not in", container),
        body=body_stmts,
    )


def getattr_chain(obj, *attrs) -> ast.Attribute:
    """Create a nested attribute chain, e.g. obj.attr1.attr2.attr3.
    
    Args:
        obj: Base object (str or ast.AST)
        *attrs: Attribute names to chain
    
    Returns the innermost ast.Attribute node.
    """
    current = obj if isinstance(obj, ast.AST) else name(obj)
    for attr in attrs:
        current = attribute(current, attr)
    return current


def safe_get(dict_var, key, default=None) -> ast.Call:
    """Create 'dict_var.get(key, default)' call pattern.
    
    Args:
        dict_var: Dict variable name (str) or ast.AST
        key: The key to look up (str) or ast.AST
        default: Default value if key missing (default: None)
    """
    return call(
        func=getattr_chain(dict_var, "get"),
        args=[key, default] if default is not None else [key],
    )


def subscript_store(obj, key, value) -> ast.Assign:
    """Create 'obj[key] = value' assignment.
    
    Args:
        obj: Container expression (str or ast.AST)
        key: The key/index (str or ast.AST)
        value: The value to assign (str or ast.AST)
    """
    return ast.Assign(
        targets=[subsc_store(obj, key)],
        value=value if isinstance(value, ast.AST) else constant(value),
    )


def result_subscript(node_id: str, field: str = None):
    """Create 'results[node_id]' or 'results[node_id][field]' subscript.
    
    Args:
        node_id: The node ID string
        field: Optional field name (e.g., 'outputs', 'error')
    """
    base = subsc("results", node_id)
    if field:
        return subsc(base, field)
    return base


def result_get(node_id: str, field: str = None, default=None) -> ast.Call:
    """Create 'results.get(node_id, {}).get(field, default)' pattern.
    
    Args:
        node_id: The node ID string
        field: Optional field name
        default: Default value if missing
    """
    if field:
        inner = call(getattr_chain(safe_get("results", node_id, {}), "get"),
                     args=[field, default] if default is not None else [field])
        return inner
    return safe_get("results", node_id, {})


# ── Result builders ──

def make_result_dict_ast(node_id: str, node_type: str, node_label: str,
                         outputs_expr=None, log_expr=None, error_expr=None,
                         extra_fields: dict = None) -> ast.Dict:
    """Build a result dict using the builder API.
    
    Args:
        node_id: The node's ID
        node_type: The node's type string
        node_label: Display label
        outputs_expr: Expression for outputs (ast.AST or str)
        log_expr: Expression for execution_log
        error_expr: Expression for error
        extra_fields: Additional key-value pairs to include
    
    Returns an ast.Dict node.
    """
    keys = ["node_id", "node_type", "node_label", "outputs", "execution_log", "error"]
    values = [
        constant(node_id),
        constant(node_type),
        constant(node_label),
        outputs_expr if isinstance(outputs_expr, ast.AST) else (constant(outputs_expr) if outputs_expr is not None else dict_lit({})),
        log_expr if isinstance(log_expr, ast.AST) else (constant(log_expr) if log_expr is not None else dict_lit({})),
        error_expr if isinstance(error_expr, ast.AST) else constant(error_expr),
    ]
    if extra_fields:
        for k, v in extra_fields.items():
            keys.append(constant(k))
            values.append(v if isinstance(v, ast.AST) else constant(v))
    return ast.Dict(keys=keys, values=values)
