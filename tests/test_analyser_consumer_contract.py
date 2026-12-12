"""Compatibility with the actual pinned analyser v3 DDL, using synthetic data only."""
import os
from pathlib import Path
import re
import sqlite3
import struct
import tempfile
import unittest
from test_verify_real_sidecar import smoke


def schema(source, name):
    text = (source / "src" / name).read_text(encoding="utf-8")
    match = re.search(r'const SCHEMA: &str = r#"(.*?)"#;', text, re.S)
    if not match:
        raise ValueError("pinned analyser schema constant not found")
    return match.group(1)


class AnalyserContractTest(unittest.TestCase):
    def test_exact_pins_current_rows_and_additive_history(self):
        source = Path(os.environ["ESSENTIA_ANALYSER_SOURCE"])
        binary = Path(os.environ["ESSENTIA_NATIVE_SMOKE_BIN"])
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            side, bliss = root/"features.db", root/"bliss.db"
            with smoke.closing(sqlite3.connect(bliss)) as b:
                b.execute("CREATE TABLE TracksV2(File TEXT, Ignore INTEGER)")
                b.executemany("INSERT INTO TracksV2 VALUES(?,0)", [(f"music/{i}.flac",) for i in range(8)])
                b.commit()
            with smoke.closing(sqlite3.connect(side)) as s:
                s.executescript(schema(source,"storage.rs"))
                s.executescript(schema(source,"scan_history.rs"))
                s.execute("PRAGMA user_version=3")
                for m,(_,cap,n) in smoke.HEADS.items():
                    for suffix in ("pin","other"):
                        s.execute("""INSERT INTO feature_models(model_key,embedding_model,classification_model,
                            models_sha256_json,preprocessing_version,aggregation,classes_json,validated_against_essentia)
                            VALUES(?,?,?,?,?,?,?,0)""",
                            (m+"-"+suffix,"fixture","fixture","{}","pre","mean",smoke.json.dumps([f"L{j}" for j in range(n)])))
                    for i in range(7):
                        key=f"music/{i}.flac"
                        pin=m+("-other" if i==6 and m=="moodtheme" else "-pin")
                        vec=struct.pack("<"+"f"*n,*[((j+i*3)%n)/100 for j in range(n)])
                        s.execute("""INSERT INTO feature_tracks(track_file,model_id,capability,audio_sha256,
                            model_key,scores_f32_le,patches_analyzed) VALUES(?,?,?,?,?,?,1)""",
                            (key,m,cap,"a"*64,pin,vec))
                        s.execute("INSERT INTO feature_track_state VALUES(?,?,?,?,?)",(key,m,10,1,pin))
                # Same-family metadata is advisory, never an alias for the other exact pin.
                s.execute("INSERT INTO analysis_runs(run_id,analyser_version,settings_json,model_keys_json) VALUES(1,'fixture',?,?)",
                          (smoke.json.dumps({"semantic_family_candidate":"same-unreviewed"}),
                           smoke.json.dumps({m:m+"-pin" for m in smoke.HEADS})))
                s.execute("""INSERT INTO analysis_attempts(attempt_id,run_id,track_file,outcome,file_size,modified_ns,audio_sha256)
                    VALUES(1,1,'music/0.flac','success',10,1,?)""",("a"*64,))
                s.execute("INSERT INTO feature_attempt_links VALUES('music/0.flac','genre',1)")
                s.execute("""INSERT INTO analysis_attempts(attempt_id,run_id,track_file,outcome,file_size,modified_ns)
                    VALUES(2,1,'music/0.flac','analysis_failed',10,1)""")
                s.execute("""INSERT INTO feature_decode_diagnostics(track_file,model_id,model_key,policy,status,
                    warning_count,stderr_lines,audio_sha256,file_size,modified_ns)
                    VALUES('music/0.flac','genre','genre-pin','accept','accepted',1,1,?,10,1)""",("a"*64,))
                s.execute("""INSERT INTO feature_decode_messages VALUES('music/0.flac','genre','genre-pin','["fixture warning"]','[]',0,0)""")
                s.execute("""INSERT INTO analysis_attempts(attempt_id,run_id,track_file,outcome,file_size,modified_ns)
                    VALUES(3,1,'music/7.flac','analysis_failed',11,2)""")
                for m,(_,cap,n) in smoke.HEADS.items():
                    s.execute("""INSERT INTO feature_retired_tracks(track_file,model_id,model_key,capability,
                        audio_sha256,scores_f32_le,patches_analyzed,analyzed_at,retired_by_attempt_id,reason)
                        VALUES('music/7.flac',?,?,?,?,?,1,CURRENT_TIMESTAMP,3,'source_stat_changed')""",
                        (m,m+"-pin",cap,"a"*64,struct.pack("<"+"f"*n,*[j/100 for j in range(n)])))
                s.commit()
            pins={m:m+"-pin" for m in smoke.HEADS}
            with smoke.closing(smoke.readonly(bliss)) as b, smoke.closing(smoke.readonly(side)) as s:
                a,c,allowed,v=smoke.select_cohort(b,s,pins,True,6)
                self.assertEqual(len(a+c),8)
                self.assertEqual(allowed["music/0.flac"],["genre","moodtheme"])
                self.assertEqual(allowed["music/6.flac"],["genre"])
                self.assertEqual(allowed["music/7.flac"],[])
            report=smoke.smoke(binary,side,bliss,pins,True,6,root)
            self.assertEqual(report["status"],"PASS")
            self.assertEqual(report["complete_candidate_heads"],4)
            self.assertEqual(report["partial_candidate_heads"],1)
            self.assertEqual(report["unavailable_candidate_heads"],1)
            self.assertTrue(report["source_databases_unchanged"])


if __name__=="__main__":
    unittest.main()
