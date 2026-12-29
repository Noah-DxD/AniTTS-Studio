"""Resumable content-addressed downloads. GitHub credentials stay on the API host."""
import hashlib
import http.client
import json
import subprocess
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import build_opener, HTTPRedirectHandler, Request
import zipfile

from project import read, write, sha
from versions import compatible, number, DEFAULTS, version_dir, select

API = "https://api.github.com/repos/Noah-DxD/AniTTS-Studio"
BLOCK = 1 << 20


class Paused(Exception):
    pass


def safe_name(name):
    if (not name or "\\" in name or any(not re.fullmatch(r"[a-zA-Z0-9._+-]+", bit)
            or bit in (".", "..") or bit.endswith(".") for bit in name.split("/"))):
        raise ValueError("Invalid catalog file path")
    return name


def validate(doc):
    if doc["schema"] != 1 or not doc["packages"]:
        raise ValueError("Unsupported catalog")
    out = {}
    for pkg in doc["packages"]:
        engine = pkg["engine"]
        number(pkg["version"])
        number(pkg["minStudio"])
        key = engine, pkg["version"]
        if engine not in DEFAULTS or key in out or not pkg["files"] or "cpu" not in pkg["devices"]:
            raise ValueError("Invalid engine package")
        if not set(pkg["devices"]) <= {"cpu","cuda"} or type(pkg.get("vramMiB",0))!=int:
            raise ValueError("Invalid hardware requirements")
        if not re.fullmatch("[0-9a-f]{40}", pkg["revision"]) or not pkg["config"]:
            raise ValueError("Missing model information")
        if engine == "irodori":
            for field in ("code", "codec"):
                if not re.fullmatch("[0-9a-f]{40}", pkg[field]):
                    raise ValueError("Missing Irodori metadata")
            if not pkg["archive"]["parts"]:
                raise ValueError("No engine runtime")
        for entry in [*pkg["files"], *pkg.get("archive",{}).get("parts",[])]:
            if not 0 < entry["size"] < 32 << 30 or not re.fullmatch("[0-9a-f]{64}",entry["sha256"]):
                raise ValueError("Missing size or digest")
            if "path" in entry:
                safe_name(entry["path"])
                if not re.fullmatch(r"https://huggingface\.co/[\w.-]+/[\w.-]+/resolve/[a-f0-9]{40}/[\w./+-]+",entry["url"]):
                    raise ValueError("Expected a pinned model download")
            else:
                safe_name(entry["asset"])
        if "/" in safe_name(pkg["offline"]["name"]):
            raise ValueError("Invalid archive name")
        out[key] = pkg
    return out


