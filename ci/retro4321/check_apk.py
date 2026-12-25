#!/usr/bin/env python3
"""Verify ordinary debug APK compilation/packaging only, without executing it."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile

REQUIRED = {
    b"Lio/github/ccch1mneyyy/dsh_app/phone/PhoneControl;",
    b"Lio/github/ccch1mneyyy/dsh_app/phone/CompanionPhoneFix;",
}

def variant_class_defs(data, wanted):
    """Read only DEX descriptor indices and class definitions, not code."""
    if len(data) < 112 or data[:4] != b"dex\n":
        raise ValueError("unsupported DEX")
    def u32(offset):
        return struct.unpack_from("<I",data,offset)[0]
    if u32(40) != 0x12345678:
        raise ValueError("unexpected DEX endianness")
    # DEX header: string_ids, type_ids, class_defs. Only read descriptors.
    string_count,string_off = u32(56),u32(60)
    type_count,type_off = u32(64),u32(68)
    class_count,class_off = u32(96),u32(100)
    for count,offset,width in ((string_count,string_off,4),(type_count,type_off,4),(class_count,class_off,32)):
        if offset > len(data) or count > (len(data)-offset)//width:
            raise ValueError("invalid DEX section bounds")
    seen=set()
    for i in range(class_count):
        tid=u32(class_off+32*i)
        if tid>=type_count: raise ValueError("invalid class type")
        sid=u32(type_off+4*tid)
        if sid>=string_count: raise ValueError("invalid descriptor string")
        pos=u32(string_off+4*sid)
        # string_data_item begins ULEB128 UTF16 length. Class descriptors
        # being checked are ASCII, so compare their bytes only.
        for _ in range(5):
            if pos>=len(data): raise ValueError("invalid string length")
            v=data[pos]; pos+=1
            if not v&0x80: break
        else: raise ValueError("invalid string length")
        end=data.find(b"\0",pos,min(len(data),pos+512))
        if end != -1:
            desc=data[pos:end]
            if desc in wanted: seen.add(desc)
    return seen

def main():
    p=argparse.ArgumentParser()
    p.add_argument("apk",type=Path)
    p.add_argument("--source",required=True)
    p.add_argument("--report",required=True,type=Path)
    args=p.parse_args()
    if args.source not in {
        "c619ed93d6e89b16296b15793ffc4cbdb2fe09d8",
        "9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2",
    }: raise SystemExit("unexpected source")
    required=REQUIRED if args.source.startswith("c619ed") else {x for x in REQUIRED if b"PhoneControl;" in x}
    result={"source":args.source,"scope":"compile/packaging only; no APK installation or execution; no permission or foreground behavior test"}
    try:
        with zipfile.ZipFile(args.apk) as z:
            names=z.namelist()
            native=sorted({n.split("/")[1] for n in names
                           if n.startswith("lib/") and n.endswith("/libflutter.so")})
            if native!=["x86_64"]: raise ValueError("APK Flutter ABI is not x86_64 only")
            with z.open("lib/x86_64/libflutter.so") as f:
                head=f.read(20)
            if head[:6]!=b"\x7fELF\x02\x01" or struct.unpack_from("<H",head,18)[0]!=62:
                raise ValueError("unexpected Flutter ELF architecture")
            defs=set()
            dex_files=[n for n in names if re.fullmatch(r"classes(?:\d+)?\.dex",n)]
            if not dex_files: raise ValueError("no DEX in debug APK")
            for n in dex_files:
                if z.getinfo(n).file_size > 256*1024*1024:
                    raise ValueError("unexpected DEX size")
                defs.update(variant_class_defs(z.read(n),REQUIRED))
            if not required<=defs:
                raise ValueError("required compiled native Kotlin class definitions missing")
            if args.source.startswith("9a2c6fe") and any(b"CompanionPhoneFix;" in x for x in defs):
                raise ValueError("unexpected candidate class in baseline")
            result.update(native_abi="x86_64",dex_count=len(dex_files),
                          verified_class_definitions=sorted(x.decode("ascii") for x in defs))
        with args.apk.open("rb") as f: apk_sha256=hashlib.file_digest(f,"sha256").hexdigest()
        result.update(apk_bytes=args.apk.stat().st_size,apk_sha256=apk_sha256,
                      verdict="android_debug_compile_and_packaging_verified")
        ok=True
    except (OSError,ValueError,zipfile.BadZipFile,struct.error) as exc:
        result["verdict"]="blocked_or_failed"
        result["failure_type"]=type(exc).__name__
        if isinstance(exc,ValueError): result["detail"]=str(exc)
        ok=False
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result,indent=2))
    return 0 if ok else 1

if __name__=="__main__":
    raise SystemExit(main())
