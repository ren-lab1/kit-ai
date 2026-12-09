import json
from pathlib import Path
import sys
from install_backend import manifest_for

if __name__ == '__main__':
    Path(sys.argv[2]).write_text(json.dumps(manifest_for(Path(sys.argv[1])), indent=2), encoding='utf-8')
