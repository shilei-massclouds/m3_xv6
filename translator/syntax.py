import re
from dataclasses import dataclass
from pathlib import Path


class SpecError(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    path: Path
    number: int
    text: str
    indent: int

    def error(self, message):
        return SpecError(f"{self.path}:{self.number}: {message}")


@dataclass(frozen=True)
class Section:
    header: Line
    body: list[Line]

    def flat_body(self):
        for line in self.body:
            if line.indent != self.body[0].indent:
                raise line.error("nested blocks are only supported in methods")
        return self.body


IMPORT = re.compile(r'import\s+"([^"]+)"')


def source_lines(path):
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", lambda match: re.sub(r"[^\n]", " ", match[0]), source, flags=re.S)
    lines = []
    for raw in source.splitlines():
        result = []
        quoted = False
        for char in raw:
            if char == '"':
                quoted = not quoted
            if char == "#" and not quoted:
                break
            result.append(char)
        lines.append("".join(result))
    return lines


def spec_imports(path):
    imports = []
    for number, raw in enumerate(source_lines(path), 1):
        text = raw.strip()
        if not text:
            continue
        indent = len(raw) - len(raw.lstrip())
        if text.startswith("import "):
            line = Line(path, number, text, indent)
            match = IMPORT.fullmatch(text)
            if indent or not match:
                raise line.error('expected a top-level import "path"')
            imports.append(match[1])
    return imports


def sections(path):
    result = []
    pending = None
    depth = 0
    for number, raw in enumerate(source_lines(path), 1):
        text = raw.strip()
        if not text:
            continue
        indent = len(raw) - len(raw.lstrip())
        line = Line(path, number, text, indent)
        if text.startswith("import "):
            match = IMPORT.fullmatch(text)
            if indent or not match:
                raise line.error('expected a top-level import "path"')
            continue
        if pending is not None:
            line = Line(path, pending.number, f"{pending.text} {text}", pending.indent)
        elif not indent:
            if text.endswith(":") or re.match(r"(?:alias|union)\s+", text):
                result.append(Section(line, []))
                continue
            raise line.error("expected a section or function header")
        elif not result:
            raise line.error("expected a section before this statement")

        depth += sum(text.count(mark) for mark in "([")
        depth -= sum(text.count(mark) for mark in ")]")
        if depth < 0:
            raise line.error("unexpected closing delimiter")
        if depth:
            pending = line
        else:
            result[-1].body.append(line)
            pending = None
    if pending is not None:
        raise pending.error("unclosed expression")
    return result


IDENTIFIER = r"[A-Za-z][A-Za-z0-9_]*"
TOKEN = re.compile(rf"{IDENTIFIER}|[0-9]+|&&|\|\||\+\+|==|!=|/=|<=|>=|->|[-+*<>().\[\]:,\\]")
PRECEDENCE = {"||": 1, "&&": 2, "==": 3, "!=": 3, "/=": 3, "<": 3, "<=": 3,
              ">": 3, ">=": 3, "++": 4, "+": 5, "-": 5, "*": 6}


@dataclass(frozen=True)
class Expr:
    kind: str
    value: str = ""
    children: tuple = ()


def expression(line, text=None):
    text = line.text if text is None else text
    tokens = []
    while text.strip():
        text = text.lstrip()
        match = TOKEN.match(text)
        if not match:
            raise line.error(f"unexpected expression text: {text}")
        tokens.append(match[0])
        text = text[match.end():]
    parser = ExpressionParser(line, tokens)
    result = parser.parse()
    if parser.peek():
        raise line.error(f"unexpected token: {parser.peek()}")
    return result


class ExpressionParser:
    def __init__(self, line, tokens):
        self.line = line
        self.tokens = tokens
        self.position = 0

    def peek(self):
        return self.tokens[self.position] if self.position < len(self.tokens) else ""

    def take(self, expected=None):
        token = self.peek()
        if not token or (expected is not None and token != expected):
            raise self.line.error(f"expected {expected or 'an expression'}, got {token or 'end of line'}")
        self.position += 1
        return token

    def parse(self, minimum=1):
        token = self.take()
        if token == "(":
            left = self.parse()
            if self.peek() == ",":
                elements = [left]
                while self.peek() == ",":
                    self.take()
                    elements.append(self.parse())
                self.take(")")
                left = Expr("tuple", children=tuple(elements))
            else:
                self.take(")")
        elif token == "-":
            left = Expr("negate", children=(self.parse(7),))
        elif token == "\\":
            parameter = self.take()
            if not re.fullmatch(IDENTIFIER, parameter):
                raise self.line.error("expected a lambda parameter")
            self.take("->")
            left = Expr("lambda", parameter, (self.parse(),))
        elif token == "[":
            elements = []
            if self.peek() != "]":
                elements.append(self.parse())
                while self.peek() == ",":
                    self.take()
                    elements.append(self.parse())
            self.take("]")
            left = Expr("list", children=tuple(elements))
        elif re.fullmatch(IDENTIFIER, token):
            left = Expr("name", token)
        elif token.isdecimal():
            left = Expr("integer", str(int(token)))
        else:
            raise self.line.error(f"unexpected token: {token}")

        while True:
            token = self.peek()
            if token == ".":
                self.take()
                field = self.take()
                if not re.fullmatch(IDENTIFIER, field):
                    raise self.line.error("expected a field name")
                left = Expr("field", field, (left,))
            elif token == "[":
                self.take()
                if self.peek() == ":":
                    start = Expr("integer", "0")
                    self.take(":")
                    end = () if self.peek() == "]" else (self.parse(),)
                    self.take("]")
                    left = Expr("slice", children=(left, start, *end))
                else:
                    first = self.parse()
                    if self.peek() == ":":
                        self.take(":")
                        end = () if self.peek() == "]" else (self.parse(),)
                        self.take("]")
                        left = Expr("slice", children=(left, first, *end))
                    else:
                        self.take("]")
                        left = Expr("index", children=(left, first))
            elif token == "(":
                self.take()
                args = []
                if self.peek() != ")":
                    args.append(self.parse())
                    while self.peek() == ",":
                        self.take()
                        args.append(self.parse())
                self.take(")")
                left = Expr("call", children=(left, *args))
            elif PRECEDENCE.get(token, 0) >= minimum:
                precedence = PRECEDENCE[self.take()]
                right = self.parse(precedence + (0 if token in {"++", "&&", "||"} else 1))
                left = Expr("binary", token, (left, right))
            else:
                return left
