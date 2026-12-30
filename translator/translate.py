from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from string import Template

from syntax import Expr, IDENTIFIER, Line, Section, SpecError, expression, sections, spec_imports
from program import (Compiler, TYPES, VALUES, signature, register_string_type, register_ref_type,
                     register_union_type, register_value_object, normalize_type, local_model_leaves,
                     array_element_token, STRING_TYPES, REF_TYPES, UNION_TYPES, VALUE_OBJECTS,
                     canonical_union_variant, union_payload_variant)


CONSTRUCTORS = {"newInt": ("newIntToken", 0), "newIntAtLeast": ("newIntTokenAtLeast", 1),
                "newIntInRange": ("newIntTokenInRange", 2),
                "newString": ("Strings.newStringToken", 0), "newStringOfLength": ("Strings.newStringTokenOfLength", 1),
                "repeatByte": ("Strings.repeatByte", 2),
                "newAtomicBool": ("Atomic.newAtomicBool", 0)}
OPERATORS = {"++": "Strings.++", "!=": "/="}
ATOMIC_PRIMITIVES = {"IntToken", "StringToken", "AtomicBool", "BoolToken", "ID"}
IMPORTS = """import Prelude hiding ((==), (/=), (<), (<=), (>), (>=), id)
import Primitives.ID (ID, newID)
import Primitives.IntToken
import qualified Primitives.AtomicBool as Atomic
import qualified Primitives.StringToken as Strings
import qualified Primitives.Collection as Collections"""


@dataclass(frozen=True)
class Field:
    name: str
    type_name: str
    initializer: Expr
    line: Line
    is_array: bool = False
    array_count: object = 0  # int (literal count) or Expr (self.<field> reference)


@dataclass(frozen=True)
class RefDecl:
    name: str
    target: str
    path: tuple
    index_type: str
    line: Line


@dataclass(frozen=True)
class Model:
    name: str
    props: list[Field]
    methods: list[Section]
    entry: Section | None
    alias_size: int | None = None
    variants: tuple | None = None
    refs: tuple = ()
    list_like: str | None = None


@dataclass(frozen=True)
class SharedRoot:
    type_name: str
    field_name: str | None = None


@dataclass(frozen=True)
class Conditional:
    line: Line
    condition: Expr
    yes: list
    no: list


@dataclass(frozen=True)
class LowerIf:
    line: Line
    condition: Expr
    yes: list
    no: list


def module_name(path):
    if path.stem == "__verify__":
        return "Main"
    name = "".join(part[:1].upper() + part[1:] for part in path.stem.split("_"))
    if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", name) or name == "Main":
        raise SpecError(f"{path}: invalid or reserved module name: {name}")
    return name


def fields(section):
    result = []
    names = {"id"}
    for line in section.flat_body():
        match = re.fullmatch(rf"([a-z][A-Za-z0-9_]*)\s*:\s*\[({IDENTIFIER})\]\s*=\s*(.+)", line.text)
        if match:
            name, type_name, initializer = match.groups()
            if name in names:
                raise line.error(f"duplicate or reserved field: {name}")
            names.add(name)
            initializer_expr = expression(line, initializer)
            result.append(Field(name, type_name, initializer_expr, line,
                                is_array=True, array_count=array_count(initializer_expr, line)))
            continue
        match = re.fullmatch(rf"([a-z][A-Za-z0-9_]*)\s*:\s*({IDENTIFIER})\s*=\s*(.+)", line.text)
        if not match:
            raise line.error("expected a named field with a type and initializer")
        name, type_name, initializer = match.groups()
        if name in names:
            raise line.error(f"duplicate or reserved field: {name}")
        names.add(name)
        result.append(Field(name, type_name, expression(line, initializer), line))
    return result


def array_count(initializer, line):
    if initializer.kind == "list":
        if initializer.children:
            return len(initializer.children)
        raise line.error("lists must contain at least one initializer")
    if initializer.kind == "call" and initializer.children[0] in (
            Expr("name", "newSectors"), Expr("name", "newList")):
        callee = initializer.children[0].value
        args = initializer.children[1:]
        if callee == "newList" and len(args) == 1 and args[0].kind == "list":
            if args[0].children:
                return len(args[0].children)
            raise line.error("lists must contain at least one initializer")
        count_arg = args[0] if args else None
        valid_arity = len(args) == (1 if callee == "newSectors" else 2)
        if valid_arity and count_arg.kind == "integer" and int(count_arg.value) > 0:
            return int(count_arg.value)
        if valid_arity and count_arg.kind == "field" and count_arg.children == (Expr("name", "self"),):
            return count_arg
    raise line.error("expected newSectors(N), newList(N, initializer), newList([initializers]), "
                     "or [initializers] with a positive count")


def alias_size(section, name):
    match = re.fullmatch(rf"alias\s+({IDENTIFIER})\s*=\s*String\s*\(\s*([0-9]+)\s*\)", section.header.text)
    if not match:
        raise section.header.error("expected alias Name = String(N) with a positive literal length")
    declared, size = match.groups()
    if declared.casefold() != name.casefold():
        raise section.header.error(f"alias name {declared} does not match the file name {name}")
    if int(size) <= 0:
        raise section.header.error("alias length must be positive")
    return int(size)


def parse_refs(section):
    refs = []
    names = {"id"}
    for line in section.flat_body():
        match = re.fullmatch(
            rf"({IDENTIFIER})\s*:\s*ListItemRef\s*<\s*({IDENTIFIER})\s*,\s*(?:self|global)((?:\.[a-z][A-Za-z0-9_]*)+)\s*,\s*({IDENTIFIER})\s*>",
            line.text)
        if not match:
            raise line.error("expected Name: ListItemRef<Target, self.list, Int>")
        name, target, path_text, index_type = match.groups()
        if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", name) or name in names:
            raise line.error(f"invalid or duplicate reference type: {name}")
        names.add(name)
        path = tuple(path_text.lstrip(".").split("."))
        refs.append(RefDecl(name, target, path, index_type, line))
    if not refs:
        raise section.header.error("refs: requires at least one reference declaration")
    return tuple(refs)


def union_variants(section, name):
    match = re.fullmatch(rf"union\s+({IDENTIFIER})\s*=\s*(.+)", section.header.text)
    if not match:
        raise section.header.error("expected union Name = T1 | T2 | ...")
    declared, variants_text = match.groups()
    if declared.casefold() != name.casefold():
        raise section.header.error(f"union name {declared} does not match the file name {name}")
    variants = tuple(part.strip() for part in variants_text.split("|"))
    if len(variants) < 2 or not all(re.fullmatch(IDENTIFIER, part) for part in variants):
        raise section.header.error("union requires at least two identifier variants")
    if len(set(variants)) != len(variants):
        raise section.header.error("union variants must be distinct")
    return variants


def model(path, name):
    blocks = sections(path)
    if not blocks:
        raise SpecError(f"{path}: expected a props, locals, alias, or union section")
    if blocks[0].header.text.startswith("alias "):
        if len(blocks) != 1:
            raise blocks[1].header.error("an alias declaration must stand alone")
        return Model(name, [], [], None, alias_size=alias_size(blocks[0], name))
    if blocks[0].header.text.startswith("union "):
        if len(blocks) != 1:
            raise blocks[1].header.error("a union declaration must stand alone")
        return Model(name, [], [], None, variants=union_variants(blocks[0], name))
    if blocks[0].header.text not in {"props:", "locals:", "current:"}:
        raise SpecError(f"{path}: expected a props, locals, or current section")
    declaration = blocks[0].header.text
    props = fields(blocks[0])
    methods = []
    entry = None
    refs = ()
    list_like = None
    rest = blocks[1:]
    if rest and rest[0].header.text == "refs:":
        if declaration != "props:":
            raise rest[0].header.error("refs: is only supported on shared object models")
        refs = parse_refs(rest[0])
        rest = rest[1:]
    if rest and rest[0].header.text == "list-like:":
        if declaration != "props:":
            raise rest[0].header.error("list-like: is only supported on shared object models")
        body = rest[0].flat_body()
        if len(body) != 1 or not re.fullmatch(r"[a-z][A-Za-z0-9_]*", body[0].text):
            raise rest[0].header.error("list-like: expects a single list property name")
        list_like = body[0].text
        if list_like not in {prop.name for prop in props if prop.is_array}:
            raise body[0].error(f"list-like property must be a declared list: {list_like}")
        rest = rest[1:]
    for section in rest:
        if section.header.text == "entry():" and entry is None:
            entry = section
        elif re.fullmatch(rf"[a-z][A-Za-z0-9_]*\(.*\)(?:\s*->\s*{IDENTIFIER})?:", section.header.text):
            methods.append(section)
        else:
            raise section.header.error("expected a method or entry()")
    if entry is not None:
        if declaration not in {"locals:", "current:"}:
            raise entry.header.error("process models must declare current: or locals: instead of props:")
        if methods:
            raise entry.header.error("methods on process models are not supported yet")
    elif declaration == "current:":
        raise blocks[0].header.error("current: is only valid for process models with entry()")
    elif declaration != "props:":
        raise blocks[0].header.error("shared object models must declare props: instead of locals:")
    return Model(name, props, methods, entry, refs=refs, list_like=list_like)


def proof_expression(expr):
    if expr.kind != "call":
        return False
    callee, *args = expr.children
    if callee.kind == "name":
        name = callee.value
        if name in CONSTRUCTORS and name != "repeatByte":
            return True
        if name.startswith("new") and name[3:] in STRING_TYPES:
            return True
        return False
    if callee.kind == "field" and callee.children[0].kind == "name":
        return callee.children[0].value in UNION_TYPES
    return False


def render(expr, line, bindings):
    def sub(term):
        return render(term, line, bindings)

    kind, value, terms = expr.kind, expr.value, expr.children
    if kind == "name":
        if value == "NullRef":
            return "(-1)"
        if value in {"True", "False"}:
            return f"(Atomic.boolean {value})"
        if value not in bindings:
            raise line.error(f"unknown name: {value}")
        return bindings[value]
    if kind == "integer":
        return value
    if kind == "field":
        base = terms[0]
        return f"{sub(base)}.{value}"
    if kind == "negate":
        return f"(negate {sub(terms[0])})"
    if kind == "binary":
        left, right = map(sub, terms)
        if value in {"&&", "||"}:
            return f"(Atomic.fromPredicate (Atomic.asPredicate {left} .{value}. Atomic.asPredicate {right}))"
        operation = f"({left} {OPERATORS.get(value, value)} {right})"
        if value in {"==", "!=", "/=", "<", "<=", ">", ">="}:
            return f"(Atomic.fromPredicate {operation})"
        return operation
    if kind == "slice":
        receiver, start, *end = map(sub, terms)
        return f"(Strings.slice {start} {end[0]} {receiver})" if end else f"(Strings.sliceFrom {start} {receiver})"
    callee, *args = terms
    if callee.kind == "field" and callee.children[0].kind == "name":
        base = callee.children[0]
        if base.value in UNION_TYPES:
            union_name = base.value
            variant = canonical_union_variant(union_name, callee.value)
            if variant is None:
                raise line.error(f"{union_name} has no variant {callee.value}")
            ctor = variant[:1].lower() + variant[1:]
            if not union_payload_variant(variant):
                if args:
                    raise line.error(f"{union_name}.{variant} expects no arguments")
                return f"(pure {union_name}.{ctor})"
            if len(args) != 1:
                raise line.error(f"{union_name}.{variant} expects one argument")
            argument = sub(args[0])
            if proof_expression(args[0]):
                return f"({union_name}.{ctor} <$> {argument})"
            return f"(pure ({union_name}.{ctor} {argument}))"
    if callee.kind == "name" and callee.value.startswith("new") and callee.value[3:] in STRING_TYPES:
        if args:
            raise line.error(f"{callee.value} expects no arguments")
        return f"Strings.newStringTokenOfLength {STRING_TYPES[callee.value[3:]]}"
    constructor = CONSTRUCTORS.get(callee.value) if callee.kind == "name" else None
    if constructor is None or len(args) != constructor[1]:
        raise line.error("unsupported function call in expression")
    return f"({' '.join([constructor[0], *map(sub, args)])})" if args else constructor[0]


