"""The ``@string`` table of strings.bib (name -> full name).

A name is ``<type>-<owner>-<acronym>[-<variant>]``, for instance
``j-ieee-tip`` or ``w-ieee-cvprw-past``.  The type tells in which BibTeX
fields the string can be used (see ``FIELD_TYPES``); the owner (publisher or
society) is given only for those of ``OWNERS``.
"""
from __future__ import annotations

import os
from typing import Dict, Tuple

from ..bibparse import parse
from .settings import settings

#: Types of string accepted by each BibTeX field.
FIELD_TYPES: Dict[str, Tuple[str, ...]] = {
    'journal':   ('j', 'e'),
    'booktitle': ('c', 'w', 'b'),
    'series':    ('s',),
    'publisher': ('p',),
    'address':   ('city',),
    'location':  ('city',),
}
OWNERS = frozenset({'ieee', 'ieeeacm', 'acm', 'springer', 'elsevier', 'wiley', 'informa',
                    'sage', 'mdpi', 'frontiers', 'oxford', 'spie', 'iop', 'iet',
                    'acpi', 'aims', 'allerton', 'annurev', 'apa', 'compositio', 'cspm', 'cup',
                    'degruyter', 'ems', 'iaes', 'informs', 'intlpress', 'jmir', 'jstor', 'kcgs',
                    'modestum', 'msp', 'nnp', 'sbmac', 'scitepress', 'sgs', 'siam', 'ucpress', 'wk',
                    'ams', 'edp', 'ims', 'isoc', 'nit', 'pas', 'tai', 'wsp',
                    'begell', 'impa', 'usenix'})
#: Types whose name contains the acronym of a venue.
VENUE_TYPES = frozenset({'j', 'e', 'c', 'w', 'b', 's'})

_CACHE: Dict[Tuple[str, float], Dict[str, str]] = {}


def load_strings() -> Dict[str, str]:
    """The strings of ``strings.bib``; read again only when the file changes."""
    path = settings.strings_file()
    key = (path, os.path.getmtime(path))
    if key not in _CACHE:
        with open(path, encoding="utf-8") as f:
            blocks = parse(f.read())
        table: Dict[str, str] = {}
        low: Dict[str, str] = {}
        for block in blocks:
            if block[0] != 'string':
                continue
            name, parts = block[2]['name'], block[2]['parts']
            value = ''.join(low.get(v.lower(), v) if kind == 'macro' else v for kind, v in parts)
            low[name.lower()] = table[name] = value
        _CACHE.clear()
        _CACHE[key] = table
    return _CACHE[key]


def string_type(name: str) -> str:
    return name.split('-', 1)[0] if '-' in name else ''


def strings_for(field: str, table: Dict[str, str]) -> Dict[str, str]:
    """The strings of *table* that can be used in this field."""
    types = FIELD_TYPES[field]
    return {k: v for k, v in table.items() if string_type(k) in types}


def acronym_of_name(name: str) -> str:
    """``j-ieee-tip`` -> ``tip``, ``w-ieee-cvprw-past`` -> ``cvprw``."""
    parts = name.split('-')[1:]
    if len(parts) > 1 and parts[0] in OWNERS:
        parts = parts[1:]
    return parts[0] if parts else ''
