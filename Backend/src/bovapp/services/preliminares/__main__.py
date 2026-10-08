"""Permite `python -m bovapp.services.preliminares entrada.json -o salida.pdf`."""
import sys

from .cli import main

sys.exit(main())