class InitializerCompiler:
    """Compile expressions, hoisting Proof actions into a do block."""

    def __init__(self, line, bindings, binding_types, models, prefix="",
                 action_wrapper=None, field_resolver=None, call_resolver=None, index_resolver=None):
        self.line = line
        self.bindings = bindings
        self.binding_types = binding_types
        self.models = models
        self.prefix = prefix
        self.action_wrapper = action_wrapper or (lambda code: code)
        self.field_resolver = field_resolver
        self.call_resolver = call_resolver
        self.index_resolver = index_resolver
        self.steps = []
        self.next_temp = 0

    def fresh(self, hint):
        self.next_temp += 1
        return f"{self.prefix}arg_{hint}_{self.next_temp}"

    def action(self, hint, code, token):
        name = self.fresh(hint)
        self.steps.append(f"{name} <- {self.action_wrapper(code)}")
        return token, name

    def compile(self, expr):
        line = self.line
        kind, value, terms = expr.kind, expr.value, expr.children
        if kind == "integer":
            return "Int", value
        if kind == "name":
            if value == "NullRef":
                return "_NullRef", "(-1)"
            if value in {"True", "False"}:
                return "Bool", f"(Atomic.boolean {value})"
            if value not in self.bindings or value not in self.binding_types:
                raise line.error(f"unknown name in initializer: {value}")
            return self.binding_types[value], self.bindings[value]
        if kind == "field":
            if self.field_resolver is not None:
                resolved = self.field_resolver(expr, self)
                if resolved is not None:
                    return resolved
            if terms == (Expr("name", "self"),) and value in self.bindings:
                if value not in self.binding_types:
                    raise line.error(f"unknown initializer field: self.{value}")
                return self.binding_types[value], self.bindings[value]
            raise line.error("constructor arguments may only reference literal values, earlier properties, or constructors")
        if kind == "negate":
            token, code = self.compile(terms[0])
            if token != "Int":
                raise line.error("negate expects Int")
            return "Int", f"(negate {code})"
        if kind == "binary":
            left_token, left = self.compile(terms[0])
            right_token, right = self.compile(terms[1])
            if left_token == "_NullRef":
                left_token = right_token
            if right_token == "_NullRef":
                right_token = left_token
            comparison = value in {"==", "!=", "/=", "<", "<=", ">", ">="}
            int_like = lambda token: token == "Int" or token in REF_TYPES
            if left_token != right_token:
                if not (comparison and int_like(left_token) and int_like(right_token)):
                    raise line.error(f"expected {left_token}, got {right_token}")
            if value in {"&&", "||"}:
                if left_token != "Bool":
                    raise line.error("logical operators expect Bool")
                return "Bool", (f"(Atomic.fromPredicate (Atomic.asPredicate {left} "
                                f".{value}. Atomic.asPredicate {right}))")
            if comparison:
                if value in {"<", "<=", ">", ">="} and not int_like(left_token):
                    raise line.error("ordered comparisons expect Int")
                operator = OPERATORS.get(value, value)
                return "Bool", f"(Atomic.fromPredicate ({left} {operator} {right}))"
            if value == "++":
                if left_token != "String":
                    raise line.error("++ expects String")
                return "String", f"({left} Strings.++ {right})"
            if left_token != "Int":
                raise line.error(f"{value} expects Int")
            return "Int", f"({left} {value} {right})"
        if kind == "slice":
            token, receiver = self.compile(terms[0])
            if token != "String":
                raise line.error("slice expects String")
            bounds = []
            for bound in terms[1:]:
                bound_token, bound_code = self.compile(bound)
                if bound_token != "Int":
                    raise line.error("slice bounds expect Int")
                bounds.append(bound_code)
            if len(bounds) == 2:
                return "String", f"(Strings.slice {bounds[0]} {bounds[1]} {receiver})"
            return "String", f"(Strings.sliceFrom {bounds[0]} {receiver})"
        if kind == "index":
            if self.index_resolver is not None:
                resolved = self.index_resolver(expr, self)
                if resolved is not None:
                    return resolved
            raise line.error("unsupported index expression")
        if kind == "call":
            callee, *args = terms
            if self.call_resolver is not None:
                resolved = self.call_resolver(expr, self)
                if resolved is not None:
                    return resolved
            if callee.kind == "field" and callee.children[0].kind == "name":
                base = callee.children[0]
                if base.value in UNION_TYPES:
                    union_name = base.value
                    variant = canonical_union_variant(union_name, callee.value)
                    if variant is None:
                        raise line.error(f"invalid {union_name} constructor call")
                    ctor = variant[:1].lower() + variant[1:]
                    if not union_payload_variant(variant):
                        if args:
                            raise line.error(f"{union_name}.{variant} expects no arguments")
                        return union_name, f"{union_name}.{ctor}"
                    if len(args) != 1:
                        raise line.error(f"invalid {union_name} constructor call")
                    arg_token, arg_code = self.compile(args[0])
                    if arg_token != normalize_type(variant):
                        raise line.error(f"{union_name}.{variant} expects {variant}, got {arg_token}")
                    return union_name, f"({union_name}.{ctor} {arg_code})"
            if callee.kind == "name":
                name = callee.value
                if name == "newList":
                    raise line.error("nested newList initializers are not supported")
                constructor = CONSTRUCTORS.get(name)
                if constructor is not None:
                    if len(args) != constructor[1]:
                        raise line.error(f"{name} expects {constructor[1]} arguments")
                    if name == "repeatByte":
                        if args[0].kind != "integer" or not 0 <= int(args[0].value) <= 255:
                            raise line.error("repeatByte expects a literal byte in the range 0..255")
                        length_token, length_code = self.compile(args[1])
                        if length_token != "Int":
                            raise line.error("repeatByte expects an Int length")
                        return "String", f"(Strings.repeatByte {int(args[0].value)} {length_code})"
                    if name in {"newIntAtLeast", "newStringOfLength"}:
                        arg_token, arg_code = self.compile(args[0])
                        if arg_token != "Int":
                            raise line.error(f"{name} expects Int")
                        action = f"{constructor[0]} {arg_code}"
                        return self.action(name, action, "Int" if name.startswith("newInt") else "String")
                    if name == "newIntInRange":
                        lower_token, lower = self.compile(args[0])
                        upper_token, upper = self.compile(args[1])
                        if lower_token != "Int" or upper_token != "Int":
                            raise line.error("newIntInRange expects Int bounds")
                        return self.action(name, f"newIntTokenInRange {lower} {upper}", "Int")
                    token = {"newInt": "Int", "newString": "String", "newAtomicBool": "AtomicBool"}[name]
                    return self.action(name, constructor[0], token)
                if name.startswith("new") and name[3:] in STRING_TYPES:
                    if args:
                        raise line.error(f"{name} expects no arguments")
                    size = STRING_TYPES[name[3:]]
                    return self.action(name, f"Strings.newStringTokenOfLength {size}", "String")
                if name.startswith("new") and name[3:] in self.models:
                    model = self.models[name[3:]]
                    if model.alias_size is not None or model.variants is not None or model.entry is not None:
                        raise line.error(f"{name} is not an object constructor")
                    if len(args) not in (0, len(model.props)):
                        raise line.error(f"{name} expects 0 or {len(model.props)} arguments")
                    arg_codes = []
                    for arg_expr, prop in zip(args, model.props):
                        if prop.is_array:
                            raise line.error(f"{name} cannot initialize list property {prop.name} by argument")
                        arg_token, arg_code = self.compile(arg_expr)
                        expected = normalize_type(prop.type_name)
                        if arg_token != expected:
                            raise line.error(f"{name} property {prop.name} expects {expected}, got {arg_token}")
                        arg_codes.append(arg_code)
                    action = f"{model.name}.new{model.name}"
                    if arg_codes:
                        action = f"{model.name}.new{model.name}With " + " ".join(arg_codes)
                    return self.action(name, action, model.name)
            raise line.error("unsupported constructor argument expression")
        raise line.error("unsupported constructor argument expression")


def haskell_type(type_name, line):
    if isinstance(type_name, tuple):
        return f"({', '.join(haskell_type(item, line) for item in type_name)})"
    return TYPES.get(type_name, f"{type_name}.{type_name}")


def unwrap_result(result_type):
    if isinstance(result_type, tuple):
        variables = [f"v{index}" for index in range(len(result_type))]
        body = f"({', '.join(f'{VALUES[token][1]} {variable}' for token, variable in zip(result_type, variables))})"
        pattern = f"VTuple [{', '.join(variables)}]"
        return f"case returnedValue of {pattern} -> {body}; _ -> error \"unexpected tuple result\""
    if result_type != "Unit":
        return f"{VALUES[result_type][1]} returnedValue"
    return "()"


def record(name, members):
    return f"data {name} = {name} {{\n    " + ",\n    ".join(members) + "\n}"


def element_size(model):
    if model is not None and model.alias_size is not None:
        return model.alias_size
    return None


def local_model_for_prop(prop, models):
    if prop.is_array:
        return None
    if prop.type_name in STRING_TYPES or prop.type_name in UNION_TYPES or prop.type_name in TYPES:
        return None
    model = models.get(prop.type_name)
    if (model is not None and model.entry is None and model.alias_size is None
            and model.variants is None):
        return model
    return None


def process_local_info(prop, models):
    if prop.is_array:
        raise prop.line.error("process locals cannot be lists")
    model = local_model_for_prop(prop, models)
    if model is not None:
        return model.name, model, local_model_leaves(model, models)
    raw = models.get(prop.type_name)
    if (raw is not None and raw.entry is not None and raw.alias_size is None
            and raw.variants is None):
        raise prop.line.error("process locals cannot be process models")
    token = normalize_type(prop.type_name)
    if token == "Unit" or token not in VALUES:
        raise prop.line.error("process locals must be primitive values or object models")
    return token, None, None


def uses_global(spec):
    return any(re.search(r"\bglobal\b", line.text)
               for section in spec.methods
               for line in section.body)


def member_type(prop, models):
    if prop.is_array:
        element = models.get(prop.type_name)
        if element is not None and element.alias_size is not None:
            return "Strings.StringToken"
        if element is not None and element.entry is None and element.variants is None:
            return f"[{element.name}.{element.name}]"
        token = normalize_type(prop.type_name)
        if token in VALUES and token not in {"Unit", "ID"}:
            return f"[{haskell_type(prop.type_name, prop.line)}]"
        raise prop.line.error(f"unknown array element type: {prop.type_name}")
    if prop.type_name in STRING_TYPES:
        return "Strings.StringToken"
    return haskell_type(prop.type_name, prop.line)


def access_path(parts):
    return "".join(f".{part}" if isinstance(part, str) else f" !! {part}" for part in parts)


def key_path(parts):
    return ".".join(str(part) for part in parts)


def is_pure_element(expr):
    if expr.kind == "integer":
        return True
    if expr.kind == "name":
        return expr.value in {"NullRef", "True", "False"}
    return False


def is_pure_initializer(prop):
    if prop.initializer.kind == "integer":
        return normalize_type(prop.type_name) == "Int"
    if prop.initializer.kind == "name" and prop.initializer.value == "NullRef":
        return prop.type_name in REF_TYPES
    if (prop.initializer.kind == "name"
            and prop.initializer.value in {"True", "False"}
            and normalize_type(prop.type_name) == "Bool"):
        return True
    if prop.is_array and (prop.type_name in REF_TYPES
                          or normalize_type(prop.type_name) in VALUES):
        init = prop.initializer
        entries = []
        if init.kind == "list":
            entries = init.children
        elif init.kind == "call" and init.children[0] == Expr("name", "newList"):
            args = init.children[1:]
            if len(args) == 1 and args[0].kind == "list":
                entries = args[0].children
            elif len(args) == 2 and args[1].kind == "list":
                entries = args[1].children
            elif len(args) == 2:
                entries = [args[1]]
        if entries and all(is_pure_element(entry) for entry in entries):
            return True
    return False


