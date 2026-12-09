"""GUI entry point for a shortcut targeting the isolated Pythonw interpreter."""
from pathlib import Path
import sys
import os
import logging
from logging.handlers import RotatingFileHandler

CLIENT = Path(__file__).resolve().parent / 'client'
sys.path.insert(0, str(CLIENT))


def configure_logging(mode):
    folder = Path(os.environ['LOCALAPPDATA']) / 'Kit AI' / mode / 'logs'
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / 'diagnostics.log', maxBytes=256 * 1024, backupCount=2, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    # Only the modules with deliberately redacted messages are connected.
    for name in ('ssh_tunnel', 'brain'):
        logger = logging.getLogger(name)
        logger.addHandler(handler)
        logger.setLevel(logging.WARNING)
        logger.propagate = False


def main():
    import kit
    if sys.argv[1:] == ['--demo']:
        configure_logging('demo')
        from demo_mode import launch
    elif not sys.argv[1:]:
        from activation_config import open_config
        from PySide6.QtWidgets import QApplication, QMessageBox
        try:
            config, _ = open_config(CLIENT / 'kit_activation_config.json')
            if config['mode'] != 'release':
                raise ValueError('Для запуска рабочего режима нужна утверждённая конфигурация выпуска.')
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            app = QApplication(sys.argv)
            QMessageBox.warning(None, 'Kit’ AI', str(exc) if isinstance(exc, ValueError) else 'Конфигурация выпуска отсутствует или недействительна.')
            return 1
        configure_logging('release')
        from kit_participant_first_run import launch
    else:
        return 2
    return launch(kit)


if __name__ == '__main__':
    sys.exit(main())
