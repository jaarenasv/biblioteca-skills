from __future__ import annotations

import hashlib

import pytest

from biblioteca_skill import cli, config
from biblioteca_skill.config import ConfigError


def _toml(tmp_path, reemplazos: dict[str, str]):
    config.iniciar(tmp_path)
    ruta = tmp_path / "biblioteca.toml"
    texto = ruta.read_text(encoding="utf-8")
    for viejo, nuevo in reemplazos.items():
        assert viejo in texto, viejo
        texto = texto.replace(viejo, nuevo, 1)
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def test_iniciar_crea_estructura(tmp_path):
    config.iniciar(tmp_path)
    assert (tmp_path / "biblioteca.toml").is_file()
    assert (tmp_path / "originales" / "99_REVISAR").is_dir()
    assert (tmp_path / "texto").is_dir()
    assert (tmp_path / "registros").is_dir()
    cfg = config.cargar(desde=tmp_path / "originales")
    assert cfg.raiz == tmp_path.resolve()


def test_iniciar_no_sobrescribe(tmp_path):
    config.iniciar(tmp_path)
    toml = tmp_path / "biblioteca.toml"
    antes = hashlib.sha256(toml.read_bytes()).hexdigest()
    with pytest.raises(ConfigError):
        config.iniciar(tmp_path)
    assert hashlib.sha256(toml.read_bytes()).hexdigest() == antes


def test_config_ausente(tmp_path, monkeypatch):
    with pytest.raises(ConfigError) as e:
        config.cargar(desde=tmp_path)
    assert "biblioteca.toml" in str(e.value)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["indice"]) == 2
    assert cli.main(["doctor"]) == 2
    assert list(tmp_path.iterdir()) == []


def test_config_toml_invalido(tmp_path):
    (tmp_path / "biblioteca.toml").write_text('version = 1\nnombre = "x"\n[rutas\n', encoding="utf-8")
    with pytest.raises(ConfigError) as e:
        config.cargar(tmp_path / "biblioteca.toml")
    assert "línea 3" in str(e.value)


def test_config_solapada(tmp_path):
    ruta = _toml(tmp_path, {'texto = "texto"': 'texto = "originales/texto"'})
    with pytest.raises(ConfigError) as e:
        config.cargar(ruta)
    assert "no puede estar dentro de" in str(e.value)


@pytest.mark.parametrize(
    "viejo,nuevo", [("pdf_paginas = 500", "pdf_paginas = 600"), ("archivo_mb = 50", "archivo_mb = 60")]
)
def test_topes_docintake(tmp_path, viejo, nuevo):
    ruta = _toml(tmp_path, {viejo: nuevo})
    with pytest.raises(ConfigError):
        config.cargar(ruta)


def test_revisar_en_taxonomia(tmp_path):
    ruta = _toml(tmp_path, {'revisar = "99_REVISAR"': 'revisar = "00_OTRA"'})
    with pytest.raises(ConfigError):
        config.cargar(ruta)


def test_clave_no_en_archivo(tmp_path):
    ruta = _toml(tmp_path, {'clave_env = ""': 'clave_env = ""\nclave = "sk-prueba"'})
    with pytest.raises(ConfigError) as e:
        config.cargar(ruta)
    assert "usa clave_env" in str(e.value)


def test_rutas_relativas_al_toml(tmp_path):
    config.iniciar(tmp_path)
    cfg = config.cargar(tmp_path / "biblioteca.toml")
    assert cfg.originales == (tmp_path / "originales").resolve()
    assert cfg.indice == cfg.originales
    assert cfg.wiki is None
    assert cfg.clasificador is None
    assert cfg.vigencia is None
    assert cfg.revisar in cfg.carpetas