def initialized_props(props, models):
    bindings = {}
    initializers = []
    declared = {prop.name: prop for prop in props}
    for prop in props:
        if prop.is_array:
            element = models.get(prop.type_name)
            size = element_size(element) if element else None
            if size is not None:
                initializer = prop.initializer
                if not (initializer.kind == "call"
                        and initializer.children[0] == Expr("name", "newSectors")):
                    raise prop.line.error("string arrays must be initialized with newSectors(...)")
                if isinstance(prop.array_count, int):
                    count_code = str(prop.array_count)
                else:
                    field_name = prop.array_count.value
                    target = declared.get(field_name)
                    if target is None or target.type_name != "Int":
                        raise prop.line.error("array count must reference an Int field declared earlier")
                    count_code = bindings[field_name]
                value = f"Strings.newStringTokenOfLength ({count_code} * {size})"
            elif element is not None and element.entry is None:
                initializer = prop.initializer
                homogeneous = None
                entries = None
                if initializer.kind == "list":
                    entries = initializer.children
                elif (initializer.kind == "call"
                        and initializer.children[0] == Expr("name", "newList")):
                    args = initializer.children[1:]
                    if len(args) == 1 and args[0].kind == "list":
                        entries = args[0].children
                    elif len(args) == 2 and args[1].kind == "list":
                        entries = args[1].children
                    elif len(args) == 2:
                        homogeneous = args[1]
                    else:
                        raise prop.line.error(
                            "object lists must be initialized with newList(N, newElement(...)) "
                            "or newList([newElement(...), ...])")
                else:
                    raise prop.line.error(
                        "object lists must be initialized with newList(N, newElement(...)) "
                        "or newList([newElement(...), ...])")
                if not isinstance(prop.array_count, int):
                    raise prop.line.error("object list count must be a positive literal")
                binding_types = {name: normalize_type(declared[name].type_name)
                                 for name in bindings if name in declared}

                def constructor_args(expr):
                    expected_name = f"new{element.name}"
                    if expr.kind != "call" or expr.children[0] != Expr("name", expected_name):
                        raise prop.line.error(f"expected {expected_name}(...) as list element constructor")
                    args = expr.children[1:]
                    if len(args) not in (0, len(element.props)):
                        raise prop.line.error(
                            f"{expected_name} expects 0 or {len(element.props)} property arguments")
                    return args

                def compiled_action(expr):
                    args = constructor_args(expr)
                    compiler = InitializerCompiler(prop.line, bindings, binding_types, models)
                    arg_codes = []
                    for arg_expr, element_prop in zip(args, element.props):
                        if element_prop.is_array:
                            raise prop.line.error(
                                f"{element.name}.{element_prop.name} is a list property and "
                                "cannot be initialized by constructor argument")
                        arg_token, arg_code = compiler.compile(arg_expr)
                        expected = normalize_type(element_prop.type_name)
                        if arg_token != expected:
                            raise prop.line.error(
                                f"{element.name}.{element_prop.name} expects {expected}, got {arg_token}")
                        arg_codes.append(arg_code)
                    action = f"{element.name}.new{element.name}"
                    if arg_codes:
                        action += "With " + " ".join(arg_codes)
                    if compiler.steps:
                        return "(do { " + "; ".join([*compiler.steps, action]) + " })"
                    return action

                if entries is not None:
                    if len(entries) != prop.array_count:
                        raise prop.line.error(
                            f"list initializer has {len(entries)} elements, expected {prop.array_count}")
                    actions = [compiled_action(entry) for entry in entries]
                    value = "sequence [" + ", ".join(actions) + "]"
                else:
                    args = constructor_args(homogeneous)
                    if not args:
                        value = f"sequence (replicate {prop.array_count} {element.name}.new{element.name})"
                    else:
                        action = compiled_action(homogeneous)
                        value = f"sequence (replicate {prop.array_count} ({action}))"
            else:
                element_token = array_element_token(prop, models)
                if element_token is None:
                    raise prop.line.error(
                        f"array element {prop.type_name} must be a fixed-length string, object model, primitive or reference")
                count = prop.array_count
                if not isinstance(count, int):
                    raise prop.line.error("primitive/ref list count must be a literal")
                init = prop.initializer
                entries = None
                homogeneous = None
                if init.kind == "list":
                    entries = init.children
                elif init.kind == "call" and init.children[0] == Expr("name", "newList"):
                    args = init.children[1:]
                    if len(args) == 1 and args[0].kind == "list":
                        entries = args[0].children
                    elif len(args) == 2 and args[1].kind == "list":
                        entries = args[1].children
                    elif len(args) == 2:
                        homogeneous = args[1]
                    else:
                        raise prop.line.error("expected newList(N, init) or newList([...])")
                else:
                    raise prop.line.error("expected newList(N, init) or newList([...])")
                if entries is not None:
                    if len(entries) != count:
                        raise prop.line.error(
                            f"list initializer has {len(entries)} elements, expected {count}")
                    items = [render(entry, prop.line, bindings) for entry in entries]
                    if any(proof_expression(entry) for entry in entries):
                        value = "sequence [" + ", ".join(items) + "]"
                    else:
                        value = "[" + ", ".join(items) + "]"
                else:
                    item = render(homogeneous, prop.line, bindings)
                    if proof_expression(homogeneous):
                        value = f"sequence (replicate {count} ({item}))"
                    else:
                        value = f"replicate {count} ({item})"
        elif prop.type_name in STRING_TYPES:
            expected = Expr("call", children=(Expr("name", f"new{prop.type_name}"),))
            if prop.initializer != expected:
                raise prop.line.error(f"expected new{prop.type_name}()")
            value = f"Strings.newStringTokenOfLength {STRING_TYPES[prop.type_name]}"
        elif prop.type_name in UNION_TYPES:
            value = render(prop.initializer, prop.line, bindings)
        elif prop.type_name in models:
            expected = Expr("call", children=(Expr("name", f"new{prop.type_name}"),))
            if prop.initializer != expected:
                raise prop.line.error(f"expected new{prop.type_name}()")
            value = f"{prop.type_name}.new{prop.type_name}"
        else:
            value = render(prop.initializer, prop.line, bindings)
        bindings[prop.name] = f"initial_{prop.name}"
        if is_pure_initializer(prop):
            initializers.append(f"    let {bindings[prop.name]} = {value}\n")
        else:
            initializers.append(f"    {bindings[prop.name]} <- {value}\n")
    return "".join(initializers), [f"{name} = {value}" for name, value in bindings.items()]


def method_block(lines, start):
    indent = lines[start].indent
    statements = []
    while start < len(lines) and lines[start].indent >= indent:
        line = lines[start]
        if line.indent != indent:
            raise line.error("unexpected indentation in statement block")
        if line.text in {"ELSE:", "else:"}:
            break
        start += 1
        upper = re.fullmatch(r"IF\s+(.+):", line.text)
        lower = re.fullmatch(r"if\s+(.+):", line.text)
        match = upper or lower
        if not match:
            statements.append(line)
            continue
        keyword = "IF" if upper else "if"
        end_keyword = "ELSE:" if upper else "else:"
        if start == len(lines) or lines[start].indent <= indent:
            raise line.error(f"{keyword} requires an indented body")
        yes, start = method_block(lines, start)
        no = []
        if start < len(lines) and lines[start].indent == indent and lines[start].text == end_keyword:
            otherwise = lines[start]
            start += 1
            if start == len(lines) or lines[start].indent <= indent:
                raise otherwise.error(f"{end_keyword} requires an indented body")
            no, start = method_block(lines, start)
        condition = expression(line, match[1])
        cls = Conditional if upper else LowerIf
        statements.append(cls(line, condition, yes, no))
    return statements, start


def parse_method_body(section):
    if not section.body:
        return []
    statements, end = method_block(section.body, 0)
    if end != len(section.body):
        raise section.body[end].error("unexpected ELSE/else or indentation in method")
    return statements


def union_source(name, variants):
    false_token = {"Int": "falseIntToken", "String": "Strings.falseStringToken"}
    natives = {"Int": "IntToken", "String": "Strings.StringToken"}
    body = []
    exports = []
    for index, variant in enumerate(variants):
        ctor = variant[:1].lower() + variant[1:]
        exports.append(ctor)
        if not union_payload_variant(variant):
            body.append(f"{ctor} :: Value\n{ctor} = VSum {index} VUnit")
            continue
        value_ctor = VALUES[variant][0]
        native = natives[variant]
        false = false_token[variant]
        body.append(f"{ctor} :: {native} -> Value\n{ctor} value = VSum {index} ({value_ctor} value)")
        accessor = f"to{variant}"
        exports.append(accessor)
        body.append(f"{accessor} :: Value -> {native}\n"
                    f"{accessor} (VSum {index} ({value_ctor} value)) = value\n"
                    f"{accessor} _ = {false}")
        checker = f"is{variant}"
        exports.append(checker)
        body.append(f"{checker} :: Value -> Atomic.BoolToken\n"
                    f"{checker} (VSum {index} _) = Atomic.boolean True\n"
                    f"{checker} _ = Atomic.boolean False")
    header = (f"{{-# LANGUAGE OverloadedRecordDot #-}}\n\n"
              f"module {name} ({', '.join(exports)}) where\n\n"
              f"import Primitives.IntToken (IntToken, falseIntToken)\n"
              f"import qualified Primitives.AtomicBool as Atomic\n"
              f"import qualified Primitives.StringToken as Strings\n"
              f"import Verification.Steps (Value(..))\n\n")
    return header + "\n".join(body) + "\n"


def object_source(spec, models, points, processes=(), shared=None, atomic_types=None, current_locals=None,
                  self_path=(), root_model=None, local_only=False, collect_value_objects=False):
    compiler = Compiler(spec, models, points, parse_method_body, Conditional,
                        () if local_only else processes,
                        shared.field_name if shared else None, atomic_types, current_locals,
                        self_path=self_path, root_model=root_model,
                        collect_value_objects=collect_value_objects, lower_if=LowerIf)
    code = "" if local_only else compiler.build()
    receiver_type_name = f"{root_model.name}.{root_model.name}" if root_model is not None else spec.name
    program_ref = f"{root_model.name}.program" if root_model is not None else "program"
    methods = []
    names = []
    for (path, name), (method, label) in ([] if local_only else compiler.methods.items()):
        if path != self_path:
            continue
        names.append(name)
        args = [f"arg_{name}" for name, _ in method.params]
        types = [haskell_type(kind, method.section.header) for _, kind in method.params]
        result = haskell_type(method.result, method.section.header)
        input_type = f"({', '.join([receiver_type_name, *types])})" if types else receiver_type_name
        pattern = f"({', '.join(['receiver', *args])})" if args else "receiver"
        bindings = ', '.join(f'({json.dumps("arg_" + name)}, {VALUES[kind][0]} arg_{name})'
                             for name, kind in method.params)
        unwrap = unwrap_result(method.result)
        returned = "returnedValue" if method.result != "Unit" else "_"
        methods.append(f"{name} :: {input_type} -> Paths ({receiver_type_name}, {result})\n"
                       f"{name} {pattern} = do\n"
                       f"    (updated, {returned}) <- runProgram defaultMaxSteps {program_ref} receiver (start {compiler.labels[label]} [{bindings}])\n"
                       f"    pure (updated, {unwrap})\n")
    if set(names) & {"program", f"new{spec.name}", f"new{spec.name}With"}:
        raise SpecError(f"{spec.name}: method name conflicts with generated code")

    def in_subtree(path, root_path):
        if not root_path:
            return True
        return path == root_path or (len(path) > len(root_path) and path[:len(root_path)] == root_path)

    imported_models = ({model.name for path, model in compiler.receivers.items()
                        if in_subtree(path, self_path)
                        and not (path and path[0] in {"current", "$value"})}
                       | {model.name for path, model in compiler.list_models.items() if in_subtree(path, self_path)}
                       | compiler.union_refs)
    if root_model is not None:
        imported_models.add(root_model.name)
    imports = sorted(imported_models - {spec.name})
    import_lines = "".join(
        (f"import {{-# SOURCE #-}} qualified {name}\n"
         if root_model is not None and name == root_model.name else f"import qualified {name}\n")
        for name in imports)
    members = ["id :: ID"] + [f"{prop.name} :: {member_type(prop, models)}" for prop in spec.props]
    initializers, assignments = initialized_props(spec.props, models)
    fields_text = ", ".join(["id = identity", *assignments])
    with_constructor = ""
    with_name = f"new{spec.name}With"
    if spec.props:
        parameter_names = [f"arg_{prop.name}" for prop in spec.props]
        parameter_types = [member_type(prop, models) for prop in spec.props]
        with_fields = ", ".join(["id = identity", *(f"{prop.name} = arg_{prop.name}" for prop in spec.props)])
        with_constructor = (
            f"{with_name} :: {' -> '.join([*parameter_types, f'Proof {spec.name}'])}\n"
            f"{with_name} {' '.join(parameter_names)} = do\n"
            f"    identity <- newID\n"
            f"    pure {spec.name} {{{with_fields}}}\n\n"
        )
    exported = [f"{spec.name}(..)", f"new{spec.name}"]
    if spec.props:
        exported.append(with_name)
    program_block = ""
    if not local_only and root_model is None:
        exported.append("program")
        program_block = f"program :: [Step {spec.name}]\nprogram =\n    {code}\n\n"
    if not local_only:
        exported.extend(f"{spec.name}.{name}" for name in names)
    exports = ", ".join(exported)
    control_import = ""
    methods_text = "\n".join(methods)
    record_text = (f"{record(spec.name, members)}\n\nnew{spec.name} :: Proof {spec.name}\nnew{spec.name} = do\n"
                   f"    identity <- newID\n{initializers}    pure {spec.name} {{{fields_text}}}\n\n"
                   + with_constructor + program_block)
    body_text = record_text + methods_text
    path_items = []
    if methods:
        path_items.append("Paths")
    if "guardAssertion" in code or "guardAssertion" in methods_text:
        path_items.append("guardAssertion")
    paths_import = (f"import Verification.Paths ({', '.join(path_items)})\n" if path_items else "")
    steps_import = "import Verification.Steps\n" if (not local_only or "Value" in body_text or "Step" in body_text) else ""
    return (f"{{-# LANGUAGE OverloadedRecordDot #-}}\n\nmodule {spec.name} ({exports}) where\n\n{IMPORTS}\n"
            + import_lines
            + control_import
            + paths_import + steps_import + "\n"
            + body_text), compiler.entry_points


