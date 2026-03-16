"""Parser and writer for FiveM .cfg files."""
from __future__ import annotations
import re
from pathlib import Path
from dataclasses import dataclass, field


# Directives that take ONE argument (the argument goes in `value`, `key` stays "")
_SINGLE_ARG = {
    "ensure", "start", "stop", "exec",
    "add_principal", "remove_principal",
    "add_ace", "remove_ace",
    "load_server_icon",
}

# Directives that take TWO args: first is key, second is value
_KEY_VALUE = {"set", "setr", "sets"}


@dataclass
class CfgEntry:
    line_no: int        # 1-based original line number (0 = new/added row)
    directive: str      # command word
    key: str            # second token for key=value cmds; empty for single-arg
    value: str          # the value (or sole argument for single-arg cmds)
    comment: str = ""
    raw: str = ""


def parse_cfg(path: str) -> list[CfgEntry]:
    entries: list[CfgEntry] = []
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return entries

    for i, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        # Separate trailing inline comment — only strip  "  # text" at end of line,
        # not a # that appears inside a quoted token (e.g. license keys, URLs)
        comment = ""
        # Check if there's a # that is NOT inside quotes
        # Strategy: only treat "  #" (two+ spaces before #) as a comment delimiter
        m_cmt = re.search(r'(?<!\S)  #\s+(.*)$', line)
        if not m_cmt:
            # Also handle case where # is after a closing quote with space
            m_cmt = re.search(r'["\']\s+#\s+(.*)$', line)
        if m_cmt:
            comment = m_cmt.group(1)
            line = line[:m_cmt.start()].strip()

        # ── set / setr / sets  key  "value" ──────────────────────────
        m = re.match(r'^(sets?r?)\s+(\S+)\s+"?(.*?)"?\s*$', line)
        if m:
            entries.append(CfgEntry(i, m.group(1), m.group(2), m.group(3), comment, raw_line))
            continue

        # ── Tokenise the rest of the line ────────────────────────────
        # Split on whitespace, respecting quoted strings
        tokens = re.findall(r'"[^"]*"|\S+', line)
        if not tokens:
            continue

        directive = tokens[0]
        rest_tokens = tokens[1:]
        # Strip surrounding quotes from each token
        rest_tokens = [t.strip('"') for t in rest_tokens]
        rest_joined = " ".join(rest_tokens)

        if directive in _SINGLE_ARG or len(rest_tokens) >= 2 and directive not in _KEY_VALUE:
            # Single-arg style: key="" value=everything-after-directive
            entries.append(CfgEntry(i, directive, "", rest_joined, comment, raw_line))
        elif len(rest_tokens) == 1:
            # Could be  sv_maxclients 64  or  ensure my_resource
            entries.append(CfgEntry(i, directive, "", rest_tokens[0], comment, raw_line))
        elif len(rest_tokens) == 0:
            entries.append(CfgEntry(i, directive, "", "", comment, raw_line))
        else:
            # Fallback key-value
            entries.append(CfgEntry(i, directive, rest_tokens[0],
                                    " ".join(rest_tokens[1:]), comment, raw_line))

    return entries


def write_cfg(path: str, entries: list[CfgEntry]) -> None:
    """
    Rewrite the entire .cfg from the current entries list.
    New rows (line_no == 0) are appended.
    Deleted rows (absent from entries) are simply not written.
    """
    lines = []
    for e in entries:
        if e.directive in _KEY_VALUE:
            # set/setr/sets key "value"
            line = f'{e.directive} {e.key} "{e.value}"'
        elif e.key:
            # key-value without set keyword
            line = f'{e.directive} {e.key} "{e.value}"' if " " in e.value else f'{e.directive} {e.key} {e.value}'
        else:
            # single-arg or bare directive
            needs_quotes = " " in e.value
            if needs_quotes:
                line = f'{e.directive} "{e.value}"'
            else:
                line = f'{e.directive} {e.value}' if e.value else e.directive
        if e.comment:
            line += f"  # {e.comment}"
        lines.append(line)

    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
