"""Opt-in, read-only status check against the previously authorized direct staging API.

No enrollment, key generation, SSH launch, database writes or disclosure of tokens.
Use only on the already activated Windows staging profile, not on production.
"""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'client'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--direct-staging', action='store_true', required=True)
    parser.parse_args()
    if sys.platform != 'win32':
        print('WINDOWS STAGING PROFILE REQUIRED')
        return 2
    from activation_config import open_config
    from enrollment import verify_status
    from kit_activation_client import ActivationClient, ActivationError
    from kit_device_access import DeviceAccess
    from profile_paths import profile_paths
    try:
        config, _ = open_config(ROOT / 'client' / 'kit_activation_config.json')
        if config['mode'] != 'staging':
            print('REFUSING NON-STAGING CONFIGURATION')
            return 2
        identity, _ = profile_paths(os.environ['LOCALAPPDATA'], 'staging')
        if not (identity / 'access.bin').is_file() or not (identity / 'device_key').is_file():
            print('EXISTING STAGING ACTIVATION REQUIRED; NOTHING CREATED')
            return 2
        receipt = DeviceAccess(identity).receipt()
        if receipt is None or receipt['terms'] != config['terms_version']:
            print('LOCAL CONSENT VERSION MISMATCH; NO NETWORK REQUEST SENT')
            return 2
        class RehearsalClient(ActivationClient):
            def request(self, path, payload, expected, *, token=None):
                return super().request('/rehearsal' + path, payload, expected, token=token)
        status = RehearsalClient(config['host']).status(receipt['token'])
        if 'terms_version' not in status:
            print('STAGING CONTRACT FAIL: SERVER STATUS HAS NO TERMS_VERSION')
            return 3
        verify_status(status, receipt, config['terms_version'])
        print('STAGING CONTRACT OK: ACCOUNT AND TERMS MATCH; NO ENROLLMENT PERFORMED')
        return 0
    except ActivationError as error:
        known = {'terms_changed', 'terms_config_mismatch', 'access_revoked', 'unauthorized'}
        print('STAGING CONTRACT FAIL: ' + (error.code if error.code in known else 'activation request rejected'))
        return 3
    except Exception as error:
        # Do not log paths, configuration, tokens, response bodies, or exception text.
        print('STAGING CONTRACT NOT VERIFIED: ' + type(error).__name__)
        return 2


if __name__ == '__main__':
    sys.exit(main())
