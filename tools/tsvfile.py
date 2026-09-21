"""One TSV dialect for the whole project, readable from both Python and JS.

The pages parse a table by splitting on tabs, which is the obvious thing to do
in a browser and cannot handle csv quoting. Python's csv.writer, left to
itself, wraps any field containing a quote character and doubles the quotes
inside it -- so a line like  Наблюдающий ИИ "Спесия"  came back from a
round trip with its quotes multiplied, and multiplied again on the next save.

The fix is to have no quoting at all. Tabs and newlines are the only characters
that could break a row, and both are escaped on the way out, so a field never
needs quoting and a naive split is exactly right.
"""
import csv


def read(path):
    """Rows as dicts. Understands the old quoted files as well as the new ones."""
    with open(path, encoding='utf-8', newline='') as f:
        first = f.readline()
        f.seek(0)
        if '"' in first or _looks_quoted(f):
            f.seek(0)
            return list(csv.DictReader(f, delimiter='\t'))
        f.seek(0)
        return list(csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE))


def _looks_quoted(f):
    """A field that starts and ends with a quote is the old dialect."""
    for line in f:
        for cell in line.rstrip('\n').split('\t'):
            if len(cell) > 1 and cell[0] == '"' and cell[-1] == '"':
                return True
    return False


def esc(v):
    v = '' if v is None else str(v)
    return v.replace('\t', ' ').replace('\r\n', '\n').replace('\n', '\\n')


def write(path, head, rows, atomic=True):
    """Plain tab-joined lines, no quoting. Written atomically by default."""
    body = ['\t'.join(head)]
    for r in rows:
        body.append('\t'.join(esc(r.get(h, '') if isinstance(r, dict) else r[i])
                              for i, h in enumerate(head)))
    text = '\n'.join(body) + '\n'
    if not atomic:
        open(path, 'w', encoding='utf-8', newline='').write(text)
        return
    tmp = path.with_suffix(path.suffix + '.tmp')
    open(tmp, 'w', encoding='utf-8', newline='').write(text)
    tmp.replace(path)


class writer:
    """Row-at-a-time writing in the same dialect, for code that streams rows."""

    def __init__(self, f):
        self.f = f

    def writerow(self, cells):
        self.f.write('\t'.join(esc(c) for c in cells) + '\n')
