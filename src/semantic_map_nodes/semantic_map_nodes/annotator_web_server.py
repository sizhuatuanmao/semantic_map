from __future__ import annotations

import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ament_index_python.packages import get_package_share_directory


def main(args: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Serve the V0 semantic map annotator web UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind.")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port to bind.")
    parsed = parser.parse_args(args)

    web_dir = Path(get_package_share_directory("semantic_map_nodes")) / "web"
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(web_dir))
    server = ThreadingHTTPServer((parsed.host, parsed.port), handler)
    url = f"http://{parsed.host}:{parsed.port}/annotator.html"
    print(f"Serving semantic map annotator at {url}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
