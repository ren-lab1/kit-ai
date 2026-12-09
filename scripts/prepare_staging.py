"""Copy only explicitly approved public staging settings, locally on Windows."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client"))
from activation_config import open_config

FIELDS = (
    "mode", "host", "ssh_host_public_key", "documents_sha256", "terms_version",
    "local_port", "ssh_port", "core_port", "https_tunnel_port",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Existing isolated Kit_activation_test directory")
    args = parser.parse_args()
    settings, docs = open_config(args.source.resolve() / "kit_activation_config.json")
    if settings["mode"] != "staging":
        raise SystemExit("Refusing non-staging settings.")
    target = ROOT / "client" / "kit_activation_config.json"
    if target.exists():
        raise SystemExit("Local settings already exist; not overwriting.")
    if docs.read_bytes() != target.with_name("kit_activation_documents.md").read_bytes():
        raise SystemExit("Terms differ from this snapshot; not copying configuration.")
    clean = {key: settings[key] for key in FIELDS}
    # Never copy unknown config fields, keys, receipts, databases or logs.
    with target.open("x", encoding="utf-8") as file:
        json.dump(clean, file, ensure_ascii=False, indent=2)
        file.write("\n")
    open_config(target)
    print("STAGING CONFIG OK (local file; do not share)")


if __name__ == "__main__":
    main()