def process_source(spec, shared, models, entry_point):
    props = spec.props
    types = {}
    model_locals = {}
    for prop in props:
        token, model, leaves = process_local_info(prop, models)
        types[prop.name] = token
        if model is not None:
            model_locals[prop.name] = (model, leaves)
    members = [f"{prop.name} :: {haskell_type(types[prop.name], prop.line)}" for prop in props]
    local = record("Local", members) if members else "data Local = Local"
    initializers, assignments = initialized_props(props, models)
    initial_local = f"Local {{{', '.join(assignments)}}}" if assignments else "Local"

    def packed(token, source):
        if token in UNION_TYPES:
            return source
        return f"{VALUES[token][0]} {source}"

    binding_items = []
    for prop in props:
        if prop.name in model_locals:
            _, leaves = model_locals[prop.name]
            for relpath, token in leaves:
                key = key_path(("current", prop.name, *relpath))
                source = f"({f'initial_{prop.name}{access_path(relpath)}'})"
                binding_items.append(f"({json.dumps(key)}, {packed(token, source)})")
        else:
            token = types[prop.name]
            binding_items.append(
                f"({json.dumps('current.' + prop.name)}, {packed(token, 'initial_' + prop.name)})")
    bindings = ", ".join(binding_items)

    def unpack(token):
        function = VALUES[token][1]
        if function is None or function == "Prelude.id":
            return "(\\value -> value)"
        return f"VM.{function}"

    def leaf_value(local_name, relpath, token):
        key = key_path(("current", local_name, *relpath))
        source = f"({f'proc.locals.{local_name}{access_path(relpath)}'})"
        return f"maybe {source} {unpack(token)} (VM.completedLocal {json.dumps(key)} final)"

    def model_value(model, local_name, relpath=()):
        values = [leaf_value(local_name, (*relpath, "id"), "ID")]
        for prop in model.props:
            if prop.is_array:
                token = array_element_token(prop, models)
                count = prop.array_count
                elements = [leaf_value(local_name, (*relpath, prop.name, i), token)
                            for i in range(count)]
                values.append("[" + ", ".join(elements) + "]")
                continue
            child = local_model_for_prop(prop, models)
            if child is not None:
                values.append(model_value(child, local_name, (*relpath, prop.name)))
            else:
                token = normalize_type(prop.type_name)
                values.append(leaf_value(local_name, (*relpath, prop.name), token))
        return "(" + " ".join([f"{model.name}.{model.name}",
                               *(f"({value})" for value in values)]) + ")"

    completed_items = []
    for prop in props:
        if prop.name in model_locals:
            model, _ = model_locals[prop.name]
            completed_items.append(f"{prop.name} = {model_value(model, prop.name)}")
        else:
            token = types[prop.name]
            completed_items.append(f"{prop.name} = {leaf_value(prop.name, (), token)}")
    completed_fields = ", ".join(completed_items)
    completed_locals = f", locals = Local {{{completed_fields}}}" if completed_fields else ""

    imported_models = {shared.type_name}
    for prop in props:
        if prop.name in model_locals:
            pending = [model_locals[prop.name][0]]
            seen = set()
            while pending:
                model = pending.pop()
                if model.name in seen:
                    continue
                seen.add(model.name)
                imported_models.add(model.name)
                for child_prop in model.props:
                    child = local_model_for_prop(child_prop, models)
                    if child is not None:
                        pending.append(child)
        else:
            token = types[prop.name]
            if token in UNION_TYPES:
                imported_models.add(token)
    imports = "".join(f"import qualified {name}\n" for name in sorted(imported_models))
    return f"""{{-# LANGUAGE DataKinds #-}}
{{-# LANGUAGE FlexibleInstances #-}}
{{-# LANGUAGE MultiParamTypeClasses #-}}
{{-# LANGUAGE OverloadedRecordDot #-}}

module {spec.name} (Cursor(..), Local(..), {spec.name}(..), new{spec.name}, completeProc) where

{imports}import GHC.Records (HasField(..))
{IMPORTS}
import Verification.Steps (Cursor(..), {"Value(..), " if bindings else ""}start)
import qualified Verification.Steps as VM

{local}

{record(spec.name, ['id :: ID', f'steps :: [VM.Step {shared.type_name}.{shared.type_name}]', 'machine :: VM.Machine', 'locals :: Local'])}

instance HasField "cursor" {spec.name} Cursor where
    getField proc = proc.machine.cursor

completeProc :: {spec.name} -> VM.Machine -> {spec.name}
completeProc proc final = proc {{machine = final{completed_locals}}}

new{spec.name} :: Proof {spec.name}
new{spec.name} = do
    identity <- newID
{initializers}    pure {spec.name} {{id = identity, steps = {shared.type_name}.program, machine = start {entry_point} [{bindings}], locals = {initial_local}}}
"""


def scheduled_targets(line, keyword, slots, local=False):
    result = []
    for target in line.text.removeprefix(keyword + " ").split(","):
        match = re.fullmatch(r"([a-z][A-Za-z0-9_]*)" if local else r"global\.([a-z][A-Za-z0-9_]*)", target.strip())
        if not match or match[1] not in slots or slots[match[1]] in result:
            raise line.error(f"invalid or duplicate process: {target.strip()}")
        result.append(slots[match[1]])
    return result


