"""The decoder, on a small btsnoop log built here (no real capture is published)."""
import struct

from tools.snoop_decode import EPOCH_DELTA_US, decode


def acl(payload, start=True):
    flags = 0x0040 | (0x0000 if start else 0x1000)
    return b"\x02" + struct.pack("<HH", flags, len(payload)) + payload


def write_request(value, handle=0x14):
    att = b"\x12" + struct.pack("<H", handle) + value
    return struct.pack("<HH", len(att), 0x0004) + att


def log(tmp_path, packets):
    data = b"btsnoop\x00" + struct.pack(">II", 1, 1002)
    for i, p in enumerate(packets):
        data += struct.pack(">IIIIq", len(p), len(p), 0, 0, EPOCH_DELTA_US + i * 1_000_000) + p
    path = tmp_path / "snoop.log"
    path.write_bytes(data)
    return str(path)


def test_reads_a_write(tmp_path):
    _, datalink, events = decode(log(tmp_path, [acl(write_request(bytes.fromhex("55010201")))]))
    assert datalink == 1002
    assert [(e["handle"], e["value"], e["dir"]) for e in events] == [(0x14, "55010201", "TX")]


def test_joins_a_packet_cut_in_two(tmp_path):
    whole = write_request(bytes.fromhex("550701ff0000"))
    _, _, events = decode(log(tmp_path, [acl(whole[:8]), acl(whole[8:], start=False)]))
    assert [e["value"] for e in events] == ["550701ff0000"]


def test_ignores_other_channels(tmp_path):
    other = struct.pack("<HH", 2, 0x0006) + b"\x01\x02"
    _, _, events = decode(log(tmp_path, [acl(other)]))
    assert events == []
