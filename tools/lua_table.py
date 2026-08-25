"""Parse and rewrite the game's `["key"] = [=[value]=],` localisation tables.

The shipped files say "DO NOT EDIT -- exported by Excel macro", so they are
machine-generated and regular. Values use Lua long brackets, which means no
escaping: a value may contain quotes and newlines verbatim.
"""
import re

ENTRY = re.compile(r'(?P<indent>^[ \t]*)\[\s*"(?P<key>[^"]+)"\s*\]\s*=\s*'
                   r'\[=\[(?P<val>.*?)\]=\]\s*,[ \t]*$',
                   re.M | re.S)

def parse(text):
    """-> dict key -> value (in file order)."""
    out = {}
    for m in ENTRY.finditer(text):
        out[m.group('key')] = m.group('val')
    return out

def replace(text, new_values):
    """Rewrite only the listed keys, leaving every other byte untouched.

    Returns (new_text, replaced_keys, missing_keys).
    """
    replaced, missing = set(), set(new_values) 
    def sub(m):
        k = m.group('key')
        if k not in new_values:
            return m.group(0)
        replaced.add(k)
        missing.discard(k)
        return '%s["%s"] = [=[%s]=],' % (m.group('indent'), k, new_values[k])
    return ENTRY.sub(sub, text), replaced, missing
