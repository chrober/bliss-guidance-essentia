import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("abi", Path(__file__).resolve().parents[1] / "scripts/verify_pi_arm64_abi.py")
abi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abi)

REPORT = """  Class: ELF64
  Data: 2's complement, little endian
  Machine: AArch64
      [Requesting program interpreter: /lib/ld-linux-aarch64.so.1]
 0x0001 (NEEDED) Shared library: [libc.so.6]
Version needs section '.gnu.version_r' contains 1 entry:
  0x0010: Name: GLIBC_2.17 Flags: none
  0x0020: Name: GLIBC_2.40 Flags: none
"""

class TestABI(unittest.TestCase):
    def test_ceiling(self):
        self.assertEqual(abi.verify(REPORT), (2,40,0))
        self.assertEqual(abi.verify(REPORT.replace("2.40","2.9")), (2,17,0))
        for bad in ("2.41", "2.40.1", "PRIVATE", "ABI_DT_RELR"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                abi.verify(REPORT.replace("2.40",bad))
    def test_identity(self):
        for old,new in (("AArch64","ARM"),("ELF64","ELF32"),("little endian","big endian"),
                        ("/lib/ld-linux-aarch64.so.1","/lib/ld-musl-aarch64.so.1"),
                        ("Version needs section","Version definition section"),("libc.so.6","other.so")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                abi.verify(REPORT.replace(old,new))

if __name__ == "__main__":
    unittest.main()
