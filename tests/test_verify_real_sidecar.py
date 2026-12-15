"""Synthetic fixture tests, exercising the real executable if configured."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import socket
from unittest.mock import patch
import struct
import sys
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("smoke",Path(__file__).resolve().parents[1]/"scripts/verify_real_sidecar.py")
smoke=importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


class SmokeTest(unittest.TestCase):
    def fixture(self,root,count=8):
        bliss,side=root/"bliss.db",root/"side.db"
        with smoke.closing(sqlite3.connect(bliss)) as b:
            b.execute("CREATE TABLE TracksV2(File TEXT, Ignore INTEGER)")
            b.executemany("INSERT INTO TracksV2 VALUES(?,0)",[(f"music/{i}.flac",) for i in range(count)])
            b.commit()
        with smoke.closing(sqlite3.connect(side)) as s:
            s.executescript("""PRAGMA user_version=3;
                CREATE TABLE feature_models(model_key TEXT PRIMARY KEY, preprocessing_version TEXT,
                    aggregation TEXT, classes_json TEXT, validated_against_essentia INTEGER);
                CREATE TABLE feature_tracks(track_file TEXT, model_id TEXT, capability TEXT,
                    model_key TEXT, audio_sha256 TEXT, scores_f32_le BLOB, PRIMARY KEY(track_file,model_id));
                CREATE TABLE feature_track_state(track_file TEXT, model_id TEXT, file_size INTEGER,
                    model_key TEXT, PRIMARY KEY(track_file,model_id));""")
            for model,(_,cap,n) in smoke.HEADS.items():
                s.execute("INSERT INTO feature_models VALUES(?,?,?,?,0)",
                          (model+"-pin","pre","mean",smoke.json.dumps([f"L{i}" for i in range(n)])))
                for i in range(count-1):
                    if i==count-2 and model=="moodtheme": continue
                    key=f"music/{i}.flac"
                    raw=struct.pack("<"+"f"*n,*[((j+i*3)%n)/100 for j in range(n)])
                    s.execute("INSERT INTO feature_tracks VALUES(?,?,?,?,?,?)",
                              (key,model,cap,model+"-pin","a"*64,raw))
                    s.execute("INSERT INTO feature_track_state VALUES(?,?,?,?)",(key,model,10,model+"-pin"))
            s.commit()
        return bliss,side

    def test_research_projection_exact_rows(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from project_guidance_snapshot import project
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                b,s=self.fixture(root,450)
                with smoke.closing(sqlite3.connect(s)) as db:
                    db.execute("CREATE TABLE analysis_history (payload BLOB)")
                    db.execute("INSERT INTO analysis_history VALUES (zeroblob(1048576))")
                    # Retain stale state and an unselected retired model.
                    db.execute("UPDATE feature_track_state SET model_key='stale' WHERE track_file='music/100.flac' AND model_id='genre'")
                    db.execute("INSERT INTO feature_models VALUES ('retired','old','mean','[]',0)")
                    db.commit()
                pins={m:m+"-pin" for m in smoke.HEADS}
                output=root/"projected"
                report=project(s,output)
                self.assertTrue(report["source_unchanged"])
                self.assertEqual(report["rows_verified"]["feature_models"],3)
                self.assertEqual(report["rows_verified"]["feature_tracks"],897)
                self.assertLess(report["projection_bytes"],report["source_bytes"])
                self.assertFalse(report["native_signal_parity_verified"])
                with smoke.closing(smoke.readonly(b)) as bc, smoke.closing(smoke.readonly(s)) as sc, smoke.closing(smoke.readonly(output/"guidance-projection.sqlite")) as pc:
                    self.assertEqual(smoke.select_cohort(bc,sc,pins,True,401,32),
                                     smoke.select_cohort(bc,pc,pins,True,401,32))
                with self.assertRaises(ValueError):
                    project(s,output)
                Path(str(s)+"-wal").touch()
                with self.assertRaises(ValueError):
                    project(s,root/"bad")
        finally:
            sys.path.pop(0)

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_BIN"),"native process not configured")
    def test_research_projection_native_parity(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from project_guidance_snapshot import project
            from benchmark_real_sidecar_phases import benchmark
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                b,s=self.fixture(root,450)
                output=root/"projected"
                project(s,output)
                binary=Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"])
                pins={m:m+"-pin" for m in smoke.HEADS}
                original=benchmark(binary,s,b,pins,True,401,[1,32],1,root)
                compact=benchmark(binary,output/"guidance-projection.sqlite",b,pins,True,401,[1,32],1,root)
                self.assertEqual(original["candidate_head_coverage"],compact["candidate_head_coverage"])
                self.assertTrue(original["independent_geometry_and_confidence_match"])
                self.assertTrue(compact["independent_geometry_and_confidence_match"])
                self.assertEqual([g["emitted_signals"] for g in original["groups"]],
                                 [g["emitted_signals"] for g in compact["groups"]])
        finally:
            sys.path.pop(0)

    def test_selection_and_companion_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            b,s=self.fixture(root)
            pins={m:m+"-pin" for m in smoke.HEADS}
            with smoke.closing(smoke.readonly(b)) as bc, smoke.closing(smoke.readonly(s)) as sc:
                a,c,allowed,v=smoke.select_cohort(bc,sc,pins,True,6)
                self.assertEqual(len(a),2)
                self.assertEqual(len(c),6)
                self.assertEqual(sorted(len(allowed[k]) for k in c),[0,1,2,2,2,2])
            Path(str(s)+"-wal").touch()
            with self.assertRaises(ValueError):
                smoke.closed_copy(s,root/"copy.db")

    def test_ssh_scope_and_checksum_guards(self):
        for path in ("relative", "/tmp/../other", "/tmp/evil;echo", "/tmp//bad"):
            with self.assertRaises(ValueError):
                smoke.remote_path(path)
        with self.assertRaises(ValueError):
            smoke.SSHTransport("-bad@host","host","/tmp/bin","/tmp/run","a"*64)
        t=smoke.SSHTransport("user@host","host","/tmp/bin","/tmp/run","a"*64)
        with patch.object(t,"ssh",return_value=b"wrong-host\n"):
            with self.assertRaises(ValueError):
                t.stage(Path("f"),Path("a"),"b"*64,"c"*64)
        with patch.object(t,"ssh",return_value=b"wrong-digest /tmp/bin\n"):
            with self.assertRaises(ValueError):
                t.verify_files({t.binary:t.binary_sha})

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_BIN"),"native process not configured")
    def test_real_phase_timing(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from benchmark_real_sidecar_phases import benchmark
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                b,s=self.fixture(root)
                args=(Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"]),s,b,
                      {m:m+"-pin" for m in smoke.HEADS},True,6,[1,2],2,root)
                report=benchmark(*args)
                self.assertEqual(report["status"],"PASS")
                self.assertEqual(report["candidate_head_coverage"],{"0":1,"1":1,"2":4})
                self.assertTrue(report["source_databases_unchanged"])
                self.assertEqual([g["anchors"] for g in report["groups"]],[1,2])
                self.assertEqual([len(g["samples"]) for g in report["groups"]],[2,2])
                self.assertTrue(all(g["batches"]==[6] for g in report["groups"]))
                self.assertTrue(all(g["median_ms"]["prepare_ms"]>=0 for g in report["groups"]))
                self.assertFalse(report["host_deadlines_exercised"])
                Path(str(s)+"-wal").touch()
                with self.assertRaises(ValueError):
                    benchmark(*args)
        finally:
            sys.path.pop(0)

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_BIN"),"native process not configured")
    def test_real_phase_timing_batched_cohort(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from benchmark_real_sidecar_phases import benchmark
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                b,s=self.fixture(root,450)
                report=benchmark(Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"]),s,b,
                    {m:m+"-pin" for m in smoke.HEADS},True,401,[1,32],1,root)
                self.assertEqual(report["status"],"PASS")
                self.assertEqual(report["candidate_head_coverage"],{"0":1,"1":1,"2":399})
                self.assertEqual([g["anchors"] for g in report["groups"]],[1,32])
                self.assertTrue(all(g["candidates"]==401 and g["batches"]==[200,200,1]
                                    for g in report["groups"]))
                self.assertTrue(report["independent_geometry_and_confidence_match"])
                self.assertTrue(report["source_databases_unchanged"])
        finally:
            sys.path.pop(0)

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_SSH"),"SSH fixture not configured")
    def test_projection_ab_reuses_original(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from project_guidance_snapshot import project
            from benchmark_real_sidecar_phases import benchmark
            from benchmark_projection_ab import compare
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                b,s=self.fixture(root,450)
                with smoke.closing(sqlite3.connect(s)) as db:
                    db.execute("CREATE TABLE history(payload BLOB)")
                    db.execute("INSERT INTO history VALUES(zeroblob(1048576))")
                    db.commit()
                out=root/"compact"
                project(s,out)
                c=out/"guidance-projection.sqlite"
                binary=Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"]).resolve()
                old,new=(smoke.SSHTransport(os.environ["ESSENTIA_NATIVE_SMOKE_SSH"],
                    socket.gethostname(),str(binary),str(root/w),smoke.digest(binary))
                    for w in ("original","projected"))
                pins={m:m+"-pin" for m in smoke.HEADS}
                benchmark(str(binary),s,b,pins,True,401,[1,32],1,root,old)
                result=compare(s,c,b,pins,True,root,old,new,smoke.digest(s),smoke.digest(c),1)
                self.assertTrue(result["native_signal_confidence_bitwise_equal"])
                self.assertFalse(result["original_retransferred"])
                self.assertEqual(len(result["groups"]),2)
                self.assertEqual(result["groups"][1]["pair_order"],[["projection","original"]])
                self.assertEqual(result["candidate_head_coverage"],{"0":1,"1":1,"2":399})
                self.assertEqual(sorted(p.name for p in (root/"projected").iterdir()),
                    ["features.sqlite","identities.json"])
        finally:
            sys.path.pop(0)

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_SSH"),"SSH fixture not configured")
    def test_ssh_phase_timing_batched_cohort(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from benchmark_real_sidecar_phases import benchmark
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                b,s=self.fixture(root,450)
                binary=Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"]).resolve()
                remote=root/"remote-phase"
                transport=smoke.SSHTransport(os.environ["ESSENTIA_NATIVE_SMOKE_SSH"],
                    socket.gethostname(),str(binary),str(remote),smoke.digest(binary))
                report=benchmark(str(binary),s,b,{m:m+"-pin" for m in smoke.HEADS},
                    True,401,[1,32],1,root,transport)
                self.assertEqual(report["status"],"PASS")
                self.assertEqual(report["timing_transport"],"ssh_phase_roundtrip")
                self.assertFalse(report["native_only_phase_times"])
                self.assertFalse(report["remote_reap_independently_verified"])
                self.assertTrue(report["remote_snapshot_retained"])
                self.assertTrue(report["remote_snapshot_and_executable_unchanged"])
                self.assertFalse(report["remote_bliss_database_transferred"])
                self.assertTrue(all(g["batches"]==[200,200,1] for g in report["groups"]))
                self.assertEqual(sorted(p.name for p in remote.iterdir()),
                                 ["features.sqlite","identities.json"])
                self.assertEqual(report["candidate_head_coverage"],{"0":1,"1":1,"2":399})
                with self.assertRaises(ValueError):
                    benchmark(str(binary),s,b,{m:m+"-pin" for m in smoke.HEADS},
                        True,401,[1,32],1,root,transport)
        finally:
            sys.path.pop(0)

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_SSH"),"SSH fixture not configured")
    def test_real_ssh_native_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            b,s=self.fixture(root)
            binary=Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"]).resolve()
            remote=root/"remote"
            t=smoke.SSHTransport(os.environ["ESSENTIA_NATIVE_SMOKE_SSH"],
                                 socket.gethostname(),str(binary),str(remote),smoke.digest(binary))
            report=smoke.smoke(str(binary),s,b,{m:m+"-pin" for m in smoke.HEADS},True,6,root,t)
            self.assertEqual(report["status"],"PASS")
            self.assertEqual(report["partial_candidate_heads"],1)
            self.assertEqual(report["unavailable_candidate_heads"],1)
            self.assertTrue(report["remote_snapshot_and_executable_unchanged"])
            self.assertIsNone(report["native_session_seconds"])
            self.assertGreater(report["ssh_session_seconds"],0)
            self.assertEqual(sorted(p.name for p in remote.iterdir()),["features.sqlite","identities.json"])
            with self.assertRaises(ValueError):
                t.stage(s,remote/"identities.json",smoke.digest(s),smoke.digest(remote/"identities.json"))

    @unittest.skipUnless(os.environ.get("ESSENTIA_NATIVE_SMOKE_BIN"),"native process not configured")
    def test_native_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            b,s=self.fixture(root)
            report=smoke.smoke(Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"]),s,b,
                               {m:m+"-pin" for m in smoke.HEADS},True,6,root)
            self.assertEqual(report["status"],"PASS")
            self.assertEqual(report["partial_candidate_heads"],1)
            self.assertEqual(report["unavailable_candidate_heads"],1)
            self.assertTrue(report["batch_order_singleton_invariance"])


if __name__=="__main__":
    unittest.main()
