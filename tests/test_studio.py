import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import sys

import project as p
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import job


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "sample.wav"
        self.src.write_bytes(b"test")
        self.voice = self.root / "voice.zip"
        p.from_sample(self.voice, "Test", "sample transcript",self.src)

    def test_create_project_and_pin_profile(self):
        folder = p.create(self.root,self.voice,"irodori","cpu",["右方向です"],"Custom","Simple")
        cfg = p.read(folder/"job.json")
        self.assertEqual(p.profile(folder/"voice.zip"),"Test")
        self.assertEqual(job.prepare(folder,None,cfg),[])
        with self.assertRaises(job.audio.Stop):
            (folder/"voice.zip").write_bytes(b"different")
            job.prepare(folder,None,cfg)

    def test_damaged_and_unexpected_archive_entries(self):
        for name in ("../escape","profile.json.bak"):
            invalid = self.root / "other.zip"
            with zipfile.ZipFile(invalid,"w") as z:
                z.writestr("profile.json","{}")
                z.writestr("reference.audio",b"data")
                z.writestr(name,b"extra")
            with self.assertRaises(ValueError):
                p.profile(invalid)
        with zipfile.ZipFile(invalid,"w") as z:
            z.writestr("profile.json",json.dumps(dict(name="Test",format=1,transcript="a",audioHash="bad")))
            z.writestr("reference.audio",b"abc")
        with self.assertRaisesRegex(ValueError,"match"):
            p.profile(invalid)

    def test_fish_only_cpu(self):
        with self.assertRaises(ValueError):
            p.create(self.root,self.voice,"fish","cuda",["hello"],"Custom","Simple")

    def test_library_and_custom_exact_text(self):
        path = Path(__file__).resolve().parents[1]/"assets/instructions.txt"
        self.assertEqual(len(p.read_custom(path)),4788)
        text = self.root/"list.txt"
        text.write_text("# list\n右に\n200  m 先\n右に\n",encoding="utf-8-sig")
        self.assertEqual(p.read_custom(text),["右に","200  m 先"])
        text.write_text("  \n")
        with self.assertRaises(ValueError):
            p.read_custom(text)

    def test_wording_limits_and_duplicate_filter(self):
        rows = [dict(source=x, sentence=t) for x in ["a","b"] for t in [x,1,1,2,3,4,5]]
        for mode, count in p.VARIETY.items():
            kept = p.variants(rows,mode)
            self.assertEqual(len(kept),2*(count-1))
            self.assertTrue(all(u["sentence"] <= count-1 for u in kept))

    def test_alternates_require_both_decisions(self):
        data = [dict(group="base",source="a",key="1"),dict(group="base",source="b",key="2"),
                dict(group="extra",source="x",key="3")]
        uses = [dict(source=t,sentence="x") for t in ("a","b")]
        marks = {"1":"approved","2":"flagged","3":"approved"}
        base,extra,mappings=p.exportable(data,marks,uses)
        self.assertEqual((base,extra,mappings),([data[0]],[data[2]],[uses[0]]))
        marks["1"]="flagged"
        self.assertEqual(p.exportable(data,marks,uses),([],[],[]))

    def test_pause_resume_skips_completed_chunk_and_retries_only_rejected(self):
        class Tools:
            engine = "fish"
        cfg = dict(instructions=list("abcdefghij"))
        calls = []

        def fake_take(tools,folder,identity,ref,chunk,texts,take):
            calls.append((take,"".join(texts)))
            pack = chunk / f"take-{take}"
            (pack/"decoded").mkdir(parents=True)
            data = [dict(source=t,key=t+str(take),sha256=t) for t in texts if not (take==1 and t=="j")]
            job.listing(pack/"decoded/decoded.jsonl",data)
            if len(calls)==1:
                (folder/"pause").touch()
            return pack,{d["source"] for d in data}

        def run():
            job.generate(self.root,Tools(),cfg,[],None,None)

        with patch.dict(os.environ,STUDIO_PAUSE=str(self.root/"pause")), patch.object(job.audio,"one_take",fake_take):
            with self.assertRaises(job.audio.Paused):
                run()
            (self.root/"pause").unlink()
            run()
            self.assertEqual(calls,[(1,"abcdefgh"),(1,"ij"),(2,"j")])
            p.write(self.root/"decisions.json",{"a1":"approved","b1":"flagged"})
            run()
            self.assertEqual(calls[-1],(3,"b"))
            keys = {c["key"] for c in p.read(self.root/"results.json")["clips"]}
            self.assertIn("b3",keys)
            self.assertIn("a1",keys)
            self.assertNotIn("b1",keys)


if __name__=="__main__":
    unittest.main()
