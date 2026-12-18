import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.orb import MagicArrowOrb


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Magic Arrow")
    app.setOrganizationName("Magic Arrow")
    app.setQuitOnLastWindowClosed(True)

    orb = MagicArrowOrb(ROOT / "assets" / "magic-arrow-cursor.svg")
    orb.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
