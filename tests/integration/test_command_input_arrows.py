"""Terminal key behavior for the command prompt."""

import os
import pty
import select
import subprocess
import sys
import time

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


@pytest.mark.skipif(sys.platform == "win32", reason="pexpect requires a POSIX PTY")
def test_arrow_editing_when_stdout_is_redirected(tmp_path):
    result_file = tmp_path / "result.txt"
    code = (
        "import sys; sys.stdout = open(sys.argv[1], 'w'); "
        "from kubepath.cli import get_command_input; "
        "print('RESULT:' + repr(get_command_input(['echo abc'])))"
    )
    child = pexpect.spawn(
        sys.executable, ["-c", code, str(result_file)], encoding="utf-8", timeout=10,
        env={**os.environ, "TERM": "xterm", "KUBEPATH_NO_UPDATE": "1"},
    )
    try:
        child.expect(r"\$")
        child.send("\x1b[A\x1b[DX\r")
        child.expect(pexpect.EOF)
        assert result_file.read_text().strip() == "RESULT:'echo abXc'"
    finally:
        child.close()


@pytest.mark.skipif(sys.platform == "win32", reason="requires a POSIX PTY")
def test_arrow_editing_when_stdin_is_redirected():
    master, slave = pty.openpty()
    code = (
        "from kubepath.cli import get_command_input; "
        "print('RESULT:' + repr(get_command_input(['echo abc'])), flush=True)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code], stdin=subprocess.PIPE,
        stdout=slave, stderr=slave,
        env={**os.environ, "TERM": "dumb", "KUBEPATH_NO_UPDATE": "1"},
    )
    os.close(slave)
    output = bytearray()
    try:
        deadline = time.monotonic() + 10
        while b"$" not in output and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                output.extend(os.read(master, 4096))
        assert b"$" in output
        os.write(master, b"\x1b[A\x1b[DX\r")
        while b"RESULT:" not in output and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                output.extend(os.read(master, 4096))
        assert b"RESULT:'echo abXc'" in output
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=5)
        os.close(master)
        process.stdin.close()


@pytest.mark.skipif(sys.platform == "win32", reason="pexpect requires a POSIX PTY")
def test_navigation_prompt_consumes_arrow_keys():
    code = (
        "from kubepath.cli import get_user_input; "
        "print('RESULT:' + repr(get_user_input()))"
    )
    child = pexpect.spawn(
        sys.executable, ["-c", code], encoding="utf-8", timeout=10,
        env={**os.environ, "TERM": "xterm", "KUBEPATH_NO_UPDATE": "1"},
    )
    try:
        child.expect(">")
        child.send("\x1b[A\x1b[Bn\r")
        child.expect("RESULT:'n'")
        assert "^[[A" not in child.before
        assert "^[[B" not in child.before
        child.expect(pexpect.EOF)
    finally:
        child.close()
