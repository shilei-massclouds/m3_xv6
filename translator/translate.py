import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from string import Template

from syntax import Expr, IDENTIFIER, Line, Section, SpecError, expression, sections


TYPES = {"Int": "IntToken", "String": "Strings.StringToken"}
CONSTRUCTORS = {"newInt": ("newIntToken", 0), "newIntInRange": ("newIntTokenInRange", 2),
                "newString": ("Strings.newStringToken", 0)}
OPERATORS = {"&&": ".&&.", "||": ".||.", "++": "Strings.++", "!=": "/="}
IMPORTS = """import Prelude hiding ((==), (/=), (<), (<=), (>), (>=), id)
import Primitives.ID (ID, newID)
import Primitives.IntToken
import qualified Primitives.StringToken as Strings"""


@dataclass(frozen=True)
class Field:
    name: str
    type_name: str
    initializer: Expr
    line: Line


@dataclass(frozen=True)
class Model:
    name: str
    props: list[Field]
    methods: list[Section]
    entry: Section | None


def module_name(path):
    if path.stem == "__verify__":
        return "Main"
    name = path.stem[:1].upper() + path.stem[1:]
    if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", name) or name == "Main":
        raise SpecError(f"{path}: invalid or reserved module name: {name}")
    return name


def fields(section):
    result = []
    names = {"id"}
    for line in section.body:
        match = re.fullmatch(rf"([a-z][A-Za-z0-9_]*)\s*:\s*({IDENTIFIER})\s*=\s*(.+)", line.text)
        if not match:
            raise line.error("expected a named field with a type and initializer")
        name, type_name, initializer = match.groups()
        if name in names:
            raise line.error(f"duplicate or reserved field: {name}")
        names.add(name)
        result.append(Field(name, type_name, expression(line, initializer), line))
    return result


def model(path, name):
    blocks = sections(path)
    if not blocks or blocks[0].header.text != "props:":
        raise SpecError(f"{path}: expected a props section")
    props = fields(blocks[0])
    methods = []
    entry = None
    for section in blocks[1:]:
        if section.header.text == "entry():" and entry is None:
            entry = section
        elif re.fullmatch(rf"[a-z][A-Za-z0-9_]*\(.*\)\s*->\s*{IDENTIFIER}:", section.header.text):
            methods.append(section)
        else:
            raise section.header.error("expected a method or entry()")
    if entry is not None and methods:
        raise entry.header.error("methods on process models are not supported yet")
    return Model(name, props, methods, entry)


def render(expr, line, bindings, process_props=None):
    def sub(term):
        return render(term, line, bindings, process_props)

    kind, value, terms = expr.kind, expr.value, expr.children
    if kind == "name":
        if value not in bindings:
            raise line.error(f"unknown name: {value}")
        return bindings[value]
    if kind == "integer":
        return value
    if kind == "field":
        base = terms[0]
        if (process_props and base.kind == "field" and base.children == (Expr("name", "global"),)
                and value in process_props.get(base.value, ())):
            return f"{sub(base)}.props.{value}"
        return f"{sub(base)}.{value}"
    if kind == "negate":
        return f"(negate {sub(terms[0])})"
    if kind == "binary":
        left, right = map(sub, terms)
        return f"({left} {OPERATORS.get(value, value)} {right})"
    if kind == "slice":
        receiver, start, *end = map(sub, terms)
        return f"(Strings.slice {start} {end[0]} {receiver})" if end else f"(Strings.sliceFrom {start} {receiver})"
    callee, *args = terms
    constructor = CONSTRUCTORS.get(callee.value) if callee.kind == "name" else None
    if constructor is None or len(args) != constructor[1]:
        raise line.error("unsupported function call in expression")
    return f"({' '.join([constructor[0], *map(sub, args)])})" if args else constructor[0]


def haskell_type(type_name, line):
    if type_name not in TYPES:
        raise line.error(f"unsupported primitive type: {type_name}")
    return TYPES[type_name]


