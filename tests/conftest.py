from __future__ import annotations

import pytest

import juguete
from biblioteca_skill import config


@pytest.fixture
def biblioteca_juguete(tmp_path) -> config.Config:
    """Biblioteca creada desde cero con `iniciar` y poblada con documentos sintéticos."""
    raiz = tmp_path / "bib"
    raiz.mkdir()
    config.iniciar(raiz)
    cfg = config.cargar(raiz / "biblioteca.toml")
    juguete.poblar(cfg.originales)
    return cfg
