from __future__ import annotations

import io
import zipfile

import pytest

from biblioteca_skill import comprimidos, comun


def _zip(ruta, miembros: dict[str, bytes]):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in miembros.items():
            z.writestr(zipfile.ZipInfo(nombre), datos)
    return ruta


def _todo(raiz):
    return sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*"))


def test_zip_slip(tmp_path):
    caja = tmp_path / "caja"
    z = _zip(caja / "X.zip", {"bien.txt": b"ok", "../evil.txt": b"mal", "/abs.txt": b"mal"})
    with pytest.raises(comprimidos.ZipInseguro) as e:
        comprimidos.extraer_zip_seguro(z, caja / "X (descomprimido)")
    assert e.value.motivo == "ruta insegura"
    assert _todo(tmp_path) == ["caja", "caja/X.zip"]


def test_zip_slip_en_descomprimir(biblioteca_juguete):
    cfg = biblioteca_juguete
    _zip(cfg.originales / "99_REVISAR" / "X.zip", {"../evil.txt": b"mal", "C:/abs.txt": b"mal"})
    filas = comprimidos.descomprimir(cfg, ejecutar=True)
    assert filas[0]["estado"] == "error: ruta insegura"
    assert not (cfg.originales / "evil.txt").exists()
    assert (cfg.originales / "99_REVISAR" / "X.zip").exists()


def test_zip_bomba(tmp_path):
    z = _zip(tmp_path / "B.zip", {"ceros.bin": b"\0" * 200_000})
    with pytest.raises(comprimidos.ZipInseguro) as e:
        comprimidos.extraer_zip_seguro(z, tmp_path / "B (descomprimido)", max_bytes=10_000)
    assert e.value.motivo == "tope"
    assert z.exists()
    salida = tmp_path / "B (descomprimido)"
    assert sum(p.stat().st_size for p in salida.rglob("*") if p.is_file()) <= 10_000


def test_zip_demasiados_archivos(tmp_path):
    z = _zip(tmp_path / "M.zip", {f"a{i}.txt": b"x" for i in range(5)})
    with pytest.raises(comprimidos.ZipInseguro) as e:
        comprimidos.extraer_zip_seguro(z, tmp_path / "M (descomprimido)", max_archivos=3)
    assert e.value.motivo == "tope"


def test_descomprimir_simulacion(biblioteca_juguete):
    cfg = biblioteca_juguete
    _zip(cfg.originales / "99_REVISAR" / "Paquete.zip", {"doc.txt": b"hola"})
    antes = _todo(cfg.originales)
    filas = comprimidos.descomprimir(cfg, ejecutar=False)
    assert [f["estado"] for f in filas] == ["simulado"]
    assert _todo(cfg.originales) == antes
    assert not (cfg.registros / "registro_descompresion.csv").exists()


def test_descomprimir_anidado(biblioteca_juguete):
    cfg = biblioteca_juguete
    interno = io.BytesIO()
    with zipfile.ZipFile(interno, "w") as z:
        z.writestr("dentro.txt", b"hola")
    _zip(cfg.originales / "99_REVISAR" / "Paquete.zip", {"sub/Interno.zip": interno.getvalue(), "a.txt": b"x"})
    filas = comprimidos.descomprimir(cfg, ejecutar=True)
    assert [f["estado"] for f in filas] == ["ok", "ok"]
    base = cfg.originales / "99_REVISAR" / "Paquete (descomprimido)"
    assert (base / "a.txt").is_file()
    assert (base / "sub" / "Interno (descomprimido)" / "dentro.txt").is_file()
    assert (cfg.originales / "99_REVISAR" / "Paquete.zip").exists()
    registro = comun.leer_csv(cfg, cfg.registros / "registro_descompresion.csv")
    assert len(registro) == 2
    # una segunda corrida no rehace nada
    assert comprimidos.descomprimir(cfg, ejecutar=True) == []


def test_7z_sin_binario(biblioteca_juguete, monkeypatch):
    cfg = biblioteca_juguete
    (cfg.originales / "99_REVISAR" / "R.7z").write_bytes(b"7z\xbc\xaf\x27\x1c")
    monkeypatch.setattr(comprimidos.shutil, "which", lambda _n: None)
    filas = comprimidos.descomprimir(cfg, ejecutar=True)
    assert filas[0]["estado"] == "omitido: falta 7z"
