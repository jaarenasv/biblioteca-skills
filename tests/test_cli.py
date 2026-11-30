from __future__ import annotations

from biblioteca_skill import cli, config

# Crece con cada subcomando implementado; al final del plan son los dieciséis.
SUBCOMANDOS = ["iniciar", "doctor", "convertir", "partes", "ocr", "ocr-reparar", "revisar", "ejecutar", "duplicados", "descomprimir", "fichas", "indice", "reclasificar", "indexar", "buscar", "vigencia"]


def test_ayuda_lista_subcomandos(capsys):
    try:
        cli.main(["--help"])
    except SystemExit:
        pass
    salida = capsys.readouterr().out
    for nombre in SUBCOMANDOS:
        assert nombre in salida, nombre


def test_doctor_sin_ocr_no_falla(tmp_path, monkeypatch, capsys):
    config.iniciar(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path / "vacio"))
    assert cli.main(["doctor"]) == 0
    assert "OCR: no disponible" in capsys.readouterr().out


def test_iniciar_por_cli(tmp_path, capsys):
    destino = tmp_path / "nueva"
    assert cli.main(["iniciar", str(destino)]) == 0
    assert (destino / "biblioteca.toml").is_file()
    assert cli.main(["iniciar", str(destino)]) == 2
