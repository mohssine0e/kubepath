"""Terminal key behavior for the command prompt."""

import os
import sys

import pexpect
import pytest


@pytest.mark.skipif(sys.platform == "win32", reason="pexpect requires a POSIX PTY")
@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        ("\x1b[A\x1b[DX\x1b[CY\r", "echo abXcY"),
        ("\x1b[A\x1b[A\r", "echo xyz"),
        ("\x1b[A\x1b[A\x1b[B\r", "echo abc"),
    ],
)
def test_preview_history_and_cursor_keys(keys, expected):
    code = (
        "from kubepath.cli import get_command_input; "
        "print('RESULT:' + repr(get_command_input(['echo abc', 'echo xyz'])))"
    )
    child = pexpect.spawn(
        sys.executable, ["-c", code], encoding="utf-8", timeout=10,
        env={**os.environ, "TERM": "xterm", "KUBEPATH_NO_UPDATE": "1"},
    )
    try:
        child.expect(r"\$")
        child.send(keys)
        child.expect("RESULT:'([^']*)'")
        assert child.match.group(1) == expected
        child.expect(pexpect.EOF)
    finally:
        child.close()
