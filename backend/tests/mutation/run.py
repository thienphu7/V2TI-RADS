"""Break the rules on purpose and see whether the tests notice.

Each mutant is one small change inside a function: ``>=`` becomes ``>``, ``and`` becomes ``or``, a
number moves by one, a condition is turned around. A mutant no test fails on is a rule the tests
do not hold. Not part of the test run; use it after changing a rule or its tests:

  python backend/tests/mutation/run.py                 # every target, some minutes
  python backend/tests/mutation/run.py scoring denial  # some of them

Mutants are swapped into the running functions, so no file is touched and each one costs only its
tests. Tables and patterns built when a module loads are therefore not mutated.
"""

import argparse
import ast
import contextlib
import copy
import functools
import gc
import importlib
import io
import multiprocessing
import os
import sys
import threading
import time
import types
from collections.abc import Iterator
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
UNIT = "backend/tests/unit/domain"
LUNG = [
    f"{UNIT}/lungrads/{name}.py"
    for name in (
        "test_assess",
        "test_table_2026",
        "test_rule_properties",
        "test_follow_up_pathway",
        "test_rule_conditions",
        "test_engine_inputs",
        "test_exam_completion",
    )
]
TARGETS: dict[str, tuple[str, list[str]]] = {
    "scoring": (
        "app.domain.tirads.scoring",
        [
            f"{UNIT}/test_scoring.py",
            f"{UNIT}/test_tirads_rule_properties.py",
            f"{UNIT}/test_acr_cases.py",
        ],
    ),
    "rules": (
        "app.domain.tirads.rules",
        [f"{UNIT}/test_scoring.py", f"{UNIT}/test_tirads_rule_properties.py"],
    ),
    "denial": (
        "app.domain.tirads.dictation.denial",
        [f"{UNIT}/test_denied_findings.py", f"{UNIT}/test_negation_properties.py"],
    ),
    "negation": (
        "app.domain.lungrads.negation",
        [f"{UNIT}/lungrads/test_negated_quotes.py", f"{UNIT}/test_negation_properties.py"],
    ),
    "assess": ("app.domain.lungrads.assess", LUNG),
    "lesion": ("app.domain.lungrads.lesion", LUNG),
    "table_2022": ("app.domain.lungrads.table_2022", LUNG),
    "table_2026": ("app.domain.lungrads.table_2026", LUNG),
    "text": (
        "app.domain.common.text",
        [f"{UNIT}/test_text.py", f"{UNIT}/test_text_properties.py", f"{UNIT}/test_extraction.py"],
    ),
}
LIMIT_S = 25.0  # a mutant that loops for ever is caught
_COMPARE: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.GtE: ast.Gt, ast.Gt: ast.GtE, ast.LtE: ast.Lt, ast.Lt: ast.LtE, ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In,
}  # fmt: skip
_ARITHMETIC: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
}  # fmt: skip


def _changes(node: ast.AST) -> Iterator[ast.AST]:
    """The mutated copies of one node."""
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            new = copy.deepcopy(node)
            new.ops[i] = _COMPARE[type(op)]()
            yield new
    elif isinstance(node, ast.BoolOp):
        new_bool = copy.deepcopy(node)
        new_bool.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        yield new_bool
        for i in range(len(node.values)):  # one condition left out
            rest = [v for k, v in enumerate(node.values) if k != i]
            yield rest[0] if len(rest) == 1 else ast.BoolOp(op=node.op, values=rest)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield node.operand
    elif isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
        new_bin = copy.deepcopy(node)
        new_bin.op = _ARITHMETIC[type(node.op)]()
        yield new_bin
    elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
        yield ast.Constant(not node.value)
    elif isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        yield ast.Constant(node.value + 1)
    elif isinstance(node, ast.If | ast.IfExp) and not isinstance(
        node.test, ast.Compare | ast.UnaryOp | ast.BoolOp
    ):
        new_if = copy.deepcopy(node)
        new_if.test = ast.UnaryOp(op=ast.Not(), operand=new_if.test)
        yield new_if


class _Replace(ast.NodeTransformer):
    def __init__(self, target: ast.AST, new: ast.AST) -> None:
        self.target, self.new = target, new

    def visit(self, node: ast.AST) -> ast.AST:
        if node is self.target:
            return ast.copy_location(self.new, node)
        return super().generic_visit(node)


def _functions(tree: ast.Module) -> Iterator[tuple[str, ast.FunctionDef]]:
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            yield node.name, node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    yield f"{node.name}.{item.name}", item


Mutant = tuple[str, str, int]  # module, function, number of the change