def catalog(bundled, saved):
    all_versions = validate(read(bundled))
    if saved.is_file():
        for key, entry in validate(read(saved)).items():
            all_versions.setdefault(key, entry)
    return all_versions


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlparse(newurl).scheme != "https":
            raise ValueError("An insecure redirect was refused.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GitHubResponse:
    """Use an existing gh login for this repository without reading the user's token."""
    def __init__(self,url,accept,offset):
        args = ["gh","api","--hostname","github.com","--include",url.removeprefix("https://api.github.com/"),
                "-H","Accept: "+accept]
        if offset:
            args.extend(["-H",f"Range: bytes={offset}-"])
        self.proc = subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.read = self.proc.stdout.read
        line = self.proc.stdout.readline(1024)
        if not re.match(rb"HTTP/\S+ 20[06]\b", line):
            self.close()
            raise ValueError("Check your GitHub CLI login and repository access, enter a read-only token, or use the offline kit.")
        self.status = int(line.split()[1])
        self.headers = http.client.parse_headers(self.proc.stdout)

    def close(self):
        self.proc.stdout.close()
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait()

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()


class Network:
    def __init__(self, token=""):
        self.token = token.strip()
        self.releases = {}
        self.opener = build_opener(SecureRedirect())

    def open(self, url, offset=0, accept="application/octet-stream"):
        if url.startswith(API+"/") and not self.token and shutil.which("gh"):
            return GitHubResponse(url,accept,offset)
        req = Request(url, headers={"Accept":accept,"User-Agent":"AniTTS-Studio","Accept-Encoding":"identity"})
        if offset:
            req.add_header("Range", f"bytes={offset}-")
        if self.token and url.startswith(API+"/"):
            req.add_unredirected_header("Authorization", "Bearer "+self.token)
        try:
            return self.opener.open(req,timeout=40)
        except HTTPError as exc:
            if exc.code in (401,403,404) and url.startswith(API+"/"):
                raise ValueError("GitHub could not access this private release. Enter a token with read-only Contents access to AniTTS-Studio or use the offline kit.") from None
            raise

    def metadata(self, suffix):
        with self.open(API+suffix, accept="application/vnd.github.raw+json" if "/contents/" in suffix
                       else "application/vnd.github+json") as stream:
            return json.loads(stream.read(4 << 20))

    def refresh(self, bundled, saved):
        data = self.metadata("/contents/assets/engines.json?ref=main")
        old = catalog(bundled, saved)
        for key, pkg in validate(data).items():
            if key in old and old[key] != pkg:
                raise ValueError("The catalog changed an existing engine version. Kept the previous catalog.")
            old[key] = pkg
        write(saved, dict(schema=1, packages=list(old.values())))
        return old

    def asset(self, tag, name):
        if not re.fullmatch(r"[\w.-]+", tag):
            raise ValueError("Invalid release tag")
        if tag not in self.releases:
            release = self.metadata("/releases/tags/"+tag)
            self.releases[tag] = {a["name"]: int(a["id"]) for a in release["assets"]}
        if name not in self.releases[tag]:
            raise ValueError("GitHub release is missing "+name)
        return API+"/releases/assets/"+str(self.releases[tag][name])


class Transfer:
    def __init__(self, cache, report, paused=lambda: False, network=None):
        self.cache = cache
        self.cache.mkdir(parents=True,exist_ok=True)
        self.network = network or Network()
        self.report = report
        self.paused = paused
        self.previous = 0

    def check(self):
        if self.paused():
            raise Paused()

    def update(self, message, value, force=False):
        self.check()
        if force or time.monotonic() - self.previous > .12:
            self.report(message, int(value))
            self.previous = time.monotonic()

    def fetch(self, spec, tag=None, start=0, span=100):
        total, expected = spec["size"], spec["sha256"]
        path = self.cache / expected
        partial = self.cache / (expected+".part")
        title = spec.get("asset") or spec["path"].split("/")[-1]
        self.update("Checking "+title,start,True)
        if path.exists() and path.stat().st_size==total and sha(path)==expected:
            return path
        for attempt in range(3):
            self.check()
            offset = partial.stat().st_size if partial.exists() else 0
            if offset > total:
                offset = 0
            try:
                if offset < total:
                    url = self.network.asset(tag,title) if tag else spec["url"]
                    with self.network.open(url,offset) as response:
                        if response.status == 200:
                            offset = 0
                        elif response.status == 206:
                            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",response.headers.get("Content-Range",""))
                            if not match or int(match[1])!=offset or int(match[3])!=total:
                                raise ValueError("Server returned the wrong range for "+title)
                        else:
                            raise ValueError("Unexpected response for "+title)
                        with partial.open("ab" if offset else "wb") as stream:
                            while block := response.read(BLOCK):
                                offset += len(block)
                                if offset > total:
                                    raise ValueError("Download exceeded the expected size for "+title)
                                stream.write(block)
                                self.update(f"{title}   ·   {offset/1e6:.1f} / {total/1e6:.1f} MB",start+span*offset/total)
                if offset != total:
                    raise ConnectionError("Transfer interrupted")
                self.update("Verifying "+title,start+span,True)
                if sha(partial) != expected:
                    partial.unlink(missing_ok=True)
                    if attempt==2:
                        raise ValueError("Integrity check failed for "+title)
                    continue
                partial.replace(path)
                return path
            except (OSError,URLError,http.client.HTTPException) as exc:
                if attempt==2:
                    raise ValueError(f"Download interrupted for {title}. Retry to resume. {type(exc).__name__}") from None
                self.update("Reconnecting to resume "+title,start+span*offset/total,True)
                time.sleep(1+attempt)

    def unpack(self, archive, target, prefix, expected):
        self.update("Installing verified files",76,True)
        done = 0
        with zipfile.ZipFile(archive) as z:
            if sum(e.file_size for e in z.infolist()) != expected:
                raise ValueError("Unexpected unpacked size")
            for entry in z.infolist():
                self.check()
                if not entry.filename.startswith(prefix) or "\\" in entry.filename or ":" in entry.filename:
                    raise ValueError("Unexpected archive path")
                name = entry.filename[len(prefix):]
                if not name or Path(name).anchor or ".." in name.split("/") or entry.is_dir():
                    raise ValueError("Invalid archive entry")
                out = target / name
                out.parent.mkdir(parents=True,exist_ok=True)
                with z.open(entry) as src, out.open("xb") as dst:
                    while block := src.read(4 << 20):
                        dst.write(block)
                        done += len(block)
                        self.update("Installing verified files",76+22*done/expected)

    def materialize(self, pkg, target, kit=None):
        engine = pkg.get("engine")
        info = pkg["offline"]
        prefix = f"runtime/{engine}/" if engine else ""
        local = kit / info["name"] if kit else None
        target.mkdir(parents=True, exist_ok=True)
        if local and local.is_file():
            self.update("Verifying "+local.name,0,True)
            if sha(local) != info["sha256"]:
                raise ValueError("The offline archive does not match this release.")
            self.unpack(local,target,prefix,info["unpacked"])
        else:
            archive = pkg.get("archive",{})
            parts = archive.get("parts",[])
            files = pkg.get("files",[])
            total = sum(v["size"] for v in parts+files)
            count = 0
            paths = []
            for part in parts + files:
                paths.append(self.fetch(part,archive.get("tag") if "asset" in part else None,
                                        74*count/total,74*part["size"]/total))
                count += part["size"]
            if parts:
                with tempfile.TemporaryFile(dir=self.cache) as combined:
                    for part in paths[:len(parts)]:
                        self.check()
                        with part.open("rb") as stream:
                            shutil.copyfileobj(stream, combined, BLOCK)
                    combined.seek(0)
                    self.unpack(combined,target,"",info["unpacked"]-sum(f["size"] for f in files))
            for meta, path in zip(files,paths[len(parts):],strict=True):
                out = target / safe_name(meta["path"])
                out.parent.mkdir(parents=True,exist_ok=True)
                with out.open("xb") as dst, path.open("rb") as src:
                    while block := src.read(4 << 20):
                        self.check()
                        dst.write(block)
        self.update("Checking installation",99,True)
        if engine:
            if engine=="irodori":
                if (target/"revision").read_text().strip()!=pkg["code"] or not (target/"python/python.exe").is_file():
                    raise ValueError("Irodori runtime mismatch")
            else:
                write(target/"model-int8.json", dict(repo="crobs808/voicex-s1mini-onnx",revision=pkg["revision"],path="int8",
                      files=[dict(name=f["path"],bytes=f["size"],sha256=f["sha256"]) for f in pkg["files"]]))
            write(target/"installed.json",pkg)
        elif not (target / "AniTTS Studio.exe").is_file():
            raise ValueError("Incomplete Studio package")

    def install(self, pkg, runtime, kit=None):
        if not compatible(pkg):
            raise ValueError("This engine requires a compatible Studio update.")
        kind, version = pkg["engine"],pkg["version"]
        dest = version_dir(runtime,kind,version)
        if dest.exists():
            raise ValueError("This version is already present.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        needed = pkg["offline"]["unpacked"]
        if shutil.disk_usage(runtime).free < needed + (256 << 20):
            raise ValueError("Insufficient installation space")
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp)/"stage"
            self.materialize(pkg,stage,kit)
            self.check()
            stage.rename(dest)
        select(runtime,kind,version)
        self.report("Installed "+pkg["label"],100)
