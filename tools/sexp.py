"""Minimal S-expression reader/writer for KiCad files."""
import re

_TOKEN = re.compile(r'\s*(?:(\()|(\))|("(?:[^"\\]|\\.)*")|([^\s()"]+))')


class Sym(str):
    """Unquoted atom."""


def parse(text):
    stack, cur = [], []
    pos = 0
    while True:
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            break
        pos = m.end()
        lp, rp, s, a = m.groups()
        if lp:
            stack.append(cur)
            cur = []
        elif rp:
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif s is not None:
            cur.append(re.sub(r'\\(.)', lambda e: '\n' if e.group(1) == 'n' else e.group(1), s[1:-1]))
        else:
            cur.append(Sym(a))
    return cur[0] if len(cur) == 1 else cur


def _atom(x):
    if isinstance(x, Sym):
        return str(x)
    if isinstance(x, bool):
        return 'yes' if x else 'no'
    if isinstance(x, (int, float)):
        if isinstance(x, float):
            s = f'{x:.4f}'.rstrip('0').rstrip('.')
            return '0' if s in ('-0', '') else s
        return str(x)
    s = str(x).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')
    return f'"{s}"'


def dump(node, indent=0):
    if not isinstance(node, list):
        return _atom(node)
    tabs = '\t' * indent
    if all(not isinstance(c, list) for c in node):
        return tabs + '(' + ' '.join(_atom(c) for c in node) + ')'
    out = tabs + '('
    first = True
    for c in node:
        if isinstance(c, list):
            out += '\n' + dump(c, indent + 1)
        else:
            out += ('' if first else ' ') + _atom(c)
        first = False
    return out + '\n' + tabs + ')'


def find(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def findall(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]
