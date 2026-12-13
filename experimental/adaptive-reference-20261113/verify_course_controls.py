"""Exercise actual app scripts with a temporary server and an in-memory document."""
import os
from pathlib import Path
import subprocess
import tempfile
import threading

from spatial_workbench import make_spatial_workbench


def main():
    with tempfile.TemporaryDirectory() as root:
        server = make_spatial_workbench(root, course_final=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_address[1]}"
            script = Path(__file__).with_name("test_course_controls.cjs")
            subprocess.run(["node", "--test", str(script)], check=True, timeout=420,
                           env=dict(os.environ, YINGSE_TEST_SERVER=origin))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(5)


if __name__ == "__main__":
    main()
