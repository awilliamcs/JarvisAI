"""
stdin_text.py - reads the standard input as UTF-8 text, whatever the console encoding is.

Claude Code sends the hook payloads (and git sends the commit message to check_commit.py) as UTF-8 bytes. On Windows,
Python decodes a piped stdin with the locale encoding (cp1252), so "negócio" arrived as "negÃ³cio": a command rewritten
by the RTK hook came back corrupted, and the texts of the questions and prompts recorded by the statistics hook too.
Reading the bytes and decoding them as UTF-8 avoids that; bytes that are not UTF-8 fall back to the locale encoding.

Standard library only.
"""

import locale
import sys


def read_stdin():
    """The whole standard input as text (UTF-8, BOM removed; fallback: the locale encoding)."""
    stream = sys.stdin
    buf = getattr(stream, "buffer", None)
    if buf is None:  # replaced by a text stream (tests) - it is already text
        return stream.read()
    data = buf.read()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode(locale.getpreferredencoding(False) or "latin-1", errors="replace")
