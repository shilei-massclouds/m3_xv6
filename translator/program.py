"""Compile spec methods to immutable instructions and explicit call frames."""

import json
import re
from dataclasses import dataclass

from syntax import Expr, IDENTIFIER, SpecError, expression


TYPES = {"Int": "IntToken", "String": "Strings.StringToken", "Bool": "Atomic.BoolToken",
         "AtomicBool": "Atomic.AtomicBool", "ID": "ID", "Unit": "()"}
VALUES = {"Int": ("VInt", "asInt"), "String": ("VString", "asString"),
          "Bool": ("VBool", "asBool"), "ID": ("VID", "asID"), "Unit": ("VUnit", None)}

# String-alias types (a model with one String field of fixed length), mapped to
# StringToken. name -> element size. They normalize to "String" everywhere.
STRING_TYPES = {}
# Value constructors callable inside method bodies: name -> Haskell `Proof Value`
# expression, allocated through the Alloc step.
VALUE_CONSTRUCTORS = {"Int": "VInt <$> newIntToken", "String": "VString <$> Strings.newStringToken"}
# Sum types: name -> tuple of variant type names (declaration order = variant index).
UNION_TYPES = {}
# Value objects: a model created via new<Type>(...) inside a method body and
# whose methods are called on a local (x.method()). name -> field names in
# declaration order. Represented as a VTuple of field values; no id.
VALUE_OBJECTS = {}
# Internal marker for the null reference literal, shared across all ref types.
VALUES["_NullRef"] = ("VRef", "asRef")
# The result of find on a primitive/reference list: a positional index.
VALUES["Maybe<Int>"] = ("VMaybeRef", "asMaybeRef")


def register_string_type(name, size):
    STRING_TYPES[name] = size
    VALUE_CONSTRUCTORS[name] = f"VString <$> Strings.newStringTokenOfLength {size}"


def register_union_type(name, variants):
    UNION_TYPES[name] = variants
    TYPES[name] = "Value"
    VALUES[name] = ("Prelude.id", "Prelude.id")


def register_value_object(name, fields):
    VALUE_OBJECTS[name] = tuple(fields)
    VALUES[name] = ("Prelude.id", "Prelude.id")


@dataclass(frozen=True)
class RefInfo:
    target: str
    owner: str
    path: tuple
    index_type: str = "Int"


REF_TYPES = {}
MAYBE_PREFIX = "Maybe<"


def maybe_type(ref_name):
    return f"{MAYBE_PREFIX}{ref_name}>"


def register_ref_type(name, target, owner, path, index_type="Int"):
    if index_type != "Int":
        raise SpecError(f"unsupported reference index type for {name}: {index_type}")
    if name in TYPES or name in VALUES or name in REF_TYPES or name in STRING_TYPES:
        raise SpecError(f"duplicate or reserved reference type: {name}")
    REF_TYPES[name] = RefInfo(target, owner, tuple(path), index_type)
    TYPES[name] = "IntToken"
    VALUES[name] = ("VRef", "asRef")
    VALUES[maybe_type(name)] = ("VMaybeRef", "asMaybeRef")


def normalize_type(token):
    if isinstance(token, tuple):
        return tuple(normalize_type(item) for item in token)
    return "String" if token in STRING_TYPES else token


def is_value_type(name):
    return name in VALUES or name in STRING_TYPES or name in VALUE_OBJECTS


def is_object_model(name, models):
    if name in TYPES or name in STRING_TYPES or name in UNION_TYPES:
        return None
    model = models.get(name)
    if (model is not None and model.entry is None and model.alias_size is None
            and model.variants is None):
        return model
    return None


def array_element_token(prop, models):
    name = prop.type_name
    if name in STRING_TYPES:
        return "String"
    if name in UNION_TYPES:
        return name
    if name in REF_TYPES:
        return name
    token = normalize_type(name)
    if token in VALUES and token not in {"Unit", "ID"}:
        return token
    return None


def local_model_leaves(model, models, path=(), ancestors=()):
    """Flatten an object model used as a process local into scalar leaves.

    A list property of primitives or references is flattened into one leaf per
    element, with the element index recorded as an integer in the access path."""
    chain = (*ancestors, model.name)
    leaves = [((*path, "id"), "ID")]
    for prop in model.props:
        if prop.is_array:
            token = array_element_token(prop, models)
            if token is None:
                raise prop.line.error(
                    "model-typed process local lists must contain primitive or reference elements")
            count = prop.array_count
            if not isinstance(count, int):
                raise prop.line.error("model-typed process local lists must have a literal count")
            for index in range(count):
                leaves.append(((*path, prop.name, index), token))
            continue
        token = normalize_type(prop.type_name)
        if prop.type_name in STRING_TYPES:
            token = "String"
        elif prop.type_name in UNION_TYPES:
            token = prop.type_name
        else:
            raw = models.get(prop.type_name)
            if raw is not None:
                if raw.alias_size is not None:
                    token = "String"
                elif raw.variants is not None:
                    token = normalize_type(prop.type_name)
                elif raw.entry is not None:
                    raise prop.line.error("model-typed process locals cannot contain process properties")
                else:
                    child = is_object_model(prop.type_name, models)
                    if child is None:
                        raise prop.line.error(f"unsupported local model property type: {prop.type_name}")
                    if child.name in chain:
                        raise prop.line.error("recursive model-typed process local properties are not supported")
                    leaves.extend(local_model_leaves(child, models, (*path, prop.name), chain))
                    continue
            elif token not in VALUES or token in {"Unit", "ID"}:
                raise prop.line.error(f"unsupported local model property type: {prop.type_name}")
        if token not in VALUES or token in {"Unit", "ID"}:
            raise prop.line.error(f"unsupported local model property type: {prop.type_name}")
        leaves.append(((*path, prop.name), token))
    return leaves


def union_payload_variant(variant):
    return variant in {"Int", "String"}


def canonical_union_variant(union_name, name):
    variants = UNION_TYPES.get(union_name, ())
    if name in variants:
        return name
    for variant in variants:
        if variant[:1].lower() + variant[1:] == name or variant.casefold() == name.casefold():
            return variant
    return None


def union_constructor(expr):
    if expr.kind != "call":
        return None
    callee = expr.children[0]
    if callee.kind != "field" or callee.children[0].kind != "name":
        return None
    union_name = callee.children[0].value
    if union_name not in UNION_TYPES:
        return None
    variant = canonical_union_variant(union_name, callee.value)
    if variant is None:
        return None
    expected_children = 2 if union_payload_variant(variant) else 1
    if len(expr.children) != expected_children:
        return None
    return union_name, variant


def parse_type(text, line):
    text = text.strip()
    if text.startswith("(") and text.endswith(")"):
        parts = [part.strip() for part in text[1:-1].split(",")]
        if parts and all(re.fullmatch(IDENTIFIER, part) for part in parts):
            for part in parts:
                if not is_value_type(part):
                    raise line.error(f"unsupported return type: {part}")
            return tuple(normalize_type(part) for part in parts)
    if re.fullmatch(IDENTIFIER, text) and is_value_type(text):
        return normalize_type(text)
    raise line.error(f"unsupported return type: {text}")


def quoted(text):
    return json.dumps(text, ensure_ascii=False)


def local_function(code):
    argument = "frame" if re.search(r"\bframe\b", code) else "_"
    return f"\\{argument} -> {code}"


def nested_method_name(path, name):
    encoded = "".join(f"{len(part)}{part}" for part in path)
    return f"call_{encoded}_{name}"


@dataclass
class Method:
    name: str
    params: list
    result: str
    section: object


def signature(section):
    match = re.fullmatch(rf"([a-z][A-Za-z0-9_]*)\s*\(([^()]*)\)\s*(?:->\s*(.+))?:\s*", section.header.text)
    if not match:
        raise section.header.error("invalid method signature")
    name, parameters, result = match.groups()
    params = []
    names = {"self", "current"}
    for parameter in parameters.split(",") if parameters.strip() else []:
        match = re.fullmatch(rf"\s*([a-z][A-Za-z0-9_]*)\s*:\s*({IDENTIFIER})\s*", parameter)
        if not match or match[1] in names or not is_value_type(match[2]):
            raise section.header.error(f"invalid parameter: {parameter}")
        names.add(match[1])
        params.append((match[1], normalize_type(match[2])))
    result = parse_type(result, section.header) if result else "Unit"
    return Method(name, params, result, section)