def record(name, members):
    return f"data {name} = {name} {{\n    " + ",\n    ".join(members) + "\n}"


def initialized_props(props):
    bindings = {}
    initializers = []
    for prop in props:
        value = render(prop.initializer, prop.line, bindings)
        bindings[prop.name] = f"initial_{prop.name}"
        initializers.append(f"    {bindings[prop.name]} <- {value}\n")
    return "".join(initializers), [f"{name} = {value}" for name, value in bindings.items()]


def method_body(section, bindings, props):
    bindings = bindings.copy()
    definitions = []
    receiver_version = 0
    for index, line in enumerate(section.body, 1):
        if line.text.startswith("RETURN "):
            if index != len(section.body):
                raise line.error("RETURN must be the last statement of a method")
            value = render(expression(line, line.text.removeprefix("RETURN ")), line, bindings)
            result = f"({bindings['self']}, {value})"
            if not definitions:
                return f"    {result}"
            return "    let " + "\n        ".join(definitions) + f"\n    in {result}"

        statement = re.fullmatch(r"(let\s+|self\.)([a-z][A-Za-z0-9_]*)\s*=\s*(.+)", line.text)
        if not statement:
            raise line.error("expected let, self.<property> assignment, or RETURN in method")
        target, name, rhs = statement.groups()
        if target == "self.":
            if name not in props:
                raise line.error(f"unknown or read-only property: {name}")
            value = render(expression(line, rhs), line, bindings)
            receiver_version += 1
            receiver = f"receiver{receiver_version}"
            definitions.append(f"{receiver} = {bindings['self']} {{{name} = {value}}}")
            bindings["self"] = receiver
        else:
            if name == "self":
                raise line.error("self is reserved")
            value = render(expression(line, rhs), line, bindings)
            local = f"value{index}_{name}"
            definitions.append(f"{local} = {value}")
            bindings[name] = local
    raise section.header.error("method requires a final RETURN expression")


def object_source(spec):
    methods = []
    names = []
    props = {prop.name for prop in spec.props}
    for section in spec.methods:
        header = section.header
        match = re.fullmatch(rf"([a-z][A-Za-z0-9_]*)\((.*)\)\s*->\s*({IDENTIFIER}):", header.text)
        method_name, params, result_type = match.groups()
        if method_name in names:
            raise header.error(f"duplicate method: {method_name}")
        names.append(method_name)
        params = [part.strip() for part in params.split(",")] if params.strip() else []
        bindings = {"self": "receiver"}
        types = [spec.name]
        for parameter in params:
            match = re.fullmatch(rf"([a-z][A-Za-z0-9_]*)\s*:\s*({IDENTIFIER})", parameter)
            if not match or match[1] in bindings:
                raise header.error(f"invalid parameter: {parameter}")
            name, type_name = match.groups()
            bindings[name] = f"arg_{name}"
            types.append(haskell_type(type_name, header))
        result = haskell_type(result_type, header)
        signature = f"{', '.join(types)}" if len(types) == 1 else f"({', '.join(types)})"
        arguments = ", ".join(bindings.values())
        if params:
            arguments = f"({arguments})"
        body = method_body(section, bindings, props)
        methods.append(f"{method_name} :: {signature} -> ({spec.name}, {result})\n"
                       f"{method_name} {arguments} =\n{body}\n")
    exports = ", ".join([f"{spec.name}(..)", f"new{spec.name}", *names])
    members = ["id :: ID"] + [f"{prop.name} :: {haskell_type(prop.type_name, prop.line)}" for prop in spec.props]
    initializers, assignments = initialized_props(spec.props)
    fields_text = ", ".join(["id = identity", *assignments])
    return (f"{{-# LANGUAGE OverloadedRecordDot #-}}\n\nmodule {spec.name} ({exports}) where\n\n{IMPORTS}\n\n"
            f"{record(spec.name, members)}\n\nnew{spec.name} :: Proof {spec.name}\nnew{spec.name} = do\n"
            f"    identity <- newID\n{initializers}    pure {spec.name} {{{fields_text}}}\n\n"
            + "\n".join(methods)).rstrip() + "\n"


