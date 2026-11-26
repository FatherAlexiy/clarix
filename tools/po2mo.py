"""Компиляция django.po -> django.mo без msgfmt"""

import struct
import sys
from pathlib import Path

PO_PATH = Path(sys.argv[1] if len(sys.argv) > 1 else 'locale/en/LC_MESSAGES/django.po')


def parse_po(text):
    entries = []
    msgid = msgstr = None
    state = None

    def flush():
        if msgid is not None and msgstr is not None:
            entries.append((msgid, msgstr))

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('msgid '):
            flush()
            msgid, msgstr, state = line[6:].strip(), None, 'id'
            msgid = msgid[1:-1] if msgid.startswith('"') and msgid.endswith('"') else msgid
        elif line.startswith('msgstr '):
            state = 'str'
            msgstr = line[7:].strip()
            msgstr = msgstr[1:-1] if msgstr.startswith('"') and msgstr.endswith('"') else msgstr
        elif line.startswith('"') and line.endswith('"'):
            if state == 'id':
                msgid += line[1:-1]
            elif state == 'str':
                msgstr += line[1:-1]
    flush()
    return dict(entries)


def unescape(s):
    return s.replace('\\n', '\n').replace('\\t', '\t').replace('\\"', '"').replace('\\\\', '\\')


def build_mo(entries):
    keys = [unescape(k).encode('utf-8') for k, _ in entries.items()]
    vals = [unescape(v).encode('utf-8') for _, v in entries.items()]
    n = len(keys)
    keystart = 7 * 4 + 16 * n
    valuestart = keystart + sum(len(k) + 1 for k in keys)
    koffsets, voffsets = [], []
    kdata = vdata = b''
    for k, v in zip(keys, vals, strict=True):
        koffsets.append((len(k), len(kdata)))
        voffsets.append((len(v), len(vdata)))
        kdata += k + b'\x00'
        vdata += v + b'\x00'
    output = struct.pack('Iiiiiii', 0x950412DE, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    for length, offset in koffsets:
        output += struct.pack('ii', length, keystart + offset)
    for length, offset in voffsets:
        output += struct.pack('ii', length, valuestart + offset)
    output += kdata + vdata
    return output


po_text = PO_PATH.read_text(encoding='utf-8')
entries = parse_po(po_text)
mo = build_mo(entries)
mo_path = PO_PATH.with_suffix('.mo')
mo_path.write_bytes(mo)
print(f'{PO_PATH}: {len(entries)} entries (в т.ч. заголовок) -> {mo_path} ({len(mo)} bytes)')
