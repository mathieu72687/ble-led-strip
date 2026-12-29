#!/usr/bin/env python3
"""Decode an Android btsnoop_hci.log into ATT writes (and notifications), then
optionally align write-bursts to a JSON list of labelled actions.

btsnoop format: 16-byte header ("btsnoop\\0", ver=1, datalink), then records of
[orig_len u32][incl_len u32][flags u32][drops u32][ts_us i64][data]. Android datalink
is 1002 (H4): data[0] is the HCI packet type (0x02=ACL). We reassemble L2CAP per ACL
handle, pick CID 0x0004 (ATT), and pull Write Command/Request (0x52/0x12) + Notifications.

Usage:
  python3 tools/snoop_decode.py <btsnoop.log> [--manifest logs/capture_manifest.json]
                                 [--handles logs/handle_map.json] [--gap 1.2]
"""
import argparse
import json
import os
import struct

BTSNOOP_MAGIC = b"btsnoop\x00"
EPOCH_DELTA_US = 0x00dcddb30f2f8000  # us between 0000-01-01 and 1970-01-01

ATT_OPS = {
    0x01: "ErrorRsp", 0x02: "MTUReq", 0x03: "MTURsp", 0x04: "FindInfoReq",
    0x05: "FindInfoRsp", 0x06: "FindByTypeReq", 0x07: "FindByTypeRsp",
    0x08: "ReadByTypeReq", 0x09: "ReadByTypeRsp", 0x0a: "ReadReq", 0x0b: "ReadRsp",
    0x0c: "ReadBlobReq", 0x0d: "ReadBlobRsp", 0x10: "ReadByGroupReq",
    0x11: "ReadByGroupRsp", 0x12: "WriteReq", 0x13: "WriteRsp", 0x16: "PrepWriteReq",
    0x17: "PrepWriteRsp", 0x18: "ExecWriteReq", 0x19: "ExecWriteRsp",
    0x1b: "Notify", 0x1d: "Indicate", 0x1e: "Confirm", 0x52: "WriteCmd",
}
WRITE_OPS = {0x12, 0x52, 0x16}  # WriteReq, WriteCmd, PrepWrite


