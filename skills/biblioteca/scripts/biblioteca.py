"""Entrada de la skill `biblioteca`. Uso: python -I biblioteca.py <subcomando> [opciones] (ver --help)."""

import sys
from pathlib import Path

# Con `python -I` la carpeta del script no está en sys.path: se agrega para importar el paquete interno.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from biblioteca_skill.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
