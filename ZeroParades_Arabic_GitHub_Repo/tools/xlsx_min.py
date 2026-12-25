"""
xlsx_min.py - tiny dependency-free .xlsx reader (zipfile + ElementTree). Reads shared strings, inline strings and numbers.
    rows = read_sheet(path, 'Merged')     -> list of rows, each row a list of str (column index = position, '' when empty)
    names = sheet_names(path)
"""
import re, zipfile
import xml.etree.ElementTree as ET

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RNS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _target(z, sheet):
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rid = None
    for s in wb.iter(NS + 'sheet'):
        if s.get('name') == sheet:
            rid = s.get(RNS + 'id')
    if rid is None:
        raise KeyError('sheet not found: ' + sheet)
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    for r in rels:
        if r.get('Id') == rid:
            t = r.get('Target')
            return t.lstrip('/') if t.startswith('/') else 'xl/' + t
    raise KeyError(rid)


def sheet_names(path):
    with zipfile.ZipFile(path) as z:
        return [s.get('name') for s in ET.fromstring(z.read('xl/workbook.xml')).iter(NS + 'sheet')]


def read_sheet(path, sheet):
    with zipfile.ZipFile(path) as z:
        sst = []
        if 'xl/sharedStrings.xml' in z.namelist():
            for si in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(NS + 'si'):
                sst.append(''.join(t.text or '' for t in si.iter(NS + 't')))
        rows = []
        with z.open(_target(z, sheet)) as f:
            for _, el in ET.iterparse(f, events=('end',)):
                if el.tag != NS + 'row':
                    continue
                r = int(el.get('r')) - 1
                cells = {}
                for c in el.iter(NS + 'c'):
                    t = c.get('t'); v = c.find(NS + 'v')
                    if t == 's' and v is not None: val = sst[int(v.text)]
                    elif t == 'inlineStr': val = ''.join(x.text or '' for x in c.iter(NS + 't'))
                    elif v is not None and v.text is not None: val = v.text
                    else: val = ''
                    cells[_col(c.get('r'))] = val
                while len(rows) < r: rows.append([])
                n = (max(cells) + 1) if cells else 0
                rows.append([cells.get(i, '') for i in range(n)])
                el.clear()
        return rows