def parse_btsnoop(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != BTSNOOP_MAGIC:
        raise ValueError(f"not a btsnoop file (magic={data[:8]!r})")
    ver, datalink = struct.unpack(">II", data[8:16])
    recs = []
    off = 16
    n = len(data)
    while off + 24 <= n:
        orig_len, incl_len, flags, drops, ts = struct.unpack(">IIIIq", data[off:off+24])
        off += 24
        pkt = data[off:off+incl_len]
        off += incl_len
        recs.append((flags, ts, pkt))
    return ver, datalink, recs


def us_to_unix(ts_us):
    return (ts_us - EPOCH_DELTA_US) / 1e6


def decode(path):
    ver, datalink, recs = parse_btsnoop(path)
    # reassembly buffers per ACL handle: {handle: (remaining_l2cap_len, cid, bytearray)}
    reasm = {}
    events = []  # dicts: ts_unix, dir(host->ctrl=TX), acl_handle, cid, att_op, att_handle, value
    for flags, ts, pkt in recs:
        if not pkt:
            continue
        ptype = pkt[0]
        if ptype != 0x02:   # only ACL data
            continue
        if len(pkt) < 5:
            continue
        hf, total_len = struct.unpack("<HH", pkt[1:5])
        acl_handle = hf & 0x0FFF
        pb = (hf >> 12) & 0x3
        payload = pkt[5:5+total_len]
        direction = "TX" if (flags & 0x1) == 0 else "RX"  # bit0: 0=sent(host->ctrl)
        if pb in (0x2, 0x0, 0x3):  # start of L2CAP message (BLE uses 0)
            if len(payload) < 4:
                # incomplete header; stash
                reasm[acl_handle] = [None, None, bytearray(payload)]
                continue
            l2_len, cid = struct.unpack("<HH", payload[:4])
            body = bytearray(payload[4:])
            if len(body) >= l2_len:
                _emit(events, ts, direction, acl_handle, cid, bytes(body[:l2_len]))
                reasm.pop(acl_handle, None)
            else:
                reasm[acl_handle] = [l2_len, cid, body]
        elif pb == 0x1:  # continuation
            st = reasm.get(acl_handle)
            if not st:
                continue
            st[2] += payload
            l2_len, cid, body = st
            if l2_len is not None and len(body) >= l2_len:
                _emit(events, ts, direction, acl_handle, cid, bytes(body[:l2_len]))
                reasm.pop(acl_handle, None)
    return ver, datalink, events


def _emit(events, ts, direction, acl_handle, cid, l2payload):
    if cid != 0x0004:   # ATT only
        return
    if not l2payload:
        return
    op = l2payload[0]
    rec = {"ts_unix": us_to_unix(ts), "dir": direction, "acl": acl_handle,
           "op": op, "op_name": ATT_OPS.get(op, f"0x{op:02x}")}
    if op in WRITE_OPS and len(l2payload) >= 3:
        att_handle = struct.unpack("<H", l2payload[1:3])[0]
        rec["handle"] = att_handle
        rec["value"] = l2payload[3:].hex()
    elif op in (0x1b, 0x1d) and len(l2payload) >= 3:  # notify/indicate
        att_handle = struct.unpack("<H", l2payload[1:3])[0]
        rec["handle"] = att_handle
        rec["value"] = l2payload[3:].hex()
    else:
        rec["raw"] = l2payload.hex()
    events.append(rec)


def load_handle_map(path):
    if path and os.path.exists(path):
        with open(path) as f:
            m = json.load(f)
        return {int(k): v for k, v in m.items()}
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--handles", default=None)
    ap.add_argument("--gap", type=float, default=1.2, help="idle gap (s) splitting bursts")
    ap.add_argument("--writes-only", action="store_true")
    args = ap.parse_args()

    ver, datalink, events = decode(args.log)
    hmap = load_handle_map(args.handles)
    writes = [e for e in events if "handle" in e and e["op"] in WRITE_OPS]
    print(f"# btsnoop ver={ver} datalink={datalink} att_events={len(events)} writes={len(writes)}")
    if not events:
        print("# no ATT events found")
        return

    t0 = events[0]["ts_unix"]
    def uuid(h):
        return hmap.get(h, f"handle_{h}")

    # group writes into bursts by idle gap
    bursts = []
    cur = []
    last = None
    for w in writes:
        if last is not None and (w["ts_unix"] - last) > args.gap:
            bursts.append(cur); cur = []
        cur.append(w); last = w["ts_unix"]
    if cur:
        bursts.append(cur)

    print(f"# {len(bursts)} write-bursts (gap>{args.gap}s)\n")
    manifest = None
    if args.manifest and os.path.exists(args.manifest):
        with open(args.manifest) as f:
            manifest = json.load(f)

    labels = None
    if manifest:
        labels = [r["label"] for r in manifest["records"]]

    for bi, burst in enumerate(bursts):
        rel = burst[0]["ts_unix"] - t0
        lbl = ""
        if labels and bi < len(labels):
            lbl = f"  <= ~{labels[bi]}" if len(bursts) == len(labels) else ""
        print(f"== burst {bi}  t+{rel:7.2f}s  ({len(burst)} writes){lbl}")
        for w in burst:
            h = w.get("handle")
            print(f"    {uuid(h):16s} h={h:<4} {w['op_name']:8s} {w['value']}")
    if labels and len(bursts) != len(labels):
        print(f"\n# NOTE: bursts({len(bursts)}) != actions({len(labels)}); align manually by t+ vs manifest mac_t0_rel")


if __name__ == "__main__":
    main()
