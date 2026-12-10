from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from kenshi_k2_codec import decode_k2, encode_k2  # noqa: E402


GOLDEN = bytes.fromhex(
    "4b3201a5"
    "53434f55542d310000000000000000000000000000000000"
    "785634124523403020100203efcdab8904050306d6"
    "0000803f00000040000080bf000000000000003f000000bf"
    "000080400000004100008041"
)

SOURCES = (
    tuple(
        path.relative_to(ROOT).as_posix()
        for path in sorted((ROOT / "firmware").rglob("*.ino"))
        if re.search(
            r"struct __attribute__\(\(packed\)\) JanusKenshiPacket \{",
            path.read_text(),
        )
    )
)


class KenshiK2CodecTests(unittest.TestCase):
    def test_original_cpp_declarations_emit_literal_golden(self):
        self.assertTrue(SOURCES)
        offsets = {
            "magic": 0, "version": 2, "flags": 3, "nodeId": 4,
            "seq": 28, "worker_id": 32, "uptime_ms": 34,
            "activeBubbleNodes": 38, "virtualNodes": 39, "worldFlags": 40,
            "sector": 44, "predictedSector": 45, "jobState": 46,
            "priority": 47, "rssi": 48, "entropy": 49, "activity": 53,
            "confidence": 57, "values": 61,
        }
        for source in SOURCES:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                text = (ROOT / source).read_text()
                declaration = re.search(
                    r"struct __attribute__\(\(packed\)\) JanusKenshiPacket \{.*?\n\};",
                    text, re.DOTALL,
                )
                self.assertIsNotNone(declaration)
                assertions = "\n".join(
                    f"static_assert(offsetof(JanusKenshiPacket, {field}) == {offset});"
                    for field, offset in offsets.items()
                )
                cpp = """
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
""" + declaration.group() + "\n" + assertions + """
static_assert(sizeof(JanusKenshiPacket) == 85);
static_assert(sizeof(float) == 4);
int main() {
  const uint16_t endian = 1;
  if (*reinterpret_cast<const uint8_t*>(&endian) != 1) return 1;
  JanusKenshiPacket p{};
  p.magic[0] = 'K'; p.magic[1] = '2'; p.version = 1; p.flags = 0xa5;
  std::memcpy(p.nodeId, "SCOUT-1", 7);
  p.seq = 0x12345678; p.worker_id = 0x2345; p.uptime_ms = 0x10203040;
  p.activeBubbleNodes = 2; p.virtualNodes = 3; p.worldFlags = 0x89abcdef;
  p.sector = 4; p.predictedSector = 5; p.jobState = 3; p.priority = 6;
  p.rssi = -42; p.entropy = 1; p.activity = 2; p.confidence = -1;
  p.values[0] = 0; p.values[1] = 0.5f; p.values[2] = -0.5f;
  p.values[3] = 4; p.values[4] = 8; p.values[5] = 16;
  return std::fwrite(&p, sizeof(p), 1, stdout) == 1 ? 0 : 1;
}
"""
                src = Path(tmp) / "golden.cpp"
                binary = Path(tmp) / "golden"
                src.write_text(cpp)
                subprocess.run(["c++", "-std=c++17", str(src), "-o", str(binary)], check=True)
                emitted = subprocess.run([str(binary)], check=True, stdout=subprocess.PIPE).stdout
                self.assertEqual(emitted, GOLDEN)
                packet = decode_k2(emitted)
                self.assertEqual(packet.node_id, "SCOUT-1")
                self.assertEqual(packet.seq, 0x12345678)
                self.assertEqual(packet.worker_id, 0x2345)
                self.assertEqual(packet.world_flags, 0x89abcdef)
                self.assertEqual(packet.rssi, -42)
                self.assertEqual(packet.values, (0, 0.5, -0.5, 4, 8, 16))
                self.assertEqual(encode_k2(packet), GOLDEN)

    def test_invalid_wire_inputs(self):
        invalid = [
            GOLDEN[:-1], GOLDEN + b"\0", b"TP" + GOLDEN[2:],
            b"PN" + GOLDEN[2:], GOLDEN[:2] + b"\x02" + GOLDEN[3:],
            GOLDEN[:4] + b"\0" * 24 + GOLDEN[28:],
            GOLDEN[:4] + b"A" * 24 + GOLDEN[28:],
            GOLDEN[:46] + b"\x06" + GOLDEN[47:],
        ]
        for offset in range(49, 85, 4):
            for value in (bytes.fromhex("0000807f"), bytes.fromhex("0000c07f")):
                invalid.append(GOLDEN[:offset] + value + GOLDEN[offset + 4:])
        for raw in invalid:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    decode_k2(raw)

    def test_preserves_unknown_flags_and_node_padding(self):
        raw = GOLDEN[:3] + b"\xff" + GOLDEN[4:]
        packet = decode_k2(raw)
        self.assertEqual(packet.flags, 0xff)
        self.assertEqual(encode_k2(packet), raw)


if __name__ == "__main__":
    unittest.main()