def main_body(section, processes, slots, shared, shared_model, models, local=False, root_compiled=(),
              implicit_global=False):
    root_compiled = set(root_compiled)
    def process_local_types(spec):
        return {prop.name: normalize_type(prop.type_name) for prop in spec.props}
    process_locals = {name: process_local_types(spec) for name, spec in processes.items()}
    called_types = set()
    ref_imports = set()
    version = 0
    temp_counter = 0
    assertion_counter = 0
    write_counter = 0
    bindings = {"global": "global0"}
    local_types = {}
    local_versions = {}
    body = []
    assertions = []
    local_processes = {}
    started = set()
    guard_stack = []
    paths_by_model = model_paths(models, shared_model.name)
    ref_paths = {}
    path_prefix = () if implicit_global else (shared.field_name,)
    for owner_name, spec in models.items():
        owner_paths = paths_by_model.get(owner_name, [])
        if len(owner_paths) == 1:
            for ref in spec.refs:
                ref_paths[ref.name] = (*path_prefix, *owner_paths[0], *ref.path)

    def append_steps(steps):
        body.extend(f"    {step}" for step in steps)

    def main_pack(token, code):
        if token in UNION_TYPES or token in VALUE_OBJECTS:
            return code
        return f"(VM.{VALUES[token][0]} {code})"

    def add_assertion(predicate_code, line):
        nonlocal assertion_counter
        assertion_counter += 1
        expression_code = predicate_code
        for guard in reversed(guard_stack):
            expression_code = f"(guardAssertion {guard} {expression_code})"
        name = f"assertion{line.number}_{assertion_counter}"
        body.append(f"    let {name} = {expression_code}")
        assertions.append(name)
        return name

    def process_spec(name):
        return local_processes.get(name) or processes.get(name)

    def split_fields(expr):
        fields = []
        current = expr
        while current.kind == "field":
            fields.append(current.value)
            current = current.children[0]
        fields.reverse()
        return current, fields

    def is_shared_object_model(name):
        model = models.get(name)
        return (model is not None and model.entry is None and model.alias_size is None
                and model.variants is None)

    def resolve_entity(expr, line):
        root, fields = split_fields(expr)
        if root == Expr("name", "global"):
            if not fields:
                raise line.error("expected a field on global")
            if implicit_global:
                model = shared_model
                parts = fields
            else:
                if fields[0] != shared.field_name:
                    raise line.error(f"expected a field on global.{shared.field_name}")
                model = shared_model
                parts = fields[1:]
            code = bindings["global"] + "".join(f".{part}" for part in fields)
            segments = []
            final_prop = None
            final_token = None
            final_model = None
            if parts == ["id"]:
                return {"kind": "global", "code": f"({bindings['global']}).id", "fields": fields,
                        "segments": segments, "token": "ID", "prop": None, "model": None}
            for index, part in enumerate(parts):
                if model is None:
                    raise line.error(f"unknown property: {'.'.join(fields)}")
                prop = next((prop for prop in model.props if prop.name == part), None)
                if prop is None:
                    raise line.error(f"unknown property: {'.'.join(fields)}")
                segments.append((model.name, part))
                final_prop = prop
                final_token = normalize_type(prop.type_name)
                child = models.get(prop.type_name)
                child_model = (child is not None and child.entry is None
                               and child.alias_size is None and child.variants is None)
                if prop.is_array:
                    model = None
                elif child_model:
                    model = child
                    called_types.add(child.name)
                else:
                    model = None
                if index == len(parts) - 1:
                    final_model = model if (not prop.is_array and child_model) else None
                elif prop.is_array or model is None:
                    raise line.error(f"unsupported nested property in main(): {'.'.join(fields)}")
            return {"kind": "global", "code": code, "fields": fields, "segments": segments,
                    "token": final_token, "prop": final_prop, "model": final_model}
        if root.kind == "name" and root.value in process_locals:
            proc_name = root.value
            spec = process_spec(proc_name)
            if spec is None:
                raise line.error(f"unknown process: {proc_name}")
            if not fields:
                raise line.error(f"expected a field on process {proc_name}")
            if fields == ["id"]:
                return {"kind": "process", "proc_name": proc_name, "code": f"({bindings[proc_name]}).id",
                        "fields": fields, "segments": [], "token": "ID", "prop": None, "model": None,
                        "root_model": spec}
            base = f"({bindings[proc_name]}).locals"
            code = base + "".join(f".{part}" for part in fields)
            segments = []
            current_model = None
            final_prop = None
            final_token = None
            for index, part in enumerate(fields):
                if index == 0:
                    prop = next((item for item in spec.props if item.name == part), None)
                    if prop is None:
                        raise line.error(f"unknown process local: {part}")
                    struct = spec.name
                    current_model = None
                else:
                    if current_model is None:
                        raise line.error(f"unknown property: {proc_name}.{'.'.join(fields)}")
                    prop = next((item for item in current_model.props if item.name == part), None)
                    if prop is None:
                        raise line.error(f"unknown property: {proc_name}.{'.'.join(fields)}")
                    struct = current_model.name
                final_prop = prop
                final_token = normalize_type(prop.type_name)
                segments.append((struct, part))
                child = models.get(prop.type_name)
                child_model = (child is not None and child.entry is None
                               and child.alias_size is None and child.variants is None)
                if prop.is_array:
                    current_model = None
                elif child_model:
                    current_model = child
                    called_types.add(child.name)
                else:
                    current_model = None
                if index < len(fields) - 1 and (prop.is_array or current_model is None):
                    raise line.error(f"unsupported nested property in main(): {proc_name}.{'.'.join(fields)}")
            final_model = current_model if (not final_prop.is_array and current_model is not None
                                            and is_shared_object_model(final_prop.type_name)) else None
            return {"kind": "process", "proc_name": proc_name, "code": code,
                    "fields": fields, "segments": segments, "token": final_token,
                    "prop": final_prop, "model": final_model, "root_model": spec}
        return None

    def resolve_main_field(expr, compiler):
        field = expr.value
        base = expr.children[0]

        def local_chain(node):
            fields = []
            current = node
            while current.kind == "field":
                fields.append(current.value)
                current = current.children[0]
            fields.reverse()
            if current == Expr("name", "global"):
                if fields and fields[0] in process_locals:
                    name = fields[0]
                    return name, f"({compiler.bindings['global']}.{name})", fields[1:]
                return None
            if current.kind == "name" and current.value in process_locals:
                name = current.value
                return name, f"({compiler.bindings[name]})", fields
            return None

        local = local_chain(expr)
        if local is not None:
            proc_name, base_code, chain = local
            if not chain:
                raise compiler.line.error(f"unsupported field access in main(): {field}")
            if chain == ["id"]:
                return "ID", f"({base_code}.id)"
            prop = chain[0]
            token = process_locals[proc_name].get(prop)
            if token is None:
                raise compiler.line.error(f"unknown process field: {prop}")
            if len(chain) == 1:
                if token in VALUES:
                    return token, f"({base_code}.locals.{prop})"
                raise compiler.line.error(
                    f"main() must read a scalar field, not {proc_name}.{prop}")
            if len(chain) == 2 and chain[1] == "len":
                if token == "String":
                    return "Int", f"({base_code}.locals.{prop}.len)"
                raise compiler.line.error(
                    f"unsupported field access in main(): {proc_name}.{'.'.join(chain)}")
            model = models.get(token)
            if (model is None or model.entry is not None
                    or model.alias_size is not None or model.variants is not None):
                raise compiler.line.error(
                    f"unsupported field access in main(): {proc_name}.{'.'.join(chain)}")
            path_text = f"{base_code}.locals.{prop}"
            current_model = model
            called_types.add(current_model.name)
            for index, part in enumerate(chain[1:], start=1):
                if part == "id":
                    if index != len(chain) - 1:
                        raise compiler.line.error(
                            f"unsupported field access in main(): {proc_name}.{'.'.join(chain)}")
                    return "ID", f"({path_text}.id)"
                prop_decl = next((item for item in current_model.props if item.name == part), None)
                if prop_decl is None or prop_decl.is_array:
                    raise compiler.line.error(
                        f"unknown scalar field: {proc_name}.{'.'.join(chain)}")
                token = normalize_type(prop_decl.type_name)
                child = models.get(prop_decl.type_name)
                is_model = (child is not None and child.entry is None
                            and child.alias_size is None and child.variants is None)
                path_text += f".{part}"
                if index == len(chain) - 1:
                    if is_model or token not in VALUES:
                        raise compiler.line.error(
                            f"main() must read a scalar field, not {proc_name}.{'.'.join(chain)}")
                    return token, f"({path_text})"
                if is_model:
                    current_model = child
                    called_types.add(child.name)
                elif token == "String" and index == len(chain) - 2 and chain[index + 1] == "len":
                    return "Int", f"({path_text}.len)"
                else:
                    raise compiler.line.error(
                        f"unsupported field access in main(): {proc_name}.{'.'.join(chain)}")
        rooted = expr
        while rooted.kind == "field":
            rooted = rooted.children[0]
        if rooted == Expr("name", "global"):
            path = field_path(expr, compiler.line)
            code = [compiler.bindings["global"], *path]
            if implicit_global:
                if not path:
                    raise compiler.line.error("expected a field on global")
                if path == ["id"]:
                    return "ID", ".".join(code)
                parts = path
                model = shared_model
            else:
                if not path or path[0] != shared.field_name or len(path) < 2:
                    raise compiler.line.error(
                        f"main() must read a scalar field on global.{shared.field_name}")
                parts = path[1:]
                model = shared_model
            token = None
            for index, part in enumerate(parts):
                if model is None:
                    if token == "String" and part == "len" and index == len(parts) - 1:
                        return "Int", f"({'.'.join(code)})"
                    raise compiler.line.error(f"unsupported field access in main(): {part}")
                if part == "id":
                    if index != len(parts) - 1:
                        raise compiler.line.error(f"unsupported field access in main(): {field}")
                    return "ID", ".".join(code)
                prop = next((prop for prop in model.props if prop.name == part), None)
                if prop is None or prop.is_array:
                    raise compiler.line.error(f"unknown scalar field: {'.'.join(path)}")
                token = normalize_type(prop.type_name)
                child = models.get(prop.type_name)
                if (child is not None and child.entry is None
                        and child.alias_size is None and child.variants is None):
                    if index == len(parts) - 1:
                        raise compiler.line.error(
                            f"main() must read a scalar field, not global.{'.'.join(path)}")
                    model = child
                    called_types.add(child.name)
                else:
                    model = None
            if model is not None or token is None or token not in VALUES:
                raise compiler.line.error(f"unsupported field access in main(): {field}")
            return token, ".".join(code)
        token, base_code = compiler.compile(base)
        if token in REF_TYPES:
            info = REF_TYPES[token]
            target = models.get(info.target)
            if target is None:
                raise compiler.line.error(f"unknown reference target: {info.target}")
            if target.name != shared.type_name:
                ref_imports.add(target.name)
            prop = next((prop for prop in target.props if prop.name == field), None)
            if prop is None:
                raise compiler.line.error(f"unknown {target.name} field: {field}")
            if prop.is_array:
                raise compiler.line.error(f"reference field access requires a scalar field: {field}")
            result_token = normalize_type(prop.type_name)
            if (result_token not in VALUES or result_token in {"Unit", "ID"}
                    or result_token in REF_TYPES):
                raise compiler.line.error(f"unsupported reference field type: {prop.type_name}")
            list_path = ref_paths.get(token)
            if list_path is None:
                raise compiler.line.error(
                    f"reference {token} has no unique path from the shared root")
            list_access = compiler.bindings["global"] + "".join(f".{part}" for part in list_path)
            refined = f"(Prelude.fst (refineBy (>= 0) ({base_code})))"
            getter = f"(\\item -> item.{field})"
            return (result_token,
                    f"(Collections.selectAt {refined} (map {getter} {list_access}))")
        if token == "String" and field == "len":
            return "Int", f"({base_code}.len)"
        raise compiler.line.error(f"unsupported field access in main(): {field}")

    def compile_expression(expr, line):
        nonlocal temp_counter
        temp_counter += 1
        prefix = f"main_{temp_counter}_"
        compiler = InitializerCompiler(
            line, bindings, local_types, models, prefix=prefix,
            action_wrapper=lambda code: f"onPath ({code})",
            field_resolver=resolve_main_field,
            call_resolver=lambda call_expr, comp: resolve_main_call(call_expr, comp, line),
            index_resolver=lambda index_expr, comp: resolve_main_index(index_expr, comp, line))
        token, code = compiler.compile(expr)
        return token, code, compiler.steps

    def resolve_main_call(expr, compiler, line):
        callee, *args = expr.children
        if callee.kind != "field":
            return None
        receiver_expr = callee.children[0]
        method_name = callee.value
        if receiver_expr.kind == "name" and receiver_expr.value in UNION_TYPES:
            return None
        if method_name == "len" and not args:
            try:
                info = resolve_entity(receiver_expr, line)
            except SpecError:
                info = None
            if info is not None and info["model"] is not None and info["model"].list_like is not None:
                model = info["model"]
                prop = next((item for item in model.props if item.name == model.list_like), None)
                if prop is None or not isinstance(prop.array_count, int):
                    raise compiler.line.error(f"invalid list-like property on {model.name}")
                return "Int", f"({prop.array_count} :: IntToken)"
        try:
            token, code = compiler.compile(receiver_expr)
        except SpecError:
            token, code = None, None
        if token in UNION_TYPES:
            if args:
                raise compiler.line.error(f"union method {method_name} expects no arguments")
            if not method_name.startswith("to"):
                raise compiler.line.error(f"unknown union method: {method_name}")
            variant = canonical_union_variant(token, method_name[2:])
            if variant is None or not union_payload_variant(variant):
                raise compiler.line.error(f"{token} has no checked accessor {method_name}")
            called_types.add(token)
            predicate = f"(Atomic.asPredicate ({token}.is{variant} {code}))"
            add_assertion(predicate, line)
            return normalize_type(variant), f"({token}.to{variant} {code})"
        return None

    def resolve_main_index(expr, compiler, line):
        base_expr = expr.children[0]
        index_expr = expr.children[1]
        info = resolve_entity(base_expr, line)
        if info is None or info["model"] is None or info["model"].list_like is None:
            raise compiler.line.error("indexing requires a list-like object")
        model = info["model"]
        prop = next((item for item in model.props if item.name == model.list_like), None)
        if prop is None:
            raise compiler.line.error(f"invalid list-like property on {model.name}")
        element_token = array_element_token(prop, models)
        if element_token is None:
            raise compiler.line.error("list-like element type is not supported")
        index_token, index_code = compiler.compile(index_expr)
        if index_token != "Int" and index_token not in REF_TYPES:
            raise compiler.line.error(f"index expects Int, got {index_token}")
        list_code = f"{info['code']}.{prop.name}"
        return element_token, f"(Collections.selectAt {index_code} {list_code})"

    def field_path(expr, line):
        if expr.kind != "field":
            raise line.error("expected a field or method on global")
        if expr.children == (Expr("name", "global"),):
            return [expr.value]
        return [*field_path(expr.children[0], line), expr.value]

    def resolve_receiver(path, line):
        if implicit_global:
            if not path:
                raise line.error("expected a method on global")
            model = shared_model
            for field in path:
                prop = next((prop for prop in model.props if prop.name == field), None)
                if (prop is None or prop.is_array or prop.type_name not in models
                        or models[prop.type_name].entry is not None):
                    raise line.error(f"unknown property: {'.'.join(path)}")
                model = models[prop.type_name]
            return model
        if not path or path[0] != shared.field_name:
            raise line.error(f"expected a method on global.{shared.field_name}")
        model = shared_model
        for field in path[1:]:
            prop = next((prop for prop in model.props if prop.name == field), None)
            if prop is None or prop.type_name not in models:
                raise line.error(f"unknown property: {'.'.join(path)}")
            model = models[prop.type_name]
        return model

    def receiver_expression(current, path):
        return ".".join([current, *path])

    def update_expression(current, path, value):
        if not path:
            return value
        field, *rest = path
        if rest:
            nested = update_expression(f"{current}.{field}", rest, value)
        else:
            nested = value
        return f"{current} {{{field} = {nested}}}"

    def emit_call(line, expr, destination=None):
        nonlocal version
        if expr.kind != "call" or expr.children[0].kind != "field":
            raise line.error("expected a shared object method call")
        callee, *args = expr.children
        receiver_path = field_path(callee.children[0], line)
        receiver_model = resolve_receiver(receiver_path, line)
        methods = {method.name: method for method in map(signature, receiver_model.methods)}
        method = methods.get(callee.value)
        if method is None:
            raise line.error(f"unknown method: global.{'.'.join(receiver_path)}.{callee.value}")
        if len(args) != len(method.params):
            raise line.error(f"{method.name} expects {len(method.params)} arguments")
        if destination is not None and method.result == "Unit":
            raise line.error("a void method does not return a value")
        current = bindings["global"]
        argument_codes = []
        for arg, (_, expected) in zip(args, method.params):
            token, code, steps = compile_expression(arg, line)
            append_steps(steps)
            if token == "_NullRef" and expected in REF_TYPES:
                pass
            elif token != expected:
                raise line.error(f"{method.name} argument expects {expected}, got {token}")
            argument_codes.append(code)
        if implicit_global:
            call_path = [] if receiver_model.name in root_compiled else receiver_path
        else:
            call_path = receiver_path[:1] if receiver_model.name in root_compiled else receiver_path
        parameters = [receiver_expression(current, call_path), *argument_codes]
        argument = f"({', '.join(parameters)})" if args else parameters[0]
        version += 1
        receiver = f"receiver{version}"
        updated = f"_global{version}"
        module = (receiver_model.name
                  if implicit_global or receiver_model.name != shared.type_name else "SharedObject")
        body.append(f"    ({receiver}, {destination or '_'}) <- {module}.{method.name} {argument}")
        body.append(f"    let {updated} = {update_expression(current, call_path, receiver)}")
        bindings["global"] = updated
        called_types.add(receiver_model.name)
        return method.result

    def is_global_rooted(expr):
        if expr.kind == "call":
            if not expr.children or expr.children[0].kind != "field":
                return False
            expr = expr.children[0].children[0]
        root, _ = split_fields(expr)
        return root == Expr("name", "global")

    def assign_process_path(info, new_code, line):
        nonlocal write_counter
        proc_name = info["proc_name"]
        if proc_name in started:
            line.error(f"process local state is read-only after START: {proc_name}")
            raise line.error(f"process local state is read-only after START: {proc_name}")
        spec = info["root_model"]
        fields = info["fields"]
        segments = info["segments"]
        if not segments:
            raise line.error("expected a writable process local field")
        if info["prop"].is_array or info["model"] is not None:
            raise line.error("main() can only assign scalar or union process local fields")
        orig = bindings[proc_name]
        locals_code = f"({orig}).locals"
        updated_locals = new_code
        for index in range(len(segments) - 1, -1, -1):
            struct_name, field_name = segments[index]
            parent_access = locals_code + "".join(f".{seg[1]}" for seg in segments[:index])
            updated_locals = f"(({parent_access}) {{ {struct_name}.{field_name} = {updated_locals} }})"
        first_prop = next((p for p in spec.props if p.name == fields[0]), None)
        if first_prop is None:
            raise line.error(f"unknown process local: {fields[0]}")
        if len(fields) == 1:
            key = f"current.{fields[0]}"
        else:
            child = models.get(first_prop.type_name)
            if child is None:
                raise line.error(f"unknown process local model: {first_prop.type_name}")
            leaves = local_model_leaves(child, models)
            wanted = tuple(fields[1:])
            matches = [leaf for leaf, _ in leaves if leaf == wanted]
            if len(matches) != 1:
                raise line.error(f"unsupported process local path: {'.'.join(fields)}")
            key = "current." + ".".join((fields[0], *wanted))
        for struct_name, _ in segments[1:]:
            if struct_name != spec.name:
                called_types.add(struct_name)
        write_counter += 1
        local_versions[proc_name] = local_versions.get(proc_name, 0) + 1
        updated_var = f"value{local_versions[proc_name]}_{proc_name}"
        packed = main_pack(info["token"], new_code)
        body.append(f"    let {updated_var} = ({orig}) {{ {spec.name}.locals = {updated_locals}, "
                    f"{spec.name}.machine = VM.setInitialLocal {json.dumps(key)} {packed} (({orig}).machine) }}")
        bindings[proc_name] = updated_var

    def set_union_field(line, base_expr, method_name, arg_expr):
        info = resolve_entity(base_expr, line)
        if info is None or info["kind"] != "process":
            raise line.error("union setter requires a process local field in main()")
        if info["token"] not in UNION_TYPES:
            raise line.error(f"expected union field for {method_name}")
        union_name = info["token"]
        if not method_name.startswith("set"):
            raise line.error(f"unknown union method: {method_name}")
        variant = canonical_union_variant(union_name, method_name[3:])
        if variant is None or not union_payload_variant(variant):
            raise line.error(f"{union_name} has no setter {method_name}")
        arg_token, arg_code, steps = compile_expression(arg_expr, line)
        append_steps(steps)
        expected = normalize_type(variant)
        if arg_token != expected:
            raise line.error(f"{method_name} expects {expected}, got {arg_token}")
        called_types.add(union_name)
        index = UNION_TYPES[union_name].index(variant)
        union_code = f"(VM.VSum {index} {main_pack(arg_token, arg_code)})"
        assign_process_path(info, union_code, line)

    def compile_statements(statements, readonly=False):
        nonlocal version, temp_counter
        index = 0
        while index < len(statements):
            statement = statements[index]
            index += 1
            if isinstance(statement, Conditional):
                raise statement.line.error("uppercase IF is not allowed in main()")
            if isinstance(statement, LowerIf):
                line = statement.line
                token, code, steps = compile_expression(statement.condition, line)
                if token != "Bool":
                    raise line.error("lowercase if requires a Bool condition")
                if steps:
                    raise line.error("lowercase if condition must use static snapshot values")
                predicate = f"(Atomic.asPredicate {code})"
                saved_bindings = bindings.copy()
                saved_types = local_types.copy()
                guard_stack.append(predicate)
                compile_statements(statement.yes, readonly=True)
                guard_stack.pop()
                bindings.clear(); bindings.update(saved_bindings)
                local_types.clear(); local_types.update(saved_types)
                if statement.no:
                    saved_bindings = bindings.copy()
                    saved_types = local_types.copy()
                    guard_stack.append(f"(negatePredicate {predicate})")
                    compile_statements(statement.no, readonly=True)
                    guard_stack.pop()
                    bindings.clear(); bindings.update(saved_bindings)
                    local_types.clear(); local_types.update(saved_types)
                continue
            line = statement
            text = line.text
            if readonly:
                if not (text.startswith("let ") or (text.startswith("assert(") and text.endswith(")"))):
                    raise line.error(
                        "lowercase if body is read-only: only let, assert, and nested lowercase if are allowed")
            if text.startswith("let "):
                tuple_match = re.fullmatch(r"let\s+\((.+)\)\s*=\s*(.+)", text)
                if tuple_match:
                    if readonly:
                        raise line.error("lowercase if body is read-only")
                    names_text, source = tuple_match.groups()
                    subnames = [part.strip() for part in names_text.split(",")]
                    if len(subnames) < 2 or not all(re.fullmatch(r"[a-z][A-Za-z0-9_]*", part) for part in subnames):
                        raise line.error("invalid tuple destructuring")
                    if any(part in local_processes for part in subnames):
                        raise line.error("cannot rebind a process")
                    expr = expression(line, source)
                    if not (expr.kind == "call" and expr.children[0].kind == "field"):
                        raise line.error("tuple destructuring requires a method call")
                    local_versions["_tuple"] = local_versions.get("_tuple", 0) + 1
                    tuple_var = f"value{local_versions['_tuple']}_tuple"
                    result_type = emit_call(line, expr, tuple_var)
                    if not isinstance(result_type, tuple) or len(result_type) != len(subnames):
                        raise line.error(f"expected {len(subnames)} return values, got {result_type}")
                    subvars = []
                    for part, token in zip(subnames, result_type):
                        local_versions[part] = local_versions.get(part, 0) + 1
                        generated_sub = f"value{local_versions[part]}_{part}"
                        subvars.append(generated_sub)
                        bindings[part] = generated_sub
                        local_types[part] = token
                    body.append(f"    let ({', '.join(subvars)}) = {tuple_var}")
                    continue
                match = re.fullmatch(r"let\s+([a-z][A-Za-z0-9_]*)\s*=\s*(.+)", text)
                if not match or match[1] == "global":
                    raise line.error("expected a local binding with let")
                name, source = match.groups()
                expr = expression(line, source)
                if name in local_processes:
                    raise line.error(f"cannot rebind a process: {name}")
                local_versions[name] = local_versions.get(name, 0) + 1
                generated = f"value{local_versions[name]}_{name}"
                constructor = re.fullmatch(r"new([A-Z][A-Za-z0-9_]*)\s*\(\s*\)", source)
                process = models.get(constructor[1]) if constructor else None
                if process is not None and process.entry is not None:
                    if readonly:
                        raise line.error("lowercase if body is read-only")
                    if not local:
                        raise line.error("local processes require a shared-only globals section")
                    local_processes[name] = process
                    process_locals[name] = process_local_types(process)
                    body.append(f"    {generated} <- onPath {process.name}.new{process.name}")
                elif expr.kind == "name" and expr.value in local_processes:
                    raise line.error("use the original process name instead of a process alias")
                elif expr.kind == "call" and expr.children[0].kind == "field" and is_global_rooted(expr):
                    if readonly:
                        raise line.error("lowercase if body is read-only")
                    token = emit_call(line, expr, generated)
                    local_types[name] = token
                else:
                    token, value, steps = compile_expression(expr, line)
                    if readonly and steps:
                        raise line.error("lowercase if body must use static snapshot values")
                    append_steps(steps)
                    body.append(f"    let {generated} = {value}")
                    local_types[name] = token
                bindings[name] = generated
                continue
            if text.startswith("START "):
                if readonly:
                    raise line.error("lowercase if body is read-only")
                available = {name: name for name in local_processes} if local else slots
                targets = scheduled_targets(line, "START", available, local)
                join = statements[index] if index < len(statements) else None
                if join is None or isinstance(join, (Conditional, LowerIf)) or not join.text.startswith("JOIN "):
                    raise line.error("START must be followed immediately by JOIN")
                index += 1
                if set(targets) != set(scheduled_targets(join, "JOIN", available, local)):
                    raise join.error("START and JOIN must target the same processes")
                current = bindings["global"]
                version += 1
                updated_global = f"_global{version}" if local else f"global{version}"
                bindings["global"] = updated_global
                if local:
                    if started.intersection(targets):
                        raise line.error("a process may only be started once")
                    started.update(targets)
                    members = ", ".join(f"({json.dumps(name)}, ScheduledProc {value}.id {value}.steps {value}.machine)"
                                        for name in local_processes for value in [bindings[name]])
                    labels = ", ".join(map(json.dumps, targets))
                    scheduled = f"scheduled{version}"
                    body.append(f"    {scheduled} <- scheduleWithLimit maxSteps [{labels}] (ScheduleState {current} [{members}])")
                    body.append(f"    let {updated_global} = {scheduled}.sharedGlobal")
                    for name in targets:
                        local_versions[name] = local_versions.get(name, 0) + 1
                        generated = f"_value{local_versions[name]}_{name}"
                        body.append(f"    let {generated} = {local_processes[name].name}.completeProc {bindings[name]} "
                                    f"(getProc {json.dumps(name)} {scheduled}).machine")
                        bindings[name] = generated
                else:
                    body.append(f"    {updated_global} <- scheduleWithLimit maxSteps [{', '.join(targets)}] {current}")
                continue
            if match := re.fullmatch(r"assert\((.*)\)", text):
                call = expression(line)
                if call.kind != "call" or call.children[0] != Expr("name", "assert") or len(call.children) != 2:
                    raise line.error("expected assert(condition)")
                token, code, steps = compile_expression(call.children[1], line)
                append_steps(steps)
                if token != "Bool":
                    raise line.error(f"assert expects a Bool expression, got {token}")
                add_assertion(f"(Atomic.asPredicate {code})", line)
                continue
            if readonly:
                raise line.error(
                    "lowercase if body is read-only: only let, assert, and nested lowercase if are allowed")
            assign_match = re.fullmatch(
                r"((?:[a-z][A-Za-z0-9_]*)(?:\.[a-z][A-Za-z0-9_]*)+)\s*=(?!=)\s*(.+)", text)
            if assign_match:
                lhs_text, rhs_text = assign_match.groups()
                lhs_expr = expression(line, lhs_text)
                info = resolve_entity(lhs_expr, line)
                if info is None or info["kind"] != "process":
                    raise line.error("main() assignment supports only process local fields")
                rhs_token, rhs_code, steps = compile_expression(expression(line, rhs_text), line)
                append_steps(steps)
                expected = info["token"]
                if rhs_token == "_NullRef" and expected in REF_TYPES:
                    rhs_code = "(-1)"
                    rhs_token = expected
                if info["model"] is not None or expected not in VALUES:
                    raise line.error("main() can only assign scalar or union process local fields")
                if rhs_token != expected:
                    raise line.error(f"expected {expected} for {lhs_text}, got {rhs_token}")
                assign_process_path(info, rhs_code, line)
                continue
            expr = expression(line)
            if (expr.kind == "call" and expr.children[0].kind == "field"
                    and expr.children[0].value in {"setInt", "setString"}):
                callee = expr.children[0]
                args = expr.children[1:]
                if len(args) != 1:
                    raise line.error(f"{callee.value} expects one argument")
                set_union_field(line, callee.children[0], callee.value, args[0])
                continue
            if is_global_rooted(expr):
                emit_call(line, expr)
                continue
            raise line.error("unsupported statement in main()")

    statements, end = method_block(section.body, 0) if section.body else ([], 0)
    if end != len(section.body):
        raise section.body[end].error("unexpected ELSE/else or indentation in main()")
    compile_statements(statements)
    body.append(f"    pure [{', '.join(assertions)}]")
    return "\n".join(body), called_types, local_processes, ref_imports