def process_source(spec, shared):
    name = spec.name
    steps = []
    for index, line in enumerate(spec.entry.body):
        call = expression(line)
        if call.kind != "call":
            raise line.error("expected a call to a method of the shared object")
        callee, *args = call.children
        if callee.kind != "field" or callee.children != (Expr("field", shared.name, (Expr("name", "global"),)),):
            raise line.error(f"expected a call on global.{shared.name}")
        arguments = ["shared", *(render(arg, line, {"self": "local"}) for arg in args)]
        argument = arguments[0] if not args else f"({', '.join(arguments)})"
        steps.append(f"step{index} :: Step\nstep{index} (currentArgs, local, shared) =\n"
                     f"    let (nextShared, _) = {shared.type_name}.{callee.value} {argument}\n"
                     "    in (currentArgs, local, nextShared, Advance)\n")
    members = [f"{prop.name} :: {haskell_type(prop.type_name, prop.line)}" for prop in spec.props]
    local = record("Local", members) if members else "data Local = Local"
    initializers, assignments = initialized_props(spec.props)
    initial_local = f"(Local {{{', '.join(assignments)}}})" if assignments else "Local"
    step_list = ", ".join(f"step{index}" for index in range(len(steps)))
    cursor = "At 0" if steps else "Done"
    return f"""{{-# LANGUAGE OverloadedRecordDot #-}}

module {name} (Cursor(..), CursorUpdate(..), Local(..), {name}(..), lookupStep, new{name}) where

import qualified {shared.type_name}
{IMPORTS}

{local}

data Cursor = At Int | Done deriving (Eq)

data CursorUpdate = Advance | Jump Int | Finish

type Step = ((), Local, {shared.type_name}.{shared.type_name}) -> ((), Local, {shared.type_name}.{shared.type_name}, CursorUpdate)

{record(name, ['id :: ID', 'steps :: [Step]', 'cursor :: Cursor', 'args :: ()', 'props :: Local'])}

new{name} :: Proof {name}
new{name} = do
    identity <- newID
{initializers}    pure {name} {{id = identity, steps = [{step_list}], cursor = {cursor}, args = (), props = {initial_local}}}

lookupStep :: Int -> {name} -> Maybe Step
lookupStep position proc = lookup position (zip [0..] proc.steps)

""" + "\n".join(steps)


def scheduled_targets(line, keyword, slots):
    result = []
    for target in line.text.removeprefix(keyword + " ").split(","):
        match = re.fullmatch(r"global\.([a-z][A-Za-z0-9_]*)", target.strip())
        if not match or match[1] not in slots or slots[match[1]] in result:
            raise line.error(f"invalid or duplicate process: {target.strip()}")
        result.append(slots[match[1]])
    return result


def main_body(section, processes, slots):
    process_props = {name: {prop.name for prop in spec.props} for name, spec in processes.items()}
    version = 0
    bindings = {"global": "global0"}
    local_versions = {}
    body = ["        global0 <- newGlobal"]
    lines = iter(section.body)
    for line in lines:
        text = line.text
        if text.startswith("let "):
            match = re.fullmatch(r"let\s+([a-z][A-Za-z0-9_]*)\s*=\s*(.+)", text)
            if not match or match[1] == "global":
                raise line.error("expected a local binding with let")
            name, source = match.groups()
            value = render(expression(line, source), line, bindings, process_props)
            local_versions[name] = local_versions.get(name, 0) + 1
            generated = f"value{local_versions[name]}_{name}"
            body.append(f"        let {generated} = {value}")
            bindings[name] = generated
        elif text.startswith("START "):
            targets = scheduled_targets(line, "START", slots)
            join = next(lines, None)
            if join is None or not join.text.startswith("JOIN "):
                raise line.error("START must be followed immediately by JOIN")
            if set(targets) != set(scheduled_targets(join, "JOIN", slots)):
                raise join.error("START and JOIN must target the same processes")
            current = bindings["global"]
            version += 1
            bindings["global"] = f"global{version}"
            body.extend([
                f"        global{version} <- case schedule [{', '.join(targets)}] {current} of",
                "            Left message -> error message",
                "            Right nextGlobal -> pure nextGlobal",
            ])
        elif text.startswith("ensures(") and text.endswith(")"):
            result = render(expression(line, text[8:-1]), line, bindings, process_props)
            body.append(f"        ensure {result}")
        else:
            raise line.error("unsupported statement in main()")
    body.append("        pure ()")
    return "\n".join(body)


