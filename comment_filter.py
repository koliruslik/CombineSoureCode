"""Remove C# and Python comments from exported text without changing sources."""

from __future__ import annotations

import io
import re
import tokenize


def strip_comments(content: str, extension: str) -> str:
    """Remove supported comments, preserving literals and token separation.

    Unsupported extensions are returned unchanged. Python docstrings are string
    literals and are retained. Invalid Python token streams fail before export.
    """
    if extension.casefold() not in {".cs", ".csx", ".py"}:
        return content

    masked = list(content)

    def erase(start: int, end: int) -> None:
        for position in range(start, end):
            if content[position] not in "\r\n":
                masked[position] = " "

    if extension.casefold() == ".py":
        offsets = [0]
        for line in content.splitlines(keepends=True):
            offsets.append(offsets[-1] + len(line))
        try:
            for token in tokenize.generate_tokens(io.StringIO(content).readline):
                if token.type == tokenize.COMMENT:
                    erase(offsets[token.start[0] - 1] + token.start[1],
                          offsets[token.end[0] - 1] + token.end[1])
        except (tokenize.TokenError, IndentationError) as error:
            raise ValueError(f"Cannot strip Python comments: {error}") from error
    else:
        length = len(content)
        string_start = re.compile(r'(\$+)?("{3,})|(?:\$@|@\$|\$|@)?"|\'')

        def scan_code(position: int, closing_braces: int = 0) -> int:
            depth = 0
            parentheses = 0
            while position < length:
                if closing_braces and depth == 0 and content.startswith("}" * closing_braces, position):
                    return position + closing_braces
                if closing_braces and depth == 0 and parentheses == 0 and content[position] == ":":
                    if content.startswith("::", position):
                        position += 2
                        continue
                    end = content.find("}" * closing_braces, position + 1)
                    return length if end < 0 else end + closing_braces
                elif content.startswith("//", position):
                    end = position + 2
                    while end < length and content[end] not in "\r\n":
                        end += 1
                    erase(position, end)
                    position = end
                elif content.startswith("/*", position):
                    end = content.find("*/", position + 2)
                    end = length if end < 0 else end + 2
                    erase(position, end)
                    position = end
                elif match := string_start.match(content, position):
                    position = scan_string(match)
                else:
                    if content[position] == "{":
                        depth += 1
                    elif content[position] == "}" and depth:
                        depth -= 1
                    elif content[position] == "(":
                        parentheses += 1
                    elif content[position] == ")" and parentheses:
                        parentheses -= 1
                    position += 1
            return position

        def scan_string(match: re.Match[str]) -> int:
            prefix = match.group()
            raw_quotes = match.group(2)
            delimiter = raw_quotes or prefix[-1]
            interpolation = len(match.group(1) or "") if raw_quotes else int("$" in prefix)
            verbatim = "@" in prefix
            position = match.end()
            while position < length:
                if content.startswith(delimiter, position):
                    if verbatim and content.startswith('""', position):
                        position += 2
                        continue
                    return position + len(delimiter)
                if not raw_quotes and not verbatim and content[position] == "\\":
                    position += 2
                elif interpolation and content[position] == "{":
                    end = position
                    while end < length and content[end] == "{":
                        end += 1
                    count = end - position
                    if raw_quotes:
                        position = scan_code(end, interpolation) if count >= interpolation else end
                    elif count % 2:
                        position = scan_code(end, 1)
                    else:
                        position = end
                else:
                    position += 1
            return position

        scan_code(0)

    original_lines = content.splitlines(keepends=True)
    filtered_lines = "".join(masked).splitlines(keepends=True)
    return "".join(
        filtered.rstrip(" \t\r\n") + filtered[len(filtered.rstrip("\r\n")) :]
        if original.rstrip() and original.rstrip()[-1] != filtered.rstrip()[-1:]
        else filtered
        for original, filtered in zip(original_lines, filtered_lines)
        if not (original.strip() and not filtered.strip() and original != filtered)
    )