def verification_sections(path):
    blocks = sections(path)
    atomic = []
    if blocks and blocks[0].header.text == "atomic:":
        atomic = blocks[0].flat_body()
        blocks = blocks[1:]
    if not blocks or blocks[0].header.text not in {"globals:", "global:"}:
        raise SpecError(f"{path}: expected optional atomic section, globals, then main() or scenario")
    globals_ = fields(blocks[0])
    blocks = blocks[1:]
    refs = ()
    if blocks and blocks[0].header.text == "refs:":
        refs = parse_refs(blocks[0])
        blocks = blocks[1:]
    if [block.header.text for block in blocks] == ["main():"]:
        return atomic, globals_, refs, [(None, blocks[0])]
    if [block.header.text for block in blocks] != ["scenario:"]:
        raise SpecError(f"{path}: expected optional atomic section, globals, then main() or scenario")
    scenarios = []
    names = set()
    for line in blocks[0].flat_body():
        name = line.text
        if not re.fullmatch(r"[a-z][A-Za-z0-9_]*", name) or name in names:
            raise line.error(f"invalid or duplicate scenario: {name}")
        names.add(name)
        source = path.parent / "__verify__" / f"{name}.spec"
        scene = sections(source)
        if [block.header.text for block in scene] != ["main():"]:
            raise SpecError(f"{source}: expected a single main() section")
        scenarios.append((name, scene[0]))
    if not scenarios:
        raise blocks[0].header.error("expected at least one scenario")
    return atomic, globals_, refs, scenarios


