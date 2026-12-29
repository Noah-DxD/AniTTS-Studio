"""Version selection and project pins shared by the GUI, setup and audio worker."""
import re
from pathlib import Path
from project import read, write

STUDIO = "0.3.0"
DEFAULTS = {"fish": "1.0.0", "irodori": "5.0.0"}
LANGUAGE = "ja-JP"


def number(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9]\d{0,6})(?:\.(?:0|[1-9]\d{0,6})){2}", value):
        raise ValueError("Invalid version number")
    return tuple(map(int, value.split(".")))


def pinned(cfg):
    name = cfg["engine"]
    version = cfg.get("engineVersion", DEFAULTS[name])
    number(version)
    return version


def version_dir(runtime, engine, version):
    if engine not in DEFAULTS:
        raise ValueError("Unknown speech engine")
    number(version)
    return runtime / "engines" / engine / version


def location(runtime, engine, version):
    path = version_dir(runtime, engine, version)
    if version == DEFAULTS[engine] and not path.exists() and (runtime / engine).is_dir():
        return runtime / engine
    return path


def installed(runtime, engine):
    paths = version_dir(runtime, engine, DEFAULTS[engine]).parent
    found = set()
    if (runtime / engine).is_dir():
        found.add(DEFAULTS[engine])
    for receipt in paths.glob("*/installed.json"):
        try:
            meta = read(receipt)
            number(meta["version"])
            if meta["engine"] == engine and meta["version"] == receipt.parent.name:
                found.add(meta["version"])
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return sorted(found, key=number, reverse=True)


def active(runtime, engine):
    available = installed(runtime, engine)
    selected = read(runtime / "active.json", {}).get(engine)
    return selected if selected in available else next(iter(available), None)


def select(runtime, engine, version):
    if version not in installed(runtime, engine):
        raise ValueError("Install this version before using it.")
    path = runtime / "active.json"
    write(path, {**read(path, {}), engine: version})


def using(history, engine, version):
    for project in history.glob("*/job.json"):
        cfg = read(project)
        if cfg["engine"] == engine and pinned(cfg) == version:
            yield project.parent


def remove(runtime, history, engine, version):
    import shutil
    path = version_dir(runtime, engine, version)
    if path.is_symlink() or path.resolve() != runtime.resolve() / "engines" / engine / version:
        raise ValueError("Unexpected installation path.")
    if not (path / "installed.json").is_file() or version not in installed(runtime, engine):
        raise ValueError("Only Studio-managed versions can be removed.")
    if any(using(history, engine, version)):
        raise ValueError("A saved project uses this version. Keep it installed to resume or retry.")
    if active(runtime, engine) == version:
        others = [v for v in installed(runtime, engine) if v != version]
        if others:
            raise ValueError("Select another installed version before removing this one.")
    shutil.rmtree(path)
    choices = read(runtime / "active.json", {})
    if choices.get(engine) == version:
        del choices[engine]
        write(runtime / "active.json", choices)


def compatible(pkg):
    return (pkg.get("api") == 1 and number(pkg["minStudio"]) <= number(STUDIO)
            and LANGUAGE in pkg["languages"] and pkg["engine"] in DEFAULTS)
