"""Launch a Windows console client on a real ConPTY during headless acceptance."""

import sys

from winpty import PtyProcess


def main():
    child = PtyProcess.spawn(sys.argv[1:], dimensions=(40, 140))
    try:
        while True:
            try:
                chunk = child.read(4096)
            except EOFError:
                break
            if chunk:
                sys.stdout.buffer.write(chunk.encode("utf-8", errors="replace"))
                sys.stdout.buffer.flush()
        return child.wait()
    finally:
        child.close(force=True)


if __name__ == "__main__":
    raise SystemExit(main())