def atomic_registry(lines, models):
    registered = {}
    for line in lines:
        wildcard = re.fullmatch(r"([A-Z][A-Za-z0-9_]*)\.\*", line.text)
        grouped = re.fullmatch(r"([A-Z][A-Za-z0-9_]*)\.\{(.+)\}", line.text)
        single = re.fullmatch(r"([A-Z][A-Za-z0-9_]*)\.([a-z][A-Za-z0-9_]*)", line.text)
        if not (wildcard or grouped or single):
            raise line.error("expected Type.*, Type.method, or Type.{method, method}")
        name = (wildcard or grouped or single)[1]
        if name in models and models[name].entry is not None:
            raise line.error(f"cannot register a process type as atomic: {name}")
        if name not in ATOMIC_PRIMITIVES and name not in models:
            raise line.error(f"unknown atomic type: {name}")
        if wildcard:
            if name in registered:
                raise line.error(f"duplicate or overlapping atomic declaration: {name}")
            registered[name] = None
            continue
        if name not in models:
            raise line.error(f"method-specific atomic declarations require a model type: {name}")
        methods = [single[2]] if single else [method.strip() for method in grouped[2].split(",")]
        if not methods or any(not re.fullmatch(r"[a-z][A-Za-z0-9_]*", method) for method in methods):
            raise line.error("expected lowercase method names in an atomic declaration")
        if len(set(methods)) != len(methods):
            raise line.error(f"duplicate atomic method on {name}: {', '.join(methods)}")
        available = {signature(section).name for section in models[name].methods}
        unknown = sorted(set(methods) - available)
        if unknown:
            raise line.error(f"unknown method on {name}: {', '.join(unknown)}")
        if name not in registered:
            registered[name] = set()
        if registered[name] is None:
            raise line.error(f"atomic declaration overlaps wildcard: {name}")
        duplicates = sorted(set(methods) & registered[name])
        if duplicates:
            raise line.error(f"duplicate atomic method on {name}: {', '.join(duplicates)}")
        registered[name].update(methods)
    return registered


def local_scheduler(shared):
    if shared.field_name is None:
        get_shared = f"getShared state = state.sharedGlobal"
        set_shared = f"setShared object state = state {{sharedGlobal = object}}"
    else:
        get_shared = f"getShared state = state.sharedGlobal.{shared.field_name}"
        set_shared = f"setShared object state = state {{sharedGlobal = state.sharedGlobal {{{shared.field_name} = object}}}}"
    return f"""type ProcSlot = String

data ScheduledProc = ScheduledProc {{id :: ID, steps :: [VM.Step {shared.type_name}], machine :: VM.Machine}}

data ScheduleState = ScheduleState {{sharedGlobal :: Global, processes :: [(ProcSlot, ScheduledProc)]}}

getProc :: ProcSlot -> ScheduleState -> ScheduledProc
getProc slot state = maybe (error ("Unknown process: " ++ slot)) Prelude.id (lookup slot state.processes)

setProc :: ProcSlot -> ScheduledProc -> ScheduleState -> ScheduleState
setProc slot proc state = state {{processes = [(name, if name Prelude.== slot then proc else previous) | (name, previous) <- state.processes]}}

schedulerSlots :: ScheduleState -> [ProcSlot]
schedulerSlots state = map fst state.processes

slotName :: ProcSlot -> String
slotName = Prelude.id

getShared :: ScheduleState -> {shared.type_name}
{get_shared}

setShared :: {shared.type_name} -> ScheduleState -> ScheduleState
{set_shared}

finishProc :: ScheduledProc -> VM.Machine -> ScheduledProc
finishProc proc final = proc {{machine = final}}"""


def legacy_scheduler(shared, process_type, slots):
    get_slots = "\n".join(f"getProc {slot} global = global.{name}" for name, slot in slots.items())
    set_slots = "\n".join(f"setProc {slot} proc global = global {{{name} = proc}}" for name, slot in slots.items())
    return f"""data ProcSlot = {' | '.join(slots.values())} deriving (Show)

getProc :: ProcSlot -> Global -> {process_type}
{get_slots}

setProc :: ProcSlot -> {process_type} -> Global -> Global
{set_slots}

allSlots :: [ProcSlot]
allSlots = [{', '.join(slots.values())}]

schedulerSlots :: Global -> [ProcSlot]
schedulerSlots _ = allSlots

slotName :: ProcSlot -> String
slotName = show

getShared :: Global -> {shared.type_name}
getShared global = global.{shared.field_name}

setShared :: {shared.type_name} -> Global -> Global
setShared object global = global {{{shared.field_name} = object}}"""


def validate_process_locals(processes, path, models):
    for spec in processes:
        for prop in spec.props:
            process_local_info(prop, models)
    if len(processes) < 2:
        return
    def declaration(spec):
        return [(prop.name, prop.type_name, prop.initializer) for prop in spec.props]
    baseline = processes[0]
    expected = declaration(baseline)
    for spec in processes[1:]:
        if declaration(spec) != expected:
            raise SpecError(f"{path}: all process types must declare identical locals; "
                            f"{baseline.name} and {spec.name} differ")


def main_source(path, globals_, scenarios, models, template, replay_object, root_compiled=(),
                implicit_global=False):
    if implicit_global:
        shared = SharedRoot("Global", None)
        shared_model = models["Global"]
        processes = {}
        process_types = set()
        local = True
        slots = {}
        members = ""
        initializers = ""
        assignments = ""
        shared_field = shared
        global_definition = ""
        shared_import = "import Global (Global(..), newGlobal)"
    else:
        for field in globals_:
            if field.type_name not in models:
                raise field.line.error(f"unknown model: {field.type_name}")
            expected = Expr("call", children=(Expr("name", f"new{field.type_name}"),))
            if field.initializer != expected:
                raise field.line.error(f"expected new{field.type_name}()")
        shared_fields = [field for field in globals_ if models[field.type_name].entry is None]
        processes = {field.name: models[field.type_name] for field in globals_ if models[field.type_name].entry is not None}
        process_types = {spec.name for spec in processes.values()}
        if len(shared_fields) != 1 or len(process_types) > 1:
            raise SpecError(f"{path}: expected one shared object and at most one global process type")
        local = not processes
        if scenarios[0][0] is not None and not local:
            raise SpecError(f"{path}: scenario globals must not contain processes")
        slots = {name: name[:1].upper() + name[1:] for name in processes}
        members = ["id :: ID"] + [f"{field.name} :: {field.type_name}" for field in globals_]
        initializers = "\n".join(f"    initial_{field.name} <- new{field.type_name}" for field in globals_)
        assignments = ", ".join(["id = identity", *(f"{field.name} = initial_{field.name}" for field in globals_)])
        shared_field = shared_fields[0]
        shared = SharedRoot(shared_field.type_name, shared_field.name)
        shared_model = models[shared.type_name]
        global_definition = (
            f"{record('Global', members)}\n\n"
            f"newGlobal :: Proof Global\n"
            f"newGlobal = do\n"
            f"    identity <- newID\n"
            f"{initializers}\n"
            f"    pure Global {{{assignments}}}"
        )
        shared_import = f"import {shared.type_name} ({shared.type_name}(..), new{shared.type_name})"
    scene_bodies, called_types, trace_slots = [], set(), set(slots.values())
    for name, section in scenarios:
        body, calls, local_processes, ref_imports = main_body(
            section, processes, slots, shared, shared_model, models, local, root_compiled,
            implicit_global=implicit_global)
        scene_bodies.append((name, body))
        called_types.update(calls)
        called_types.update(ref_imports)
        process_types.update(spec.name for spec in local_processes.values())
        trace_slots.update(local_processes)
    active_processes = [models[name] for name in sorted(process_types)]
    validate_process_locals(active_processes, path, models)
    if local:
        process_import = "".join(f"import qualified {name}\n" for name in sorted(process_types))
        scheduler = local_scheduler(shared)
        scheduler_state, complete_proc = "ScheduleState", "finishProc"
    else:
        process_type = next(iter(process_types))
        local_import = "Local(..), " if models[process_type].props else ""
        process_import = (f"import {process_type} ({local_import}{process_type}(..), completeProc, new{process_type})\n")
        scheduler = legacy_scheduler(shared, process_type, slots)
        scheduler_state, complete_proc = "Global", "completeProc"

    scenario_functions = ""
    body = "    global0 <- onPath newGlobal\n"
    if scene_bodies[0][0] is None:
        body += scene_bodies[0][1]
    else:
        alternatives = ",\n        ".join(f'({json.dumps("scenario:" + name)}, scenario_{name} maxSteps global0)'
                                        for name, _ in scene_bodies)
        body += f"    chooseStep\n        [ {alternatives}\n        ]"
        scenario_functions = "\n\n".join(f"scenario_{name} :: Int -> Global -> Paths [Predicate]\n"
                                          f"scenario_{name} {'maxSteps' if 'maxSteps' in scene_body else '_maxSteps'} "
                                          f"{'global0' if 'global0' in scene_body else '_global0'} = do\n{scene_body}"
                                          for name, scene_body in scene_bodies)
    trace_statements = ",\n      ".join(
        f"({json.dumps(f'{slot}:{line.path.name}:{line.number}:')}, "
        f"{json.dumps(f'{slot}: {line.text}  ({line.path.name}:{line.number})', ensure_ascii=False)})"
        for slot in sorted(trace_slots)
        for spec in models.values()
        for method in (spec.methods if spec.entry is None else [spec.entry])
        for line in method.body)
    imports = []
    if not implicit_global and shared.type_name in called_types:
        imports.append(f"import qualified {shared.type_name} as SharedObject")
    imports.extend(f"import qualified {type_name} as {type_name}"
                   for type_name in sorted(called_types - {shared.type_name}))
    shared_method_import = "\n".join(imports) + ("\n" if imports else "")
    id_import = "ID" if implicit_global else "ID, newID"
    main = template.substitute(shared_type=shared.type_name,
                               id_import=id_import,
                               shared_import=shared_import,
                               shared_method_import=shared_method_import,
                               process_import=process_import,
                               global_definition=global_definition,
                               scheduler_declarations=scheduler, scheduler_state=scheduler_state,
                               complete_proc=complete_proc, scenario_functions=scenario_functions,
                               scenario_names=json.dumps([name for name, _ in scene_bodies if name is not None]),
                               guard_import="guardAssertion, " if "guardAssertion " in body + scenario_functions else "",
                               trace_statements=trace_statements, body=body,
                               max_steps_param="maxSteps" if "maxSteps" in body + scenario_functions else "_maxSteps",
                               replay_object=json.dumps(shlex.quote(str(replay_object)), ensure_ascii=False))
    return main, shared, active_processes

def executable_package(output_dir, modules):
    other_modules = ", ".join(sorted(set(modules) - {"Main"}))
    (output_dir / "m3-xv6-generated.cabal").write_text(f"""cabal-version: 2.4
name: m3-xv6-generated
version: 0.1.0.0
build-type: Simple

executable m3-xv6-proof
    main-is: Main.hs
    other-modules: {other_modules}
    build-depends: base >= 4.16 && < 5, directory >= 1.3 && < 1.4, m3-xv6-proof
    default-language: Haskell2010
    ghc-options: -Wall
""", encoding="utf-8")
    library = Path(__file__).resolve().parents[1] / "m3-xv6-proof.cabal"
    executable = output_dir.resolve() / "m3-xv6-generated.cabal"
    packages = ",\n          ".join(json.dumps(str(path), ensure_ascii=False) for path in (library, executable))
    (output_dir / "cabal.project").write_text(f"packages: {packages}\n", encoding="utf-8")


def discover_specs(initial_paths):
    discovered = []
    seen = set()
    visiting = set()

    def visit(path):
        path = path.resolve()
        if path in seen:
            return
        if path in visiting:
            raise SpecError(f"{path}: circular spec import")
        if not path.is_file():
            raise SpecError(f"{path}: imported spec does not exist")
        visiting.add(path)
        for imported in spec_imports(path):
            visit(path.parent / imported)
        visiting.remove(path)
        seen.add(path)
        discovered.append(path)

    for path in initial_paths:
        visit(path)
    return discovered


def signature_type_names(section):
    match = re.fullmatch(rf"[a-z][A-Za-z0-9_]*\s*\(([^()]*)\)\s*(?:->\s*(.+))?:\s*", section.header.text)
    if not match:
        return set()
    parameters, result = match.groups()
    names = set()
    for parameter in parameters.split(",") if parameters.strip() else []:
        parameter_match = re.fullmatch(rf"\s*[a-z][A-Za-z0-9_]*\s*:\s*({IDENTIFIER})\s*", parameter)
        if parameter_match:
            names.add(parameter_match[1])
    if result:
        text = result.strip()
        if text.startswith("(") and text.endswith(")"):
            for part in text[1:-1].split(","):
                part = part.strip()
                if re.fullmatch(IDENTIFIER, part):
                    names.add(part)
        elif re.fullmatch(IDENTIFIER, text):
            names.add(text)
    return names