class Compiler:
    def __init__(self, root, models, points, parse_body, conditional, processes=(), shared_name=None,
                 atomic_types=None, current_locals=None, skip_global=False, self_path=(), root_model=None,
                 collect_value_objects=False, lower_if=None):
        self.root, self.models, self.points = root, models, points
        self.parse_body, self.conditional = parse_body, conditional
        self.lower_if = lower_if
        self.processes, self.shared_name = processes, shared_name
        self.skip_global = skip_global
        self.self_path = tuple(self_path)
        self.root_model = root_model
        self.current_locals = {name: normalize_type(kind)
                               for name, kind in (current_locals or {}).items()}
        if not self.current_locals:
            for process in processes:
                for prop in process.props:
                    self.current_locals[prop.name] = normalize_type(prop.type_name)
        self.entry_points = {}
        self.atomic_types = atomic_types or {}
        self.code, self.labels, self.methods, self.receivers = [], {}, {}, {}
        self.union_refs = set()
        self.assert_guards = []
        self.named_labels = {}
        self.last_shared = None
        self.array_sizes = {}
        self.list_models = {}
        self.lambda_items = {}
        self.lambda_raw = {}
        self.ref_method_list = {}
        self.next_label = 0
        self.next_alloc = 0
        self.collect(root_model if root_model is not None else root, ())
        self.collect_process_locals()
        if collect_value_objects:
            self.collect_value_objects()
            self.collect_ref_methods()

    def element_size(self, model):
        if model is not None and getattr(model, "alias_size", None) is not None:
            return model.alias_size
        return None

    def collect(self, model, path):
        self.receivers[path] = model
        for section in model.methods:
            method = signature(section)
            key = (path, method.name)
            if key in self.methods:
                raise section.header.error(f"duplicate method: {method.name}")
            self.methods[key] = (method, self.label())
        for prop in model.props:
            if prop.is_array:
                element = self.models.get(prop.type_name)
                size = self.element_size(element)
                if size is not None:
                    self.array_sizes[(*path, prop.name)] = size
                elif element is not None and element.entry is None:
                    self.list_models[(*path, prop.name)] = element
                elif array_element_token(prop, self.models) is not None:
                    pass  # primitive/reference list (flattened for model locals)
                else:
                    raise prop.line.error(
                        f"array element {prop.type_name} must be a fixed-length string or object model")
            elif prop.type_name in STRING_TYPES:
                pass
            elif prop.type_name in UNION_TYPES:
                self.union_refs.add(prop.type_name)
            elif prop.type_name in self.models:
                child = self.models[prop.type_name]
                if child.alias_size is not None:
                    raise prop.line.error(f"string alias {prop.type_name} is not registered")
                if child.entry is not None:
                    raise prop.line.error("processes cannot be object properties")
                if any(self.receivers[path[:index]].name == child.name for index in range(len(path) + 1)):
                    raise prop.line.error("recursive object properties are not supported")
                self.collect(child, (*path, prop.name))
            elif normalize_type(prop.type_name) not in TYPES or prop.type_name in {"Unit", "ID"}:
                raise prop.line.error(f"unsupported property type: {prop.type_name}")

    def collect_process_locals(self):
        for name, kind in self.current_locals.items():
            child = is_object_model(kind, self.models)
            if child is None:
                continue
            local_model_leaves(child, self.models)
            self.collect_local(child, ("current", name), ())

    def collect_local(self, model, path, ancestors):
        self.receivers[path] = model
        for section in model.methods:
            method = signature(section)
            key = (path, method.name)
            if key in self.methods:
                raise section.header.error(f"duplicate method: {method.name}")
            self.methods[key] = (method, self.label())
        chain = (*ancestors, model.name)
        for prop in model.props:
            if prop.is_array:
                continue
            if prop.type_name in STRING_TYPES:
                continue
            if prop.type_name in UNION_TYPES:
                self.union_refs.add(prop.type_name)
                continue
            child = is_object_model(prop.type_name, self.models)
            if child is not None:
                if child.name in chain:
                    continue
                self.collect_local(child, (*path, prop.name), chain)

    def collect_value_objects(self):
        for name in VALUE_OBJECTS:
            model = self.models.get(name)
            if model is None:
                continue
            path = ("$value", name)
            self.receivers[path] = model
            for section in model.methods:
                method = signature(section)
                key = (path, method.name)
                if key in self.methods:
                    raise section.header.error(f"duplicate method: {method.name}")
                self.methods[key] = (method, self.label())

    def collect_ref_methods(self):
        for ref_name, info in REF_TYPES.items():
            model = self.models.get(info.target)
            if model is None:
                continue
            path = ("$ref", model.name)
            if path in self.receivers:
                continue
            matches = self.ref_list_paths(info)
            if len(matches) != 1:
                continue
            self.receivers[path] = model
            self.ref_method_list[path] = matches[0]
            for section in model.methods:
                method = signature(section)
                key = (path, method.name)
                if key in self.methods:
                    raise section.header.error(f"duplicate method: {method.name}")
                self.methods[key] = (method, self.label())

    def label(self):
        self.next_label += 1
        return f"@{self.next_label}@"

    def mark(self, label):
        self.labels[label] = len(self.code)

    def emit(self, instruction):
        self.code.append(instruction)

    def build(self):
        for process in self.processes:
            self.entry_points[process.name] = len(self.code)
            env = {f"current.{prop.name}": (normalize_type(prop.type_name), f"current.{prop.name}")
                   for prop in process.props}
            self.named_labels = {}
            if self.block(self.parse_body(process.entry), env, None, "Unit"):
                self.emit("Return (\\_ -> VUnit)")
        for (path, _), (method, label) in self.methods.items():
            self.mark(label)
            if self.skip_global and any(re.search(r"\bglobal\b", line.text) for line in method.section.body):
                self.emit('Local (\\_ -> error "global access requires the verification root")')
                continue
            env = {name: (kind, f"arg_{name}") for name, kind in method.params}
            self.named_labels = {}
            statements = self.parse_body(method.section)
            if self.block(statements, env, path, method.result):
                if method.result != "Unit":
                    last = statements[-1] if statements else None
                    if (last is not None and not isinstance(last, (self.conditional, self.lower_if))
                            and re.fullmatch(r"assert\s*\(\s*False\s*\)", last.text)):
                        self.emit('Return (\\_ -> error "method ended after a failed assertion")')
                    else:
                        raise method.section.header.error("every method path must RETURN a value")
                else:
                    self.emit("Return (\\_ -> VUnit)")
        code = [re.sub(r"@\d+@", lambda match: str(self.labels[match[0]]), step) for step in self.code]
        return "[ " + "\n    , ".join(code) + "\n    ]"

    def object_path(self, expr, receiver, line):
        if expr == Expr("name", "self") and receiver is not None:
            return receiver
        if expr.kind == "field" and expr.children == (Expr("name", "current"),):
            path = ("current", expr.value)
            if path in self.receivers:
                return path
            if expr.value in self.current_locals:
                raise line.error(f"current.{expr.value} is not a model receiver")
        if expr.kind == "field" and expr.children == (Expr("name", "global"),):
            root = self.receivers.get(())
            if self.shared_name and expr.value == self.shared_name:
                return ()
            if root and any(prop.name == expr.value for prop in root.props):
                return (expr.value,)
            if root and expr.value.casefold() == root.name.casefold():
                return ()
        if expr.kind == "field":
            parent = self.object_path(expr.children[0], receiver, line)
            model = self.receivers.get(parent)
            if model and (expr.value == "id" or any(prop.name == expr.value for prop in model.props)):
                return (*parent, expr.value)
        raise line.error("expected a field or method on self, current, or global")

    def field_type(self, path, line):
        parent = self.receivers.get(path[:-1])
        if parent:
            if path[-1] == "id":
                return "ID"
            for prop in parent.props:
                if prop.name == path[-1]:
                    if prop.is_array:
                        element = self.models.get(prop.type_name)
                        return "String" if self.element_size(element) is not None else f"List<{prop.type_name}>"
                    return normalize_type(prop.type_name)
        raise line.error(f"unknown property: {'.'.join(path)}")

    def access(self, path):
        return "shared" + "".join(f".{part}" for part in path)

    def is_local_path(self, path):
        return bool(path) and path[0] == "current"

    def local_key(self, path):
        return ".".join(str(part) for part in path)

    def local_read(self, path, token):
        key = quoted(self.local_key(path))
        if token in UNION_TYPES:
            return f"(get {key} frame)"
        return f"({VALUES[token][1]} (get {key} frame))"

    def is_local_list(self, path):
        if not self.is_local_path(path) or len(path) < 2:
            return False
        model = self.receivers.get(path[:-1])
        if model is None:
            return False
        prop = next((p for p in model.props if p.name == path[-1]), None)
        return prop is not None and prop.is_array

    def local_list_info(self, path, line):
        model = self.receivers.get(path[:-1])
        prop = next((p for p in model.props if p.name == path[-1]), None)
        if prop is None or not prop.is_array:
            raise line.error(f"unknown list: {'.'.join(str(p) for p in path)}")
        token = array_element_token(prop, self.models)
        count = prop.array_count
        if token is None or not isinstance(count, int):
            raise line.error(f"unsupported list element type: {prop.type_name}")
        return token, count

    def local_list_read(self, path, token, count):
        leaves = [self.local_read((*path, i), token) for i in range(count)]
        return "[" + ", ".join(leaves) + "]"

    def local_list_update(self, path, index_code, value_code, token, count):
        list_code = self.local_list_read(path, token, count)
        updated = (f"(Collections.updateFieldAt {index_code} (\\x -> x) (\\v _ -> v) "
                   f"{value_code} {list_code})")
        frame = "frame"
        for i in reversed(range(count)):
            key = quoted(self.local_key((*path, i)))
            frame = f"bind {key} {self.pack(token, f'(updated !! {i})')} ({frame})"
        self.emit(f"Local (\\frame -> let updated = {updated} in {frame})")

    def list_ref_type(self, target, line):
        element = self.list_models[target]
        candidates = [name for name, info in REF_TYPES.items()
                      if info.target == element.name and target in self.ref_list_paths(info)]
        if len(candidates) != 1:
            raise line.error(f"expected one ListItemRef declaration for list {'.'.join(target)}")
        return candidates[0]

    def list_count(self, target, line):
        model = self.receivers.get(target[:-1])
        prop = next((p for p in model.props if p.name == target[-1]), None)
        if prop is None or not prop.is_array or not isinstance(prop.array_count, int):
            raise line.error(f"list has no literal count: {'.'.join(target)}")
        return prop.array_count

    def is_value_path(self, path):
        return bool(path) and path[0] == "$value"

    def value_field(self, path, line):
        name = path[1]
        fields = VALUE_OBJECTS.get(name)
        if fields is None:
            raise line.error(f"not a value object: {name}")
        for index, (field, token) in enumerate(fields):
            if field == path[-1]:
                return index, token
        raise line.error(f"unknown {name} field: {path[-1]}")

    def value_read(self, path, token, line):
        index, _ = self.value_field(path, line)
        element = f"(asTuple (get \"self\" frame) !! {index})"
        if token in UNION_TYPES:
            return element
        return f"({VALUES[token][1]} {element})"

    def is_ref_path(self, path):
        return bool(path) and path[0] == "$ref"

    def ref_method_list_path(self, path):
        return self.ref_method_list[path[:-1]]

    def ref_method_read(self, path, token, reads):
        list_path = self.ref_method_list_path(path)
        field = path[-1]
        index_code = f"(Prelude.fst (refineBy (>= 0) (asRef (get \"self\" frame))))"
        code = f"(Collections.selectAt {index_code} (map (\\item -> item.{field}) {self.access(list_path)}))"
        reads.append(list_path)
        return code

    def ref_method_write(self, path, token, value_code, line):
        list_path = self.ref_method_list_path(path)
        field = path[-1]
        model = self.receivers[path[:-1]]
        index_code = f"(Prelude.fst (refineBy (>= 0) (asRef (get \"self\" frame))))"
        getter = f"(\\item -> item.{field})"
        setter = f"(\\value item -> item {{{model.name}.{field} = value}})"
        updated = (f"(Collections.updateFieldAt {index_code} {getter} {setter} "
                   f"{value_code} {self.access(list_path)})")
        self.shared(line, "write-" + ".".join((*list_path, field)),
                    f"({self.update(list_path, updated)}, frame)")

    def update(self, path, value):
        def replace(parent, remaining):
            field, *rest = remaining
            nested = replace((*parent, field), rest) if rest else value
            model = self.receivers[parent]
            label = field if model.name == self.receivers[()].name else f"{model.name}.{field}"
            return f"({self.access(parent)} {{{label} = {nested}}})"
        return replace((), list(path))

    def ref_list_paths(self, info):
        matches = []
        for path, model in self.receivers.items():
            if model.name != info.owner:
                continue
            candidate = (*path, *info.path)
            list_model = self.list_models.get(candidate)
            if list_model is not None and list_model.name == info.target:
                matches.append(candidate)
        return matches

    def ref_list_path(self, info, line):
        matches = self.ref_list_paths(info)
        if not matches:
            raise line.error(
                f"reference list is not part of this shared object: "
                f"{'.'.join((info.owner, *info.path))}")
        if len(matches) != 1:
            raise line.error(f"reference owner {info.owner} has no unique static path in this shared object")
        return matches[0]

    def ref_field(self, base_token, field, line):
        info = REF_TYPES.get(base_token)
        if info is None:
            raise line.error(f"not a reference type: {base_token}")
        model = self.models.get(info.target)
        if model is None:
            raise line.error(f"unknown reference target: {info.target}")
        list_path = self.ref_list_path(info, line)
        prop = next((prop for prop in model.props if prop.name == field), None)
        if prop is None:
            raise line.error(f"unknown {model.name} field: {field}")
        if prop.is_array:
            raise line.error(f"reference field access requires a scalar field: {field}")
        token = normalize_type(prop.type_name)
        if token not in VALUES or token in {"Unit", "ID"} or token in REF_TYPES:
            raise line.error(f"unsupported reference field type: {prop.type_name}")
        return info, list_path, prop, token

    def lambda_field(self, field, parameter, line):
        model_name, item_code = self.lambda_items[parameter]
        model = self.models[model_name]
        prop = next((prop for prop in model.props if prop.name == field), None)
        if prop is None:
            raise line.error(f"unknown {model_name} field: {field}")
        if prop.is_array:
            raise line.error("lambda field access requires a scalar field")
        token = normalize_type(prop.type_name)
        if token not in VALUES or token in {"Unit", "ID"} or token in REF_TYPES:
            raise line.error(f"unsupported lambda field type: {prop.type_name}")
        return token, f"({item_code}.{field})"

    def ref_field_code(self, base_token, key, field, line, reads):
        info, list_path, prop, token = self.ref_field(base_token, field, line)
        index_code = f"({VALUES[base_token][1]} (get {quoted(key)} frame))"
        refined = f"(Prelude.fst (refineBy (>= 0) {index_code}))"
        getter = f"(\\item -> item.{field})"
        code = f"(Collections.selectAt {refined} (map {getter} {self.access(list_path)}))"
        reads.append(list_path)
        return token, code

    def emit_union_check(self, union_name, variant, code, line):
        if "shared" in code:
            raise line.error("checked union access requires a local snapshot value")
        source = quoted(f"{line.path.name}:{line.number}")
        condition = f"(Atomic.asPredicate ({union_name}.is{variant} {code}))"
        for guard in reversed(self.assert_guards):
            condition = f"(guardAssertion {guard} {condition})"
        self.emit(f"Assert {source} ({local_function(condition)})")

    def union_receiver(self, expr, env, receiver, line):
        if expr.kind == "name" and expr.value in env:
            token, key = env[expr.value]
            if token in UNION_TYPES:
                return token, f"(get {quoted(key)} frame)"
            return None
        if expr.kind == "field":
            if expr.children == (Expr("name", "current"),):
                token = self.current_locals.get(expr.value)
                if token in UNION_TYPES:
                    return token, f"(get {quoted('current.' + expr.value)} frame)"
                return None
            try:
                path = self.object_path(expr, receiver, line)
                if not path:
                    return None
                token = self.field_type(path, line)
            except SpecError:
                return None
            if token in UNION_TYPES:
                if not self.is_local_path(path):
                    raise line.error("checked union access requires a local snapshot value")
                return token, f"(get {quoted(self.local_key(path))} frame)"
        return None

    def union_accessor(self, union_name, method_name, code, line):
        if not method_name.startswith("to"):
            raise line.error(f"unknown union method: {method_name}")
        wanted = method_name[2:]
        variant = canonical_union_variant(union_name, wanted)
        if variant is None or not union_payload_variant(variant):
            raise line.error(f"{union_name} has no checked accessor {method_name}")
        self.union_refs.add(union_name)
        self.emit_union_check(union_name, variant, code, line)
        return normalize_type(variant), f"({union_name}.to{variant} {code})"

    def list_like_info(self, path, line):
        model = self.receivers.get(path)
        if model is None or model.list_like is None:
            return None
        prop = next((item for item in model.props if item.name == model.list_like), None)
        if prop is None or not prop.is_array or not isinstance(prop.array_count, int):
            raise line.error(f"invalid list-like property on {model.name}")
        return (*path, model.list_like), prop

    def bind_destination(self, destination, token, code):
        if destination is None:
            return
        binding = f"bind {quoted(destination)} {self.pack(token, code)} frame"
        self.emit(f"Local (\\frame -> {binding})")

    def compile_lower_if(self, statement, inherited_env, receiver, result_type):
        line = statement.line
        token, condition_code, reads = self.expression(statement.condition, inherited_env, receiver, line)
        if token != "Bool":
            raise line.error("lowercase if requires a Bool condition")
        if reads:
            raise line.error("lowercase if condition must use local snapshot values")
        guard = f"(Atomic.asPredicate {condition_code})"

        def compile_branch(statements, env, guards):
            saved_guards = self.assert_guards
            self.assert_guards = guards
            try:
                compile_branch_items(statements, env, guards)
            finally:
                self.assert_guards = saved_guards

        def compile_branch_items(statements, env, guards):
            for item in statements:
                item_line = item.line if isinstance(item, (self.conditional, self.lower_if)) else item
                if isinstance(item, self.conditional):
                    raise item_line.error("uppercase IF is not allowed inside a lowercase if body")
                if isinstance(item, self.lower_if):
                    compile_lower_if_guarded(item, env, guards)
                    continue
                text = item.text
                if text.startswith("assert(") and text.endswith(")"):
                    assertion_token, assertion_code, assertion_reads = self.expression(
                        expression(item, text[7:-1]), env, receiver, item)
                    if assertion_token != "Bool":
                        raise item.error("assert requires a Bool condition")
                    if assertion_reads:
                        raise item.error("assert inside lowercase if must use local snapshot values")
                    predicate = f"(Atomic.asPredicate {assertion_code})"
                    for outer in reversed(guards):
                        predicate = f"(guardAssertion {outer} {predicate})"
                    source = quoted(f"{item.path.name}:{item.number}")
                    self.emit(f"Assert {source} ({local_function(predicate)})")
                    continue
                match = re.fullmatch(r"let\s+([a-z][A-Za-z0-9_]*)\s*=\s*(.+)", text)
                if match:
                    name, rhs = match.groups()
                    if name in {"self", "current", "global"}:
                        raise item.error(f"{name} is reserved")
                    key = f"local_{item.path.stem}_{item.number}_{name}"
                    before_code = len(self.code)
                    before_alloc = self.next_alloc
                    token = self.bind_expression(expression(item, rhs), env, receiver, item, key)
                    new_steps = self.code[before_code:]
                    if self.next_alloc != before_alloc or any(
                            not (step.startswith("Local ") or step.startswith("Assert ")) for step in new_steps):
                        del self.code[before_code:]
                        raise item.error("lowercase if body must be read-only; use IF for state changes")
                    env[name] = (token, key)
                    continue
                raise item_line.error(
                    "lowercase if body is read-only: only let, assert, and nested lowercase if are allowed")

        def compile_lower_if_guarded(item, env, guards):
            saved_guards = self.assert_guards
            self.assert_guards = guards
            try:
                tok, code, branch_reads = self.expression(item.condition, env, receiver, item.line)
            finally:
                self.assert_guards = saved_guards
            if tok != "Bool":
                raise item.line.error("lowercase if requires a Bool condition")
            if branch_reads:
                raise item.line.error("lowercase if condition must use local snapshot values")
            predicate = f"(Atomic.asPredicate {code})"
            compile_branch(item.yes, env.copy(), [*guards, predicate])
            if item.no:
                compile_branch(item.no, env.copy(), [*guards, f"(negatePredicate {predicate})"])

        compile_branch(statement.yes, inherited_env.copy(), [guard])
        if statement.no:
            compile_branch(statement.no, inherited_env.copy(), [f"(negatePredicate {guard})"])

    def value(self, expr, env, receiver, line, reads):
        def sub(term):
            return self.value(term, env, receiver, line, reads)

        def expect(actual, expected):
            if actual != expected:
                raise line.error(f"expected {expected}, got {actual}")

        kind, value, terms = expr.kind, expr.value, expr.children
        if kind == "integer":
            return "Int", value
        if kind == "name":
            if value == "current":
                raise line.error("current is only valid as a process local field (current.<field>)")
            if value == "NullRef":
                return "_NullRef", "(-1)"
            if value in {"True", "False"}:
                return "Bool", f"(Atomic.boolean {value})"
            if value in env:
                token, key = env[value]
                if token in UNION_TYPES or token in VALUE_OBJECTS:
                    return token, f"(get {quoted(key)} frame)"
                return token, f"({VALUES[token][1]} (get {quoted(key)} frame))"
            if value in self.lambda_raw:
                return self.lambda_raw[value], "item"
            raise line.error(f"unknown local: {value}")
        if kind == "field":
            if terms == (Expr("name", "current"),):
                token = self.current_locals.get(value)
                if token is None:
                    raise line.error(f"unknown current local: current.{value}")
                if token in UNION_TYPES:
                    return token, f"(get {quoted('current.' + value)} frame)"
                if token not in VALUES or token == "Unit":
                    raise line.error(f"cannot read model-typed local current.{value} as a value")
                return token, f"({VALUES[token][1]} (get {quoted('current.' + value)} frame))"
            if terms == (Expr("name", "self"),) and receiver is None:
                raise line.error("self is only available in shared object methods; use current.<field> for process locals or global.<object> for shared objects")
            if terms[0].kind == "name" and terms[0].value in self.lambda_items:
                return self.lambda_field(value, terms[0].value, line)
            if terms[0].kind == "name" and terms[0].value in env:
                base_token, key = env[terms[0].value]
                if base_token in REF_TYPES:
                    return self.ref_field_code(base_token, key, value, line, reads)
            if value == "len":
                list_path = None
                if terms[0].kind == "field":
                    try:
                        list_path = self.object_path(terms[0], receiver, line)
                    except SpecError:
                        list_path = None
                if list_path is not None and list_path in self.list_models:
                    return "Int", str(self.list_count(list_path, line))
                if list_path is not None and self.is_local_list(list_path):
                    _, count = self.local_list_info(list_path, line)
                    return "Int", str(count)
                token, code = sub(terms[0])
                expect(token, "String")
                return "Int", f"({code}.len)"
            path = self.object_path(expr, receiver, line)
            token = self.field_type(path, line)
            if token not in VALUES or token == "Unit":
                raise line.error("read primitive fields into locals; objects remain shared receivers")
            if self.is_local_path(path):
                return token, self.local_read(path, token)
            if self.is_value_path(path):
                return token, self.value_read(path, token, line)
            if self.is_ref_path(path):
                return token, self.ref_method_read(path, token, reads)
            reads.append(path)
            return token, self.access(path)
        if kind == "index":
            array_path = self.object_path(terms[0], receiver, line)
            list_info = self.list_like_info(array_path, line)
            if list_info is not None:
                array_path, _ = list_info
            if self.is_local_list(array_path):
                element_token, count = self.local_list_info(array_path, line)
                index_token, index_code = sub(terms[1])
                if index_token != "Int" and index_token not in REF_TYPES:
                    expect(index_token, "Int")
                return element_token, f"(Collections.selectAt {index_code} {self.local_list_read(array_path, element_token, count)})"
            if array_path in self.list_models:
                ref_type = self.list_ref_type(array_path, line)
                index_token, index_code = sub(terms[1])
                if index_token != "Int" and index_token not in REF_TYPES:
                    expect(index_token, "Int")
                refined = f"(Prelude.fst (refineBy (>= 0) {index_code}))"
                reads.append(array_path)
                return ref_type, refined
            size = self.array_sizes.get(array_path)
            if size is None:
                raise line.error("indexing a non-array field")
            index_token, index_code = sub(terms[1])
            expect(index_token, "Int")
            reads.append(array_path)
            return "String", (f"(Strings.slice (({index_code}) * {size}) "
                              f"((({index_code}) + 1) * {size}) {self.access(array_path)})")
        if kind == "negate":
            token, code = sub(terms[0])
            expect(token, "Int")
            return token, f"(negate {code})"
        if kind == "binary":
            left_type, left = sub(terms[0])
            right_type, right = sub(terms[1])
            if left_type == "_NullRef":
                left_type = right_type
            if right_type == "_NullRef":
                right_type = left_type
            expect(right_type, left_type)
            if value in {"==", "!=", "/=", "<", "<=", ">", ">="}:
                if value in {"<", "<=", ">", ">="}:
                    expect(left_type, "Int")
                operator = "/=" if value == "!=" else value
                return "Bool", f"(Atomic.fromPredicate ({left} {operator} {right}))"
            if value in {"&&", "||"}:
                expect(left_type, "Bool")
                return "Bool", f"(Atomic.fromPredicate (Atomic.asPredicate {left} .{value}. Atomic.asPredicate {right}))"
            expect(left_type, "String" if value == "++" else "Int")
            return left_type, f"({left} {'Strings.++' if value == '++' else value} {right})"
        if kind == "slice":
            token, source = sub(terms[0])
            expect(token, "String")
            bounds = [sub(term) for term in terms[1:]]
            for token, _ in bounds:
                expect(token, "Int")
            function = "slice" if len(bounds) == 2 else "sliceFrom"
            return "String", f"(Strings.{function} {' '.join(code for _, code in bounds)} {source})"
        if kind == "call" and union_constructor(expr) is not None:
            union_name, variant = union_constructor(expr)
            index = UNION_TYPES[union_name].index(variant)
            self.union_refs.add(union_name)
            if not union_payload_variant(variant):
                return union_name, f"(VSum {index} VUnit)"
            arg_token, arg_code = sub(expr.children[1])
            expect(arg_token, normalize_type(variant))
            return union_name, f"(VSum {index} ({self.pack(arg_token, arg_code)}))"
        if kind == "call" and terms[0].kind == "field":
            callee = terms[0]
            args = terms[1:]
            receiver_expr = callee.children[0]
            union = self.union_receiver(receiver_expr, env, receiver, line)
            if union is not None:
                if args:
                    raise line.error(f"union method {callee.value} expects no arguments")
                union_name, code = union
                return self.union_accessor(union_name, callee.value, code, line)
            if callee.value == "len" and not args:
                try:
                    receiver_path = self.object_path(receiver_expr, receiver, line)
                except SpecError:
                    receiver_path = None
                if receiver_path is not None:
                    list_info = self.list_like_info(receiver_path, line)
                    if list_info is not None:
                        _, prop = list_info
                        return "Int", str(prop.array_count)
        if kind == "call" and terms[0].kind == "name" and len(terms) == 2:
            accessor = terms[0].value
            if accessor.startswith("to"):
                variant = accessor[2:]
                arg_token, arg_code = sub(terms[1])
                if arg_token in UNION_TYPES:
                    canonical = canonical_union_variant(arg_token, variant)
                    if canonical is None or not union_payload_variant(canonical):
                        raise line.error(f"{arg_token} has no checked accessor {accessor}")
                    return self.union_accessor(arg_token, f"to{canonical}", arg_code, line)
        if kind == "call" and terms[0] == Expr("name", "repeatByte"):
            _, *args = terms
            if len(args) != 2 or args[0].kind != "integer":
                raise line.error("repeatByte expects a literal byte and an integer length")
            byte = int(args[0].value)
            if not 0 <= byte <= 255:
                raise line.error("repeatByte expects a byte in the range 0..255")
            length_type, length = sub(args[1])
            expect(length_type, "Int")
            return "String", f"(Strings.repeatByte {byte} {length})"
        raise line.error("calls must be a separate statement or the complete right side of let")

    def expression(self, expr, env, receiver, line, allow_read=False):
        reads = []
        token, code = self.value(expr, env, receiver, line, reads)
        if len(reads) > int(allow_read):
            raise line.error("read each shared field into a local on a separate line")
        return token, code, reads

    def compile_value(self, expr, env, receiver, line, reads):
        """Compile an expression to (token, code), hoisting new<Type>() value
        constructors into Alloc steps. Tuple literals compile to VTuple. Other
        expressions delegate to value()."""
        if expr.kind == "tuple":
            compiled = [self.compile_value(term, env, receiver, line, reads) for term in expr.children]
            return (tuple(token for token, _ in compiled),
                    f"(VTuple [{', '.join(self.pack(token, code) for token, code in compiled)}])")
        if union_constructor(expr) is not None:
            union_name, variant = union_constructor(expr)
            index = UNION_TYPES[union_name].index(variant)
            self.union_refs.add(union_name)
            if not union_payload_variant(variant):
                return union_name, f"(VSum {index} VUnit)"
            arg_token, arg_code = self.compile_value(expr.children[1], env, receiver, line, reads)
            if arg_token != normalize_type(variant):
                raise line.error(f"expected {variant}, got {arg_token}")
            return union_name, f"(VSum {index} ({self.pack(arg_token, arg_code)}))"
        if expr.kind == "call" and expr.children[0].kind == "name":
            callee = expr.children[0].value
            if callee.startswith("new"):
                type_name = callee[3:]
                if type_name in VALUE_OBJECTS:
                    fields = VALUE_OBJECTS[type_name]
                    if len(expr.children) - 1 != len(fields):
                        raise line.error(f"new{type_name} expects {len(fields)} arguments")
                    compiled = [self.compile_value(arg, env, receiver, line, reads) for arg in expr.children[1:]]
                    for (arg_token, _), (_, expected) in zip(compiled, fields):
                        if arg_token != expected:
                            raise line.error(f"new{type_name} expects {expected} arguments")
                    return type_name, f"(VTuple [{', '.join(self.pack(t, c) for t, c in compiled)}])"
                if len(expr.children) == 1 and type_name in VALUE_CONSTRUCTORS:
                    self.next_alloc += 1
                    key = f"alloc_{type_name}_{self.next_alloc}"
                    self.emit(f"Alloc {quoted(key)} ({VALUE_CONSTRUCTORS[type_name]})")
                    return normalize_type(type_name), f"({VALUES[normalize_type(type_name)][1]} (get {quoted(key)} frame))"
        return self.value(expr, env, receiver, line, reads)

    def pack(self, token, code):
        if isinstance(token, tuple):
            return code
        if token in UNION_TYPES or token in VALUE_OBJECTS:
            return code
        return "VUnit" if token == "Unit" else f"({VALUES[token][0]} {code})"

    def bind_expression(self, expr, env, receiver, line, key):
        if expr.kind == "call" and expr.children[0].kind == "name":
            callee = expr.children[0].value
            if callee.startswith("new") and len(expr.children) == 1:
                type_name = callee[3:]
                if type_name in VALUE_CONSTRUCTORS:
                    self.emit(f"Alloc {quoted(key)} ({VALUE_CONSTRUCTORS[type_name]})")
                    return normalize_type(type_name)
        if (expr.kind == "call" and expr.children[0].kind == "field"
                and union_constructor(expr) is None):
            return self.call(expr, env, receiver, line, key)
        reads = []
        token, code = self.compile_value(expr, env, receiver, line, reads)
        if len(reads) > 1:
            raise line.error("read each shared field into a local on a separate line")
        binding = f"bind {quoted(key)} {self.pack(token, code)} frame"
        if reads:
            self.shared(line, "read-" + ".".join(reads[0]), f"(shared, {binding})")
        else:
            self.emit(f"Local (\\frame -> {binding})")
        return token

    def shared(self, line, operation, body):
        label = quoted(f'{line.path.name}:{line.number}:{operation}')
        self.last_shared = len(self.code)
        self.emit(f"Shared {label} Quiet (\\shared frame -> {body})")

    def find_call(self, target, args, env, receiver, line, destination):
        if len(args) != 1 or args[0].kind != "lambda":
            raise line.error("find expects a single lambda argument")
        if destination is None:
            raise line.error("find must be bound with let")
        element = self.list_models[target]
        ref_type = self.list_ref_type(target, line)
        parameter = args[0].value
        if parameter in {"self", "current", "global"}:
            raise line.error(f"reserved lambda parameter: {parameter}")
        body = args[0].children[0]
        saved = self.lambda_items
        self.lambda_items = {**saved, parameter: (element.name, "item")}
        try:
            reads = []
            token, bool_code = self.value(body, env, receiver, line, reads)
        finally:
            self.lambda_items = saved
        if token != "Bool":
            raise line.error("find lambda must return Bool")
        if reads:
            raise line.error("find lambda cannot read shared fields directly")
        maybe_token = maybe_type(ref_type)
        found_code = f"(Collections.findIndex (\\item -> {bool_code}) {self.access(target)})"
        binding = f"bind {quoted(destination)} {self.pack(maybe_token, found_code)} frame"
        self.shared(line, "read-" + ".".join(target), f"(shared, {binding})")
        return maybe_token

    def local_list_find(self, target, args, env, receiver, line, destination):
        if len(args) != 1 or args[0].kind != "lambda":
            raise line.error("find expects a single lambda argument")
        if destination is None:
            raise line.error("find must be bound with let")
        element_token, count = self.local_list_info(target, line)
        parameter = args[0].value
        if parameter in {"self", "current", "global"}:
            raise line.error(f"reserved lambda parameter: {parameter}")
        body = args[0].children[0]
        saved = self.lambda_raw
        self.lambda_raw = {**saved, parameter: element_token}
        try:
            reads = []
            token, bool_code = self.value(body, env, receiver, line, reads)
        finally:
            self.lambda_raw = saved
        if token != "Bool":
            raise line.error("find lambda must return Bool")
        if reads:
            raise line.error("find lambda cannot read shared fields directly")
        maybe_token = "Maybe<Int>"
        list_code = self.local_list_read(target, element_token, count)
        found_code = f"(Collections.findIndex (\\item -> {bool_code}) {list_code})"
        binding = f"bind {quoted(destination)} {self.pack(maybe_token, found_code)} frame"
        self.emit(f"Local (\\frame -> {binding})")
        return maybe_token

    def union_call(self, union_name, base_expr, base_code, name, args, env, receiver, line, destination):
        if name.startswith("to"):
            if args:
                raise line.error(f"union accessor {name} expects no arguments")
            if destination is None:
                self.union_accessor(union_name, name, base_code, line)
                return "Unit"
            token, code = self.union_accessor(union_name, name, base_code, line)
            self.bind_destination(destination, token, code)
            return token
        if not name.startswith("set"):
            raise line.error(f"unknown union method: {name}")
        variant = canonical_union_variant(union_name, name[3:])
        if variant is None or not union_payload_variant(variant):
            raise line.error(f"{union_name} has no setter {name}")
        if len(args) != 1:
            raise line.error(f"{union_name}.{name} expects one argument")
        if destination is not None:
            raise line.error(f"{name} does not return a value")
        reads = []
        rhs_token, rhs_code = self.compile_value(args[0], env, receiver, line, reads)
        if reads:
            raise line.error("read each shared field into a local on a separate line")
        expected = normalize_type(variant)
        if rhs_token != expected:
            raise line.error(f"{name} expects {expected}, got {rhs_token}")
        index = UNION_TYPES[union_name].index(variant)
        union_code = f"(VSum {index} ({self.pack(rhs_token, rhs_code)}))"
        self.union_refs.add(union_name)
        if base_expr.kind == "name" and base_expr.value in env:
            token, key = env[base_expr.value]
            if token != union_name:
                raise line.error(f"expected {union_name}, got {token}")
            self.emit(f"Local (\\frame -> bind {quoted(key)} {self.pack(union_name, union_code)} frame)")
            return "Unit"
        if base_expr.kind == "field" and base_expr.children == (Expr("name", "current"),):
            token = self.current_locals.get(base_expr.value)
            if token != union_name:
                raise line.error(f"expected {union_name} receiver for {name}")
            key = f"current.{base_expr.value}"
            self.emit(f"Local (\\frame -> bind {quoted(key)} {self.pack(union_name, union_code)} frame)")
            return "Unit"
        path = self.object_path(base_expr, receiver, line)
        if self.field_type(path, line) != union_name:
            raise line.error(f"expected {union_name} receiver for {name}")
        if self.is_local_path(path):
            key = self.local_key(path)
            self.emit(f"Local (\\frame -> bind {quoted(key)} {self.pack(union_name, union_code)} frame)")
        elif self.is_value_path(path) or self.is_ref_path(path):
            raise line.error("union setter receiver must be a local or shared field")
        else:
            self.shared(line, "write-" + ".".join(path), f"({self.update(path, union_code)}, frame)")
        return "Unit"

    def call(self, expr, env, receiver, line, destination=None):
        if expr.kind != "call":
            raise line.error("expected a method call")
        callee, *args = expr.children
        if callee.kind == "field":
            base = callee.children[0]
            union = self.union_receiver(base, env, receiver, line)
            if union is not None:
                union_name, base_code = union
                return self.union_call(union_name, base, base_code, callee.value, args,
                                       env, receiver, line, destination)
            if base.kind == "name" and base.value in env:
                base_token, base_key = env[base.value]
                if base_token in VALUE_OBJECTS:
                    return self.value_call(base_token, base_key, callee.value, args,
                                           env, receiver, line, destination)
                if base_token in REF_TYPES:
                    return self.ref_method_call(base_token, base_key, callee.value, args,
                                                env, receiver, line, destination)
            target = self.object_path(callee.children[0], receiver, line)
            name = callee.value
        else:
            raise line.error("expected a method call with an explicit receiver, "
                             "such as self.method(...) or global.object.method(...)")
        if name == "len" and not args and target in self.receivers:
            model = self.receivers[target]
            if model.list_like is not None:
                prop = next((item for item in model.props if item.name == model.list_like), None)
                if prop is None or not prop.is_array or not isinstance(prop.array_count, int):
                    raise line.error(f"invalid list-like property on {model.name}")
                code = str(prop.array_count)
                self.bind_destination(destination, "Int", code)
                return "Int"
        if target in self.list_models:
            if name == "find":
                return self.find_call(target, args, env, receiver, line, destination)
            raise line.error(f"unsupported list method: {name}")
        if self.is_local_list(target):
            if name == "find":
                return self.local_list_find(target, args, env, receiver, line, destination)
            raise line.error(f"unsupported local list method: {name}")
        if target and target not in self.receivers and self.field_type(target, line) == "AtomicBool":
            expected_count = {"swap": 1, "store": 1}.get(name)
            if expected_count is None or len(args) != expected_count:
                raise line.error("expected swap(Bool) or store(Bool)")
            values = [self.expression(arg, env, receiver, line)[:2] for arg in args]
            if any(token != "Bool" for token, _ in values):
                raise line.error("AtomicBool value arguments must be Bool")
            token = "Bool" if name == "swap" else "Unit"
            if destination and token == "Unit":
                raise line.error(f"{name} does not return a value")
            flag = self.access(target)
            if name == "swap":
                code = values[0][1]
                updated = self.update(target, "updatedFlag")
                frame = f"bind {quoted(destination)} (VBool previous) frame" if destination else "frame"
                body = f"let (updatedFlag, previous) = Atomic.swap {flag} {code} in ({updated}, {frame})"
            else:
                code = values[0][1]
                body = f"({self.update(target, f'(Atomic.store {flag} {code})')}, frame)"
            self.shared(line, name, body)
            return token
        values = [self.expression(arg, env, receiver, line)[:2] for arg in args]
        if (target, name) not in self.methods:
            raise line.error(f"unknown method: {'.'.join((*target, name))}")
        method, label = self.methods[target, name]
        if [token for token, _ in values] != [token for _, token in method.params]:
            raise line.error(f"arguments do not match {name}({', '.join(token for _, token in method.params)})")
        if destination and method.result == "Unit":
            raise line.error("a void method does not return a value")
        arguments = ", ".join(f"({quoted('arg_' + name)}, {local_function(self.pack(token, code))})"
                              for (name, _), (token, code) in zip(method.params, values))
        operation = "Call"
        registered = self.atomic_types.get(self.receivers[target].name, ())
        if registered is None or name in registered:
            trace = quoted(f"{line.path.name}:{line.number}:atomic-{name}")
            operation = f"Atomic{operation} {trace}"
        instruction = f"{operation} {label} [{arguments}]"
        instruction += f" (Just {quoted(destination)})" if destination else " Nothing"
        self.emit(instruction)
        return method.result

    def value_call(self, obj_name, base_key, name, args, env, receiver, line, destination):
        path = ("$value", obj_name)
        if (path, name) not in self.methods:
            raise line.error(f"unknown method: {obj_name}.{name}")
        method, label = self.methods[path, name]
        values = [self.expression(arg, env, receiver, line)[:2] for arg in args]
        if [token for token, _ in values] != [token for _, token in method.params]:
            raise line.error(f"arguments do not match {name}({', '.join(token for _, token in method.params)})")
        if destination and method.result == "Unit":
            raise line.error("a void method does not return a value")
        self_arg = f"({quoted('self')}, {local_function('get ' + quoted(base_key) + ' frame')})"
        arguments = ", ".join([self_arg] + [
            f"({quoted('arg_' + pname)}, {local_function(self.pack(token, code))})"
            for (pname, _), (token, code) in zip(method.params, values)])
        instruction = f"Call {label} [{arguments}]"
        instruction += f" (Just {quoted(destination)})" if destination else " Nothing"
        self.emit(instruction)
        return method.result

    def ref_method_call(self, ref_name, base_key, name, args, env, receiver, line, destination):
        target = REF_TYPES[ref_name].target
        path = ("$ref", target)
        if (path, name) not in self.methods:
            raise line.error(f"unknown method: {ref_name}.{name}")
        method, label = self.methods[path, name]
        values = [self.expression(arg, env, receiver, line)[:2] for arg in args]
        if [token for token, _ in values] != [token for _, token in method.params]:
            raise line.error(f"arguments do not match {name}({', '.join(token for _, token in method.params)})")
        if destination and method.result == "Unit":
            raise line.error("a void method does not return a value")
        self_arg = f"({quoted('self')}, {local_function('get ' + quoted(base_key) + ' frame')})"
        arguments = ", ".join([self_arg] + [
            f"({quoted('arg_' + pname)}, {local_function(self.pack(token, code))})"
            for (pname, _), (token, code) in zip(method.params, values)])
        instruction = f"Call {label} [{arguments}]"
        instruction += f" (Just {quoted(destination)})" if destination else " Nothing"
        self.emit(instruction)
        return method.result

    def ref_write(self, base_token, key, field, rhs_expr, env, receiver, line):
        info, list_path, prop, expected = self.ref_field(base_token, field, line)
        token, value_code, _ = self.expression(rhs_expr, env, receiver, line)
        if token != expected:
            raise line.error(f"expected {expected} for reference field {field}, got {token}")
        index_code = f"({VALUES[base_token][1]} (get {quoted(key)} frame))"
        refined = f"(Prelude.fst (refineBy (>= 0) {index_code}))"
        getter = f"(\\item -> item.{field})"
        setter = f"(\\value item -> item {{{info.target}.{field} = value}})"
        updated = (f"(Collections.updateFieldAt {refined} {getter} {setter} "
                   f"{value_code} {self.access(list_path)})")
        self.shared(line, "write-" + ".".join((*list_path, field)),
                    f"({self.update(list_path, updated)}, frame)")

    def just_pattern(self, condition, env):
        if condition.kind != "binary" or condition.value != "==":
            return None
        left, right = condition.children
        for call, other in ((left, right), (right, left)):
            if (call.kind != "call" or len(call.children) != 2
                    or call.children[0] != Expr("name", "Just")
                    or call.children[1].kind != "name"):
                continue
            if other.kind != "name" or other.value not in env:
                continue
            token, _ = env[other.value]
            if not (token.startswith(MAYBE_PREFIX) and token.endswith(">")):
                continue
            ref_type = token[len(MAYBE_PREFIX):-1]
            if ref_type not in REF_TYPES and ref_type != "Int":
                continue
            return call.children[1].value, ref_type, other
        return None

    def block(self, statements, inherited, receiver, result_type):
        env = inherited.copy()
        falls = True
        for statement in statements:
            line = statement.line if isinstance(statement, (self.conditional, self.lower_if)) else statement
            if not falls:
                raise line.error("unreachable statement after RETURN")
            if isinstance(statement, self.lower_if):
                self.compile_lower_if(statement, env, receiver, result_type)
            elif isinstance(statement, self.conditional):
                pattern = self.just_pattern(statement.condition, env)
                yes, no, end = self.label(), self.label(), self.label()
                if pattern is not None:
                    ref_name, ref_type, maybe_expr = pattern
                    if ref_name in {"self", "current", "global"}:
                        raise line.error(f"reserved Just pattern variable: {ref_name}")
                    reads = []
                    _, maybe_code = self.value(maybe_expr, env, receiver, line, reads)
                    if reads:
                        raise line.error("Just pattern must use a bound Maybe value")
                    self.emit(f"Branch {self.points[line]} "
                              f"(\\frame -> Atomic.asPredicate (fst {maybe_code})) {yes} {no}")
                    self.mark(yes)
                    ref_key = f"pattern_{line.path.stem}_{line.number}_{ref_name}"
                    packer = "VInt" if ref_type == "Int" else "VRef"
                    self.emit(f"Local (\\frame -> bind {quoted(ref_key)} "
                              f"({packer} (snd {maybe_code})) frame)")
                    yes_env = {**env, ref_name: (ref_type, ref_key)}
                    yes_falls = self.block(statement.yes, yes_env, receiver, result_type)
                    if yes_falls:
                        self.emit(f"Goto {end}")
                    self.mark(no)
                    no_falls = self.block(statement.no, env, receiver, result_type)
                    self.mark(end)
                    falls = yes_falls or no_falls
                else:
                    token, code, _ = self.expression(statement.condition, env, receiver, line)
                    if token != "Bool":
                        raise line.error("IF requires a Bool condition")
                    self.emit(f"Branch {self.points[line]} ({local_function('Atomic.asPredicate ' + code)}) {yes} {no}")
                    self.mark(yes)
                    yes_falls = self.block(statement.yes, env, receiver, result_type)
                    if yes_falls:
                        self.emit(f"Goto {end}")
                    self.mark(no)
                    no_falls = self.block(statement.no, env, receiver, result_type)
                    self.mark(end)
                    falls = yes_falls or no_falls
            elif line.text == "RETURN" or line.text.startswith("RETURN "):
                source = line.text.removeprefix("RETURN").strip()
                if source:
                    reads = []
                    token, code = self.compile_value(expression(line, source), env, receiver, line, reads)
                    if len(reads) > 1:
                        raise line.error("read each shared field into a local on a separate line")
                    if token == "_NullRef":
                        token = result_type
                    if token != result_type:
                        raise line.error(f"expected RETURN {result_type}, got {token}")
                    if reads:
                        self.shared(line, "read-" + ".".join(reads[0]),
                                    f"(shared, bind \"return\" {self.pack(token, code)} frame)")
                        if isinstance(token, tuple):
                            code = '(get "return" frame)'
                        else:
                            code = f"({VALUES[token][1]} (get \"return\" frame))"
                    self.emit(f"Return ({local_function(self.pack(token, code))})")
                else:
                    if "Unit" != result_type:
                        raise line.error(f"expected RETURN {result_type}, got Unit")
                    self.emit("Return (\\_ -> VUnit)")
                falls = False
            elif line.text.startswith("assert(") and line.text.endswith(")"):
                token, code, _ = self.expression(expression(line, line.text[7:-1]), env, receiver, line)
                if token != "Bool":
                    raise line.error("assert requires a Bool condition")
                source = quoted(f"{line.path.name}:{line.number}")
                self.emit(f"Assert {source} ({local_function('Atomic.asPredicate ' + code)})")
            elif line.text.startswith("LABEL:"):
                name = line.text[len("LABEL:"):].strip()
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
                    raise line.error("invalid label name")
                if name in self.named_labels:
                    raise line.error(f"duplicate label: {name}")
                placeholder = self.label()
                self.named_labels[name] = placeholder
                self.mark(placeholder)
            elif line.text == "RESUME BusyCheck":
                if self.last_shared is None:
                    raise line.error("RESUME must follow a shared statement")
                self.code[self.last_shared] = self.code[self.last_shared].replace(" Quiet ", " Broadcast ", 1)
            elif line.text.startswith("SUSPEND"):
                match = re.fullmatch(r"SUSPEND\s+BusyCheck\s*,\s*([A-Za-z][A-Za-z0-9_]*)", line.text)
                if not match:
                    raise line.error("expected SUSPEND BusyCheck, label")
                placeholder = self.named_labels.get(match.group(1))
                if placeholder is None:
                    raise line.error(f"unknown label: {match.group(1)}")
                self.emit(f"Suspend {placeholder}")
                falls = False
            else:
                match = re.fullmatch(r"let\s+([a-z][A-Za-z0-9_]*)\s*=\s*(.+)", line.text)
                tuple_match = re.fullmatch(r"let\s+\((.+)\)\s*=\s*(.+)", line.text)
                array_assignment = re.fullmatch(r"((?:self|current|global)(?:\.[a-z][A-Za-z0-9_]*)+\[[^:\]]+\])\s*=\s*(.+)", line.text)
                list_like_assignment = re.fullmatch(
                    r"((?:self|current|global)(?:\.[a-z][A-Za-z0-9_]*)*)\[([^:\]]+)\]\s*=\s*(.+)", line.text)
                assignment = re.fullmatch(r"((?:self|current|global)(?:\.[a-z][A-Za-z0-9_]*)+)\s*=\s*(.+)", line.text)
                ref_assignment = re.fullmatch(
                    r"([a-z][A-Za-z0-9_]*)\s*\.\s*([a-z][A-Za-z0-9_]*)\s*=(?!=)\s*(.+)", line.text)
                if tuple_match:
                    names_text, rhs = tuple_match.groups()
                    names = [part.strip() for part in names_text.split(",")]
                    if len(names) < 2 or any(not re.fullmatch(r"[a-z][A-Za-z0-9_]*", name) for name in names):
                        raise line.error("invalid tuple destructuring")
                    if len(set(names)) != len(names) or any(name in {"self", "current", "global"} for name in names):
                        raise line.error("duplicate or reserved tuple binding")
                    expr = expression(line, rhs)
                    if not (expr.kind == "call" and expr.children[0].kind == "field"):
                        raise line.error("tuple destructuring requires a method call")
                    destination = f"tuple_{line.path.stem}_{line.number}"
                    token = self.call(expr, env, receiver, line, destination)
                    if not isinstance(token, tuple) or len(token) != len(names):
                        raise line.error(f"expected {len(names)} return values, got {token}")
                    binds = "frame"
                    for index, (name, subtoken) in enumerate(zip(names, token)):
                        key = f"local_{line.path.stem}_{line.number}_{name}"
                        if subtoken == "Unit":
                            value = "VUnit"
                        else:
                            component = f"(asTuple (get {quoted(destination)} frame) !! {index})"
                            value = f"({VALUES[subtoken][0]} ({VALUES[subtoken][1]} {component}))"
                        binds = f"bind {quoted(key)} {value} ({binds})"
                        env[name] = (subtoken, key)
                    self.emit(f"Local (\\frame -> {binds})")
                elif match:
                    name, rhs = match.groups()
                    if name in {"self", "current", "global"}:
                        raise line.error(f"{name} is reserved")
                    key = f"local_{line.path.stem}_{line.number}_{name}"
                    token = self.bind_expression(expression(line, rhs), env, receiver, line, key)
                    env[name] = (token, key)
                elif array_assignment:
                    lhs, rhs = array_assignment.groups()
                    lhs_expr = expression(line, lhs)
                    array_path = self.object_path(lhs_expr.children[0], receiver, line)
                    list_info = self.list_like_info(array_path, line)
                    if list_info is not None:
                        array_path, _ = list_info
                    if self.is_local_list(array_path):
                        element_token, count = self.local_list_info(array_path, line)
                        index_token, index_code = self.expression(lhs_expr.children[1], env, receiver, line)[:2]
                        if index_token != "Int" and index_token not in REF_TYPES:
                            raise line.error("array index must be Int")
                        token, value_code, _ = self.expression(expression(line, rhs), env, receiver, line)
                        if token != element_token:
                            raise line.error(f"array element must be {element_token}")
                        self.local_list_update(array_path, index_code, value_code, element_token, count)
                        continue
                    size = self.array_sizes.get(array_path)
                    if size is None:
                        raise line.error("indexing a non-array field")
                    index_token, index_code = self.expression(lhs_expr.children[1], env, receiver, line)[:2]
                    if index_token != "Int":
                        raise line.error("array index must be Int")
                    token, code = self.expression(expression(line, rhs), env, receiver, line)[:2]
                    if token != "String":
                        raise line.error("array element must be String")
                    access = self.access(array_path)
                    replacement = (f"((Strings.slice 0 (({index_code}) * {size}) {access}) "
                                   f"Strings.++ {code} Strings.++ "
                                   f"(Strings.sliceFrom ((({index_code}) + 1) * {size}) {access}))")
                    self.shared(line, "write-" + ".".join(array_path),
                                f"({self.update(array_path, replacement)}, frame)")
                elif list_like_assignment:
                    base_text, index_text, rhs = list_like_assignment.groups()
                    base_expr = expression(line, base_text)
                    receiver_path = self.object_path(base_expr, receiver, line)
                    info = self.list_like_info(receiver_path, line)
                    if info is None:
                        raise line.error(f"indexing requires a list-like object: {base_text}")
                    array_path, prop = info
                    element_token = array_element_token(prop, self.models)
                    if element_token is None or not isinstance(prop.array_count, int):
                        raise line.error(f"unsupported list-like element type on {prop.name}")
                    if not self.is_local_list(array_path):
                        raise line.error("list-like assignment requires a process-local list")
                    index_token, index_code = self.expression(expression(line, index_text), env, receiver, line)[:2]
                    if index_token != "Int" and index_token not in REF_TYPES:
                        raise line.error("array index must be Int")
                    token, value_code = self.expression(expression(line, rhs), env, receiver, line)[:2]
                    if token != element_token:
                        raise line.error(f"array element must be {element_token}")
                    self.local_list_update(array_path, index_code, value_code, element_token, prop.array_count)
                elif assignment:
                    lhs, rhs = assignment.groups()
                    lhs_expr = expression(line, lhs)
                    base = lhs_expr
                    while base.kind == "field":
                        base = base.children[0]
                    direct_current = (base == Expr("name", "current")
                                      and lhs_expr.children == (Expr("name", "current"),))
                    local_receiver = (base == Expr("name", "current")
                                      or (base == Expr("name", "self") and receiver is not None
                                          and receiver[0:1] == ("current",)))
                    ref_receiver = (base == Expr("name", "self") and receiver is not None
                                    and receiver[0:1] == ("$ref",))
                    if direct_current:
                        field = lhs_expr.value
                        expected = self.current_locals.get(field)
                        if expected is None:
                            raise line.error(f"unknown current local: current.{field}")
                        if expected not in VALUES or expected == "Unit":
                            raise line.error(f"cannot assign a whole model-typed local: current.{field}")
                        key = f"current.{field}"
                        token = self.bind_expression(expression(line, rhs), env, receiver, line, key)
                        if expected != token:
                            raise line.error(f"expected {expected} for current.{field}, got {token}")
                    elif local_receiver:
                        path = self.object_path(lhs_expr, receiver, line)
                        if path in self.receivers:
                            raise line.error(f"cannot assign a whole model-typed local: {'.'.join(path)}")
                        expected = self.field_type(path, line)
                        if expected not in VALUES or expected in {"Unit", "ID"}:
                            raise line.error(f"expected writable {expected} field")
                        key = self.local_key(path)
                        token = self.bind_expression(expression(line, rhs), env, receiver, line, key)
                        if expected != token:
                            raise line.error(f"expected {expected} for {'.'.join(path)}, got {token}")
                    elif ref_receiver:
                        path = self.object_path(lhs_expr, receiver, line)
                        expected = self.field_type(path, line)
                        token, code, _ = self.expression(expression(line, rhs), env, receiver, line)
                        if expected != token or token == "ID":
                            raise line.error(f"expected writable {expected} field")
                        self.ref_method_write(path, token, code, line)
                    else:
                        if base == Expr("name", "self") and receiver is None:
                            raise line.error("self is only available in shared object methods; use current.<field> for process locals or global.<object> for shared objects")
                        path = self.object_path(lhs_expr, receiver, line)
                        expected = self.field_type(path, line)
                        token, code, _ = self.expression(expression(line, rhs), env, receiver, line)
                        if expected != token or token == "ID":
                            raise line.error(f"expected writable {expected} field")
                        self.shared(line, "write-" + ".".join(path), f"({self.update(path, code)}, frame)")
                elif ref_assignment:
                    base_name, field, rhs = ref_assignment.groups()
                    if base_name not in env:
                        raise line.error(f"unknown reference local: {base_name}")
                    base_token, key = env[base_name]
                    if base_token not in REF_TYPES:
                        raise line.error(f"{base_name} is not a reference")
                    self.ref_write(base_token, key, field,
                                   expression(line, rhs), env, receiver, line)
                else:
                    self.call(expression(line), env, receiver, line)
        return falls
