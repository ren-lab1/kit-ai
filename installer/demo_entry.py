"""Frozen demo entry point; no working Core configuration or enrollment."""
import sys
import kit
from demo_mode import launch

if __name__ == '__main__':
    sys.exit(launch(kit))
