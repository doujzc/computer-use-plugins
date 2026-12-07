import signal
import subprocess
import sys
import unittest

from editor_install_link import stop_editor


@unittest.skipUnless(sys.platform == "darwin", "macOS editor process group")
class EditorShutdown(unittest.TestCase):
    def test_editor_that_ignores_termination_is_reaped(self):
        command = """import signal
signal.signal(signal.SIGTERM, signal.SIG_IGN)
print("ready", flush=True)
signal.pause()
"""
        with subprocess.Popen(
            [sys.executable, "-c", command],
            start_new_session=True,
            stdout=subprocess.PIPE,
            text=True,
        ) as editor:
            try:
                self.assertEqual(editor.stdout.readline().strip(), "ready")
                stop_editor(editor)
                self.assertEqual(editor.poll(), -signal.SIGKILL)
            finally:
                if editor.poll() is None:
                    editor.kill()


if __name__ == "__main__":
    unittest.main()