def shared_reachable_models(models, root_name):
    reachable = set()
    if root_name is None:
        return reachable

    def visit(name):
        spec = models.get(name)
        if (spec is None or name in reachable or spec.entry is not None
                or spec.alias_size is not None or spec.variants is not None):
            return
        reachable.add(name)
        for prop in spec.props:
            visit(prop.type_name)

    visit(root_name)
    return reachable


def model_paths(models, root_name):
    paths = {}
    if root_name is None:
        return paths

    def visit(model_name, path, ancestors):
        if model_name in ancestors:
            return
        paths.setdefault(model_name, []).append(path)
        spec = models.get(model_name)
        if spec is None or spec.entry is not None or spec.alias_size is not None:
            return
        for prop in spec.props:
            if prop.is_array:
                continue
            child = models.get(prop.type_name)
            if child is not None and child.entry is None and child.alias_size is None:
                visit(child.name, (*path, prop.name), ancestors | {model_name})

    visit(root_name, (), set())
    return paths


def register_refs(models, root_name):
    paths_by_model = model_paths(models, root_name)
    for model_name, spec in models.items():
        for ref in spec.refs:
            target = models.get(ref.target)
            if target is None:
                matches = [candidate for candidate in models.values()
                           if candidate.name.casefold() == ref.target.casefold()]
                target = matches[0] if len(matches) == 1 else None
            if target is None or target.entry is not None:
                raise ref.line.error(f"unknown reference target model: {ref.target}")
            owner_paths = paths_by_model.get(spec.name, [])
            if len(owner_paths) != 1:
                raise ref.line.error(
                    f"reference owner {spec.name} has no unique path from {root_name}")
            owner_path = owner_paths[0]
            current = spec
            for index, field_name in enumerate(ref.path):
                prop = next((prop for prop in current.props if prop.name == field_name), None)
                if prop is None:
                    raise ref.line.error(f"unknown reference parent field: {'.'.join(ref.path)}")
                last = index == len(ref.path) - 1
                if last:
                    if not prop.is_array:
                        raise ref.line.error("ListItemRef parent must be an object list field")
                    element = models.get(prop.type_name)
                    if element is None or element.alias_size is not None:
                        raise ref.line.error("ListItemRef parent must be a list of object models")
                    if element.name != target.name:
                        raise ref.line.error(
                            f"ListItemRef target {ref.target} does not match list element {element.name}")
                else:
                    if prop.is_array:
                        raise ref.line.error("ListItemRef parent path cannot traverse a list")
                    child = models.get(prop.type_name)
                    if child is None or child.entry is not None:
                        raise ref.line.error(f"unknown reference parent field: {'.'.join(ref.path)}")
                    current = child
            if (ref.name in TYPES or ref.name in STRING_TYPES or ref.name in REF_TYPES
                    or ref.name in models):
                raise ref.line.error(f"duplicate or reserved reference type: {ref.name}")
            register_ref_type(ref.name, target.name, spec.name, ref.path, ref.index_type)


def translate(source_dir, output_dir, template_dir, build_executable=False, verify_path=None):
    source_dir = source_dir.resolve()
    entry = (verify_path or source_dir / "__verify__.spec").resolve()
    models = {}
    if not entry.is_file():
        raise SpecError(f"{entry}: missing entry spec")
    atomic_lines, globals_, entry_refs, scenarios = verification_sections(entry)
    scene_paths = {section.header.path for _, section in scenarios}
    local_types = {
        match[1]
        for _, section in scenarios for line in section.body
        if (match := re.fullmatch(r"let\s+[a-z][A-Za-z0-9_]*\s*=\s*new([A-Z][A-Za-z0-9_]*)\s*\(\s*\)", line.text))
        and f"new{match[1]}" not in CONSTRUCTORS
    }
    library_specs = Path(__file__).resolve().parents[1] / "sync"
    paths = discover_specs([entry, *sorted(scene_paths), *sorted(source_dir.glob("*.spec")),
                            *sorted(library_specs.glob("*.spec"))])
    for path in paths:
        if path == entry or path in scene_paths:
            continue
        name = module_name(path)
        if name == "Main":
            continue
        if name in models:
            raise SpecError(f"{path}: duplicate module name: {name}")
        models[name] = model(path, name)
    # A spec's declared type spelling is authoritative, e.g. spinlock.spec -> SpinLock.
    requested = {field.type_name for field in globals_} | local_types
    requested.update(prop.type_name for spec in models.values() for prop in spec.props)
    for spec in models.values():
        for section in [*spec.methods, *([spec.entry] if spec.entry else [])]:
            requested.update(signature_type_names(section))
            for line in section.body:
                for match in re.finditer(r"\bnew([A-Z][A-Za-z0-9_]*)\s*\(", line.text):
                    requested.add(match.group(1))
    renamed = {}
    for name, spec in models.items():
        spellings = {kind for kind in requested if kind.casefold() == name.casefold()}
        if len(spellings) > 1:
            raise SpecError(f"ambiguous type spelling for {name}: {sorted(spellings)}")
        canonical = next(iter(spellings), name)
        if (not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", canonical)
                or canonical in TYPES or canonical in ATOMIC_PRIMITIVES
                or canonical in {"Main", "Global"}):
            raise SpecError(f"invalid or reserved model type: {canonical}")
        if canonical in renamed:
            raise SpecError(f"duplicate model type: {canonical}")
        renamed[canonical] = replace(spec, name=canonical)
    models = renamed
    for name, spec in models.items():
        size = element_size(spec)
        if size is not None:
            register_string_type(name, size)
    canonical_types = {name.casefold(): name for name in models}
    globals_ = [replace(field, type_name=canonical_types.get(field.type_name.casefold(), field.type_name))
                for field in globals_]
    process_globals = [field for field in globals_
                       if not field.is_array and field.type_name in models
                       and models[field.type_name].entry is not None]
    process_field_names = {field.name for field in process_globals}
    shared_globals = [field for field in globals_ if field.name not in process_field_names]
    single_root = (not process_globals and len(shared_globals) == 1
                   and not shared_globals[0].is_array
                   and shared_globals[0].type_name in models
                   and models[shared_globals[0].type_name].entry is None)
    implicit_global = not process_globals and not single_root
    if implicit_global:
        if not shared_globals:
            raise SpecError(f"{entry}: globals must declare at least one shared field")
        if "Global" in models:
            raise SpecError(f"{entry}: Global is reserved for the implicit shared state")
        models["Global"] = Model("Global", list(shared_globals), [], None, refs=entry_refs)
        root_name = "Global"
    else:
        root_candidates = [field.type_name for field in globals_
                           if field.type_name in models and models[field.type_name].entry is None]
        root_name = root_candidates[0] if len(root_candidates) == 1 else None
        if entry_refs:
            if root_name is None:
                raise SpecError(f"{entry}: refs require a unique shared root")
            root_spec = models[root_name]
            models[root_name] = replace(root_spec, refs=(*root_spec.refs, *entry_refs))
    register_refs(models, root_name)
    atomic_types = atomic_registry(atomic_lines, models)
    value_constructors = set()
    for spec in models.values():
        for section in [*spec.methods, *([spec.entry] if spec.entry else [])]:
            for line in section.body:
                for match in re.finditer(r"\bnew([A-Z][A-Za-z0-9_]*)\s*\(", line.text):
                    name = match.group(1)
                    if (name in models and models[name].entry is None
                            and models[name].alias_size is None and models[name].variants is None):
                        value_constructors.add(name)
    needed = ({"Global"} if implicit_global else {field.type_name for field in globals_}) | local_types
    todo = list(needed)
    for name in value_constructors:
        if name not in needed:
            needed.add(name)
            todo.append(name)
    while todo:
        name = todo.pop()
        if name not in models:
            raise SpecError(f"{entry}: unknown model: {name}")
        for prop in models[name].props:
            if prop.type_name not in TYPES and prop.type_name not in needed:
                needed.add(prop.type_name)
                todo.append(prop.type_name)
        for section in [*models[name].methods, *([models[name].entry] if models[name].entry else [])]:
            for type_name in signature_type_names(section):
                if type_name not in TYPES and type_name not in needed:
                    needed.add(type_name)
                    todo.append(type_name)
    models = {name: spec for name, spec in models.items() if name in needed}
    string_types = {name: element_size(spec) for name, spec in models.items() if element_size(spec) is not None}
    for name, size in string_types.items():
        register_string_type(name, size)
    unions = {name: spec.variants for name, spec in models.items() if spec.variants is not None}
    for name, variants in unions.items():
        register_union_type(name, variants)
    root_compiled = set()
    paths_by_model = {}
    shared_reachable = shared_reachable_models(models, root_name)
    value_objects = {name for name in value_constructors
                     if name in models and name not in string_types
                     and name not in unions and name not in shared_reachable}
    for name in value_objects:
        register_value_object(name, [(prop.name, normalize_type(prop.type_name))
                                     for prop in models[name].props])
    local_only_models = {name for name, spec in models.items()
                         if spec.entry is None and name not in string_types
                         and name not in unions and name not in shared_reachable
                         and name not in value_objects}
    if root_name is not None:
        paths_by_model = model_paths(models, root_name)
        for name, spec in models.items():
            if (name == root_name or spec.entry is not None or name in string_types
                    or name in unions or name in value_objects):
                continue
            if name in local_only_models or not uses_global(spec):
                continue
            paths = paths_by_model.get(name, [])
            if len(paths) != 1:
                raise SpecError(f"{name}: global access requires a unique path from the root {root_name}")
            root_compiled.add(name)
    template = Template((template_dir / "Main.hs.in").read_text(encoding="utf-8"))
    main, shared, processes = main_source(entry, globals_, scenarios, models, template, source_dir,
                                          root_compiled, implicit_global=implicit_global)
    points = {line: number for number, line in enumerate(
        (line for spec in models.values() for method in [*spec.methods, *([spec.entry] if spec.entry else [])] for line in method.body
         if re.fullmatch(r"IF\s+(.+):", line.text)), 1)}
    outputs = {}
    entry_points = {}
    current_locals = ({prop.name: normalize_type(prop.type_name) for prop in processes[0].props}
                      if processes else {})
    root_model = models[root_name] if root_name is not None else None
    for name, spec in models.items():
        if spec.entry is None and name not in string_types and name not in unions and name not in value_objects:
            is_root = name == shared.type_name
            is_root_compiled = name in root_compiled
            is_local_only = name in local_only_models
            procs = processes if (is_root or is_root_compiled) else ()
            self_path = paths_by_model.get(name, [()])[0] if is_root_compiled else ()
            outputs[name], entries = object_source(spec, models, points, procs, shared,
                                                   atomic_types,
                                                   current_locals if (is_root or is_root_compiled) else {},
                                                   self_path=self_path,
                                                   root_model=root_model if is_root_compiled else None,
                                                   local_only=is_local_only,
                                                   collect_value_objects=(is_root or is_root_compiled))
            entry_points.update(entries)
    for name, variants in unions.items():
        outputs[name] = union_source(name, variants)
    for process in processes:
        outputs[process.name] = process_source(process, shared, models, entry_points[process.name])
    outputs["Main"] = main
    output_dir.mkdir(parents=True, exist_ok=True)
    if root_compiled:
        boot_path = output_dir / f"{root_name}.hs-boot"
        boot_path.write_text(
            f"module {root_name} where\n\n"
            f"import Verification.Steps (Step)\n\n"
            f"data {root_name}\n\n"
            f"program :: [Step {root_name}]\n", encoding="utf-8")
        print(boot_path)
    for name, body in outputs.items():
        for module, alias in [("Primitives.AtomicBool", "Atomic"), ("Primitives.StringToken", "Strings"),
                              ("Primitives.Collection", "Collections")]:
            declaration = f"import qualified {module} as {alias}\n"
            if f"{alias}." not in body.replace(declaration, ""):
                body = body.replace(declaration, "")
        path = output_dir / f"{name}.hs"
        path.write_text(body, encoding="utf-8")
        print(path)
    if build_executable:
        executable_package(output_dir, outputs)


def main():
    parser = argparse.ArgumentParser(description="Translate a project of .spec files to Haskell")
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--verify", type=Path,
                        help="verification entry spec; defaults to source_dir/__verify__.spec")
    parser.add_argument("--templates", type=Path, default=Path(__file__).resolve().parents[1] / "library" / "templates")
    parser.add_argument("--executable-package", action="store_true", help="emit Cabal files for the generated verifier")
    args = parser.parse_args()
    try:
        translate(args.source_dir, args.output_dir, args.templates, args.executable_package, args.verify)
    except (SpecError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
