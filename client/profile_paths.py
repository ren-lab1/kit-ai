"""Separate mutable RC3 user data from legacy client data, without cloning credentials."""
from pathlib import Path


def profile_paths(local_app_data, mode):
    if mode not in {'staging', 'release', 'demo'}:
        raise ValueError('Unknown profile mode')
    identity = Path(local_app_data) / 'Kit AI' / mode
    return identity, identity / 'rc3'