def main_source(path, models, template):
    blocks = sections(path)
    if [block.header.text for block in blocks] != ["globals:", "main():"]:
        raise SpecError(f"{path}: expected globals followed by main()")
    globals_ = fields(blocks[0])
    for field in globals_:
        if field.type_name not in models:
            raise field.line.error(f"unknown model: {field.type_name}")
        expected = Expr("call", children=(Expr("name", f"new{field.type_name}"),))
        if field.initializer != expected:
            raise field.line.error(f"expected new{field.type_name}()")
    shared = [field for field in globals_ if models[field.type_name].entry is None]
    processes = {field.name: models[field.type_name] for field in globals_ if models[field.type_name].entry is not None}
    process_types = {spec.name for spec in processes.values()}
    if len(shared) != 1 or len(process_types) != 1:
        raise SpecError(f"{path}: expected one shared object and one process type in globals")
    process_type = next(iter(process_types))
    slots = {name: name[:1].upper() + name[1:] for name in processes}
    members = ["id :: ID"] + [f"{field.name} :: {field.type_name}" for field in globals_]
    initializers = "\n".join(f"    initial_{field.name} <- new{field.type_name}" for field in globals_)
    assignments = ", ".join(["id = identity", *(f"{field.name} = initial_{field.name}" for field in globals_)])
    get_slots = "\n".join(f"getProc {slot} global = global.{name}" for name, slot in slots.items())
    set_slots = "\n".join(f"setProc {slot} proc global = global {{{name} = proc}}" for name, slot in slots.items())
    main = template.substitute(shared_type=shared[0].type_name, shared_field=shared[0].name,
                               process_type=process_type, global_record=record("Global", members),
                               initializers=initializers, assignments=assignments, slots=" | ".join(slots.values()),
                               get_slots=get_slots, set_slots=set_slots, body=main_body(blocks[1], processes, slots))
    return main, shared[0]


def translate(source_dir, output_dir, template_dir):
    models = {}
    entry = source_dir / "__verify__.spec"
    if not entry.is_file():
        raise SpecError(f"{entry}: missing entry spec")
    for path in sorted(source_dir.glob("*.spec")):
        name = module_name(path)
        if name == "Main":
            continue
        if name in models:
            raise SpecError(f"{path}: duplicate module name: {name}")
        models[name] = model(path, name)
    template = Template((template_dir / "Main.hs.in").read_text(encoding="utf-8"))
    main, shared = main_source(entry, models, template)
    outputs = {name: process_source(spec, shared) if spec.entry is not None else object_source(spec)
               for name, spec in models.items()}
    outputs["Main"] = main
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, body in outputs.items():
        path = output_dir / f"{name}.hs"
        path.write_text(body, encoding="utf-8")
        print(path)


def main():
    parser = argparse.ArgumentParser(description="Translate a project of .spec files to Haskell")
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--templates", type=Path, default=Path(__file__).resolve().parents[1] / "library" / "templates")
    args = parser.parse_args()
    try:
        translate(args.source_dir, args.output_dir, args.templates)
    except (SpecError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
