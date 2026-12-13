"""Run the prebuilt local Relevra V2 app."""

import argparse
from pathlib import Path

import uvicorn

from model_v2 import verify_model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8504)
    args = parser.parse_args()
    verify_model()
    if not (Path(__file__).resolve().parent / "dist" / "index.html").is_file():
        raise SystemExit("Missing dist/index.html. Extract the complete app ZIP.")
    uvicorn.run("api:get_app", factory=True, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
