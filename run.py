# -*- coding: utf-8 -*-
"""نقطة الدخول (هذا الملف اللي يبني منه PyInstaller)."""
import sys

from app.main import main

if __name__ == "__main__":
    sys.exit(main())
