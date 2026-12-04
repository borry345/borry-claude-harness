"""Secret file names, key value patterns and redact(). Imports no other part."""
import re


# ---- secrets: file names, key values, the commit scan (rules secret-read, secret-file-write, secret-write, secret-commit) ----
SECRET_EXAMPLE_ENDS = (".example", ".sample", ".template")


SECRET_FIXED_NAMES = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials.json"}


SECRET_KEY_FILE = re.compile(r"[^.\s\[\]*?\"'][^\s\[\]*?\"']*\.(?:pem|key|p12|pfx)")


# (kind, pattern): key values with a known prefix. The kind goes into the text and the log; the value never does.
SECRET_VALUES = (
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-)?[A-Za-z0-9_\-]{20,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


SECRET_NAMED_VALUE = re.compile(r"""(?i)\b[\w.\-]*(?:password|passwd|secret|token|api[_\-]?key|apikey|access[_\-]?key|private[_\-]?key)[\w.\-]*["']?\s*[:=]\s*["']?([A-Za-z0-9+/_=\-]{16,})["']?""")


# Places where the grammar fixes where the value sits, so it is cut whatever it looks like (used by redact only).
VALUE = r"""(?:"[^"]*"|'[^']*'|[^\s"']+)"""


SECRET_SLOTS = (
    re.compile(r"""(?i)((?<![\w-])(?:-u|--user|--proxy-user)(?:\s+|=|(?<=-u)))(["']?[^\s:"']*:)(%s)""" % VALUE),
    re.compile(r"""(?i)(--[\w-]*(?:token|password|passwd|secret|api-?key|access-?key|private-?key)[\w-]*(?<!file)(?<!path)(?:\s+|=))()(?![-<])(%s)""" % VALUE),
    re.compile(r"""(?i)((?<![\w-])(?:proxy-)?authorization["']?\s*[:=]\s*["']?(?:(?:bearer|basic|token|digest)\s+)?)()(?![<])([^\s"']+)"""),
    re.compile(r"""(?i)((?<![\w-])x-(?:api-key|auth-token)["']?\s*[:=]\s*["']?)()(?![<])([^\s"']+)"""),
)


WORD_SPLIT = r"[\s\"'`(),;<>|&{}\[\]]+"


def is_secret_name(base):
    """True when a file name is a secret file's: .env and .env.* (not the example kinds), *.pem, *.key, *.p12, *.pfx, the ssh key names
    (not .pub), credentials.json."""
    b = str(base or "").lower()
    if b == ".env":
        return True
    if b.startswith(".env."):
        return not b.endswith(SECRET_EXAMPLE_ENDS)
    return b in SECRET_FIXED_NAMES or SECRET_KEY_FILE.fullmatch(b) is not None


class SecretNames:
    """Stands in for a file name where seg_reveals and names_path take one: `operand` judges one word, `inline` the text of a script."""

    @staticmethod
    def operand(text):
        base = re.split(r"[/:=,@]", str(text or "").replace("\\", "/"))[-1].rstrip("~")
        return bool(base) and is_secret_name(base)

    @staticmethod
    def inline(text):
        return any(SecretNames.operand(tok) for tok in re.split(WORD_SPLIT, str(text or "")))


SECRET = SecretNames()


def value_hits(text):
    """[(line number, kind)] for each key value with a known prefix in the text, once per line and kind."""
    found = []
    for number, line in enumerate(str(text).split("\n"), 1):
        for kind, pattern in SECRET_VALUES:
            if pattern.search(line):
                found.append((number, kind))
    return found


def _cut(value):
    """The placeholder for a value, inside the quotes it was given in."""
    quote = value[0] if value[:1] in ("'", '"') and value[-1:] == value[0] else ""
    return quote + "<secret value>" + quote


def redact(text):
    """The text with each key value (known prefix, or a random value behind a secret-like name) replaced by <kind>. What the logs and the
    failure state keep passes through here."""
    text = str(text)
    kinds = []  # a replaced value waits as a private-use stand-in, so the later rules never cut into its <kind> text

    def stand_in(kind):
        kinds.append("<%s>" % kind)
        return "<\ue000%d\ue001>" % (len(kinds) - 1)

    for kind, pattern in SECRET_VALUES:
        text = pattern.sub(lambda m, kind=kind: stand_in(kind), text)

    for slot in SECRET_SLOTS:
        text = slot.sub(lambda m: m.group(1) + m.group(2) + _cut(m.group(3)), text)

    def named(m):
        v = m.group(1)
        if len(v) >= 20 and re.search(r"[A-Za-z]", v) and re.search(r"\d", v) and entropy(v) >= 3.5:
            return m.group(0).replace(v, "<secret value>")
        return m.group(0)

    text = SECRET_NAMED_VALUE.sub(named, text)
    return re.sub(r"<\ue000(\d+)\ue001>", lambda m: kinds[int(m.group(1))], text)


def entropy(value):
    import math
    return -sum(c / len(value) * math.log2(c / len(value)) for c in (value.count(ch) for ch in set(value)))


def random_lines(text):
    """Line numbers where a secret-like name is given a 20+ character value that mixes letters and digits with entropy of 3.5 or more."""
    lines = []
    for number, line in enumerate(str(text).split("\n"), 1):
        for m in SECRET_NAMED_VALUE.finditer(line):
            v = m.group(1)
            if len(v) >= 20 and re.search(r"[A-Za-z]", v) and re.search(r"\d", v) and entropy(v) >= 3.5:
                lines.append(number)
                break
    return lines
