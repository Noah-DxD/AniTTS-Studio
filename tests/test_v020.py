from pathlib import Path
import tempfile
import unittest
import io
import json
import hashlib
from unittest.mock import patch
import zipfile

from downloads import Transfer, Paused, Network, catalog, validate
from instructions import JAPANESE as ja
from project import write, read
from versions import active, installed, pinned, select, remove, version_dir

ROOT=Path(__file__).resolve().parents[1]
BUNDLE=ROOT/"assets/engines-v3.json"


def digest(b):
    return hashlib.sha256(b).hexdigest()


class MockNet:
    def __init__(self,data,ignore_range=False):
        self.data = data
        self.offsets = []
        self.ignore_range=ignore_range

    def open(self,url,offset):
        self.offsets.append(offset)
        n=0 if self.ignore_range else offset
        r=io.BytesIO(self.data[n:])
        r.status = 206 if n else 200
        r.headers={"Content-Range":f"bytes {n}-{len(self.data)-1}/{len(self.data)}"}
        return r


class V2(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cache=self.root/"cache"
        self.runtime=self.root/"runtime"
        self.history=self.root/"projects"
        self.folder=self.root/"kit"
        self.folder.mkdir()

    def tx(self,net=None,paused=lambda:False):
        return Transfer(self.cache,lambda *a:None,paused,net)

    def test_exact_cues_and_distances(self):
        self.assertEqual(len(ja.items),4788)
        self.assertEqual(len(ja.categories["Common directions"]),192)
        left=set(ja.filter("Left turns",200,"",[]))
        self.assertIn("およそ 200 メートル先、、左方向です",left)
        self.assertNotIn("およそ 200 メートル先、、右方向です",left)
        self.assertIn("そのまま1.5キロ進みます",ja.filter("All instructions",1500,"",[]))
        self.assertTrue(list(ja.filter("Roundabouts",None,"出口",[])))
        self.assertEqual(ja.distances["そのまま 800 m 進みます"],800)
        self.assertEqual(list(ja.filter("Selected",None,"",["unknown","右方向です"])),["unknown","右方向です"])

    def test_template_and_unknown(self):
        text = self.root/"list.txt"
        text.write_text(ja.template()+"右方向です\n\n200  m wrong\n",encoding="utf-8-sig")
        items,unknown = ja.import_list(text)
        self.assertEqual(items[:12],ja.items[:12])
        self.assertEqual(unknown,["200  m wrong"])

    def test_resume_and_verified_cache(self):
        content=b"x"*(2**20+20)
        meta=dict(size=len(content),sha256=digest(content),path="file",url="test")
        net=MockNet(content)
        tx=self.tx(net)
        tx.paused=lambda: bool(net.offsets)
        with self.assertRaises(Paused):
            tx.fetch(meta)
        tx.paused=lambda:False
        self.assertEqual(tx.fetch(meta).read_bytes(),content)
        tx.fetch(meta)
        self.assertEqual(net.offsets,[0,2**20])

    def test_server_ignores_range(self):
        content=b"good"
        meta=dict(size=len(content),sha256=digest(content),path="file",url="test")
        net=MockNet(content,True)
        tx=self.tx(net)
        (self.cache/(meta["sha256"]+".part")).write_bytes(b"xx")
        self.assertEqual(tx.fetch(meta).read_bytes(),content)

    def test_wrong_hash_never_installed(self):
        net=MockNet(b"evil")
        spec=dict(size=4,sha256=digest(b"good"),path="file",url="test")
        with self.assertRaisesRegex(ValueError,"Integrity"):
            self.tx(net).fetch(spec)
        self.assertFalse((self.cache/spec["sha256"]).exists())

    def fish(self,v):
        entry=validate(read(BUNDLE))["fish","1.0.0"]
        entry["version"]=v
        path=self.folder/"Fish.zip"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("runtime/fish/dac_decoder.onnx",b"1234")
        entry["offline"]=dict(name=path.name,unpacked=4,size=path.stat().st_size,sha256=digest(path.read_bytes()))
        return entry

    def test_pin_upgrade_rollback_and_remove(self):
        job=self.history/"test"
        job.mkdir(parents=True)
        write(job/"job.json",dict(engine="fish"))
        self.assertEqual(pinned(read(job/"job.json")),"1.0.0")
        for version in ("1.0.0","1.1.0"):
            self.tx().install(self.fish(version),self.runtime,self.folder)
        self.assertEqual(active(self.runtime,"fish"),"1.1.0")
        self.assertEqual(installed(self.runtime,"fish"),["1.1.0","1.0.0"])
        with self.assertRaisesRegex(ValueError,"saved project"):
            remove(self.runtime,self.history,"fish","1.0.0")
        select(self.runtime,"fish","1.0.0")
        remove(self.runtime,self.history,"fish","1.1.0")
        self.assertEqual(active(self.runtime,"fish"),"1.0.0")

    def test_failed_upgrade_leaves_original(self):
        self.tx().install(self.fish("1.0.0"),self.runtime,self.folder)
        wrong=self.fish("1.2.0")
        wrong["offline"]["sha256"]="0"*64
        with self.assertRaises(ValueError):
            self.tx().install(wrong,self.runtime,self.folder)
        self.assertEqual(active(self.runtime,"fish"),"1.0.0")
        self.assertFalse(version_dir(self.runtime,"fish","1.2.0").exists())

    def test_reject_unsafe_paths(self):
        target=self.root/"target"
        target.mkdir()
        archive=self.root/"bad.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("runtime/fish/../escaped",b"a")
        with self.assertRaises(ValueError):
            self.tx().unpack(archive,target,"runtime/fish/",1)
        self.assertFalse((self.root/"escaped").exists())
        with self.assertRaises(ValueError):
            version_dir(self.runtime,"fish","../1.0.0")
        bad=read(BUNDLE)
        bad["packages"][1]["files"][0]["path"]="../escape"
        with self.assertRaises(ValueError):
            validate(bad)

    def test_catalog_update_is_additive(self):
        saved=self.root/"catalog.json"
        later=read(BUNDLE)["packages"][1]
        later["version"]="1.2.3"
        doc=dict(schema=1,packages=[later])
        with patch.object(Network,"metadata",return_value=doc):
            net=Network()
            self.assertEqual(len(net.refresh(BUNDLE,saved)),3)
            later["label"]="changed"
            with self.assertRaises(ValueError):
                net.refresh(BUNDLE,saved)
            self.assertEqual(len(catalog(BUNDLE,saved)),3)
