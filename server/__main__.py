"""Command-line entry point for the karaoke backend."""

import argparse
import os

from .app import DEFAULT_WEB_ROOT, create_server


def main() -> None:
    parser = argparse.ArgumentParser(description="More Than Karaoke HTTP backend")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8902")))
    parser.add_argument("--data-dir", default=os.environ.get("MTKA_DATA_DIR"))
    parser.add_argument("--web-root", default=os.environ.get("MTKA_WEB_ROOT", str(DEFAULT_WEB_ROOT)))
    args = parser.parse_args()
    server = create_server(args.host, args.port, args.data_dir, args.web_root)
    print(f"More Than Karaoke listening on http://{args.host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