def _mutations(function: ast.FunctionDef) -> Iterator[tuple[ast.AST, ast.AST]]:
    skipped = {id(n) for a in ast.walk(function) if isinstance(a, ast.arguments)
               for n in ast.walk(a)}  # fmt: skip
    for node in ast.walk(function):
        if id(node) not in skipped:
            for new in _changes(node):
                yield node, new


def _source(module: str) -> ast.Module:
    path = BACKEND / (module.replace(".", "/") + ".py")
    return ast.parse(path.read_text(encoding="utf-8"))


def mutants(module: str) -> list[Mutant]:
    """Every mutant of a module."""
    return [
        (module, name, i)
        for name, function in _functions(_source(module))
        for i, _ in enumerate(_mutations(function))
    ]


def _live(module: types.ModuleType, name: str) -> types.FunctionType:
    found: object = module
    for part in name.split("."):
        found = vars(found)[part]
    if isinstance(found, property):
        found = found.fget
    if isinstance(found, classmethod | staticmethod):
        found = found.__func__
    while hasattr(found, "__wrapped__"):
        found = found.__wrapped__
    assert isinstance(found, types.FunctionType)
    return found


def _code(tree: ast.Module, module: str, name: str) -> types.CodeType:
    """The code object of one function of a mutated module."""
    code: types.CodeType = compile(ast.fix_missing_locations(tree), module, "exec")
    for part in name.split("."):
        code = next(c for c in code.co_consts
                    if isinstance(c, types.CodeType) and c.co_name == part)  # fmt: skip
    return code


def _forget_results() -> None:
    for thing in gc.get_objects():
        if isinstance(thing, functools._lru_cache_wrapper):
            thing.cache_clear()


def _tests_fail(tests: list[str]) -> bool:
    import _thread

    import pytest

    done = threading.Event()

    def interrupt() -> None:
        # again and again: a library in between may swallow one interrupt and go on
        wait = LIMIT_S
        while not done.wait(wait):
            _thread.interrupt_main()
            wait = 1.0

    alarm = threading.Thread(target=interrupt, daemon=True)
    alarm.start()
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            args = ["-x", "-q", "--no-header", "-p", "no:cacheprovider", "-p", "no:xdist"]
            return pytest.main([*args, *tests]) != 0
    except KeyboardInterrupt:
        return True
    finally:
        done.set()


def try_one(job: tuple[Mutant, list[str]]) -> tuple[Mutant, bool, str]:
    """Whether the tests notice the mutant, and what it changes."""
    (module, name, number), tests = job
    tree = _source(module)
    function = dict(_functions(tree))[name]
    target, new = list(_mutations(function))[number]
    line = getattr(target, "lineno", function.lineno)
    words = f"{ast.unparse(target)}  ->  {ast.unparse(new)}".split("\n")[0]
    _Replace(target, new).visit(function)
    live = _live(importlib.import_module(module), name)
    kept = live.__code__
    try:
        live.__code__ = _code(tree, module, name)
        _forget_results()
        noticed = _tests_fail(tests)
    except KeyboardInterrupt:  # one more came while the tests were stopping
        noticed = True
    finally:
        live.__code__ = kept
        _forget_results()
    return (module, name, number), noticed, f"{module}:{line} {name}: {words[:150]}"


def _start() -> None:
    os.chdir(BACKEND.parent)
    os.environ["V2R_MUTATION"] = "1"  # the property tests then use fewer, fixed examples
    sys.path.insert(0, str(BACKEND))


def main() -> int:
    """Run the chosen targets and list the mutants no test notices."""
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("targets", nargs="*", choices=[*TARGETS, []], help="default: all")
    args.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 3))
    opts = args.parse_args()
    _start()
    jobs, files = [], {}
    for key in opts.targets or TARGETS:
        module, tests = TARGETS[key]
        files[module] = [t for t in tests if Path(t).exists()]
        jobs += [(m, files[module]) for m in mutants(module)]
    began = time.monotonic()
    totals: dict[str, list[int]] = {}
    survivors: list[str] = []
    context = multiprocessing.get_context("spawn")
    with context.Pool(opts.workers, initializer=_start) as pool:
        clean = pool.starmap(_tests_fail, [(tests,) for tests in files.values()])
        if any(clean):
            print("The tests fail without any mutant:", files)
            return 1
        for (module, _, _), noticed, words in pool.imap_unordered(try_one, jobs, chunksize=4):
            count = totals.setdefault(module, [0, 0])
            count[0] += 1
            count[1] += noticed
            if not noticed:
                survivors.append(words)
                print(words, flush=True)
        pool.close()
        pool.join()
    print(f"{len(survivors)} not noticed\n")
    for module, (made, noticed_n) in sorted(totals.items()):
        print(f"{module}: {noticed_n} of {made} noticed ({100 * noticed_n / made:.1f} %)")
    print(f"{time.monotonic() - began:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
