"""LaTeX -> readable Unicode, enough for titles, names and venues (search and display)."""
import re
import unicodedata

# --- LaTeX -> readable Unicode (enough for titles and names) -------------------
ACCENTS = {'"': '\u0308', "'": '\u0301', '`': '\u0300', '^': '\u0302', '~': '\u0303',
           '=': '\u0304', '.': '\u0307', 'c': '\u0327', 'v': '\u030c', 'u': '\u0306',
           'H': '\u030b', 'r': '\u030a', 'k': '\u0328', 'd': '\u0323', 'b': '\u0331'}
SYMBOLS = {'o': 'ø', 'O': 'Ø', 'ss': 'ß', 'ae': 'æ', 'AE': 'Æ', 'oe': 'œ', 'OE': 'Œ',
           'aa': 'å', 'AA': 'Å', 'l': 'ł', 'L': 'Ł', 'i': 'ı', 'j': 'ȷ', 'dh': 'ð', 'th': 'þ'}
ACC_RE = re.compile(r'\\([`\'"^~=.])\s*(?:\{\s*(\\?[A-Za-z])\s*\}|(\\?[A-Za-z]))'
                    r'|\\([cvuHrkdb])(?:\s*\{\s*(\\?[A-Za-z])\s*\}|\s+(\\?[A-Za-z]))')
SYM_RE = re.compile(r'\\(ss|ae|AE|oe|OE|aa|AA|dh|th|[oOlLij])(?![A-Za-z])\s*')


def latex_to_text(s):
    def acc(m):
        mark = ACCENTS[m.group(1) or m.group(4)]
        base = m.group(2) or m.group(3) or m.group(5) or m.group(6)
        base = {'\\i': 'i', '\\j': 'j'}.get(base, base)
        return unicodedata.normalize('NFC', base + mark)
    s = ACC_RE.sub(acc, s)
    s = SYM_RE.sub(lambda m: SYMBOLS[m.group(1)], s)
    s = re.sub(r'\\([&%$#_{}@ ])', r'\1', s)
    s = s.replace('---', '—').replace('--', '–').replace('~', ' ')
    s = re.sub(r'\\[A-Za-z]+\s*', '', s)        # other commands (\emph, \textit, ...): drop the name
    s = s.replace('{', '').replace('}', '').replace('$', '')
    return re.sub(r'\s+', ' ', s).strip()
