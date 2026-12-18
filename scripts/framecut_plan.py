#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compile a small, explicit editing grammar into reviewable Framecut API requests.

No subprocess, network access or project mutation. Send reviewed requests through
the local editor API or MCP integration. The native editor validates clip IDs,
timeline bounds and the command transaction when executing.
"""
import argparse
import json
import math
import re
from pathlib import Path

ID = r"[A-Za-z0-9_.:-]{1,128}"
NUM = r"(?:\d+(?:\.\d+)?|\.\d+)"
def number(value, lower=0, upper=86400):
    n = float(value)
    if not math.isfinite(n) or not lower <= n <= upper:
        raise ValueError("Numeric value outside supported range")
    return n

def compile_line(line):
    line = line.strip()
    for pattern, fn in [
        (rf"split clip ({ID}) at ({NUM})(?:s| seconds)?", lambda m: {"op":"splitClips","clipIds":[m[1]],"time":number(m[2])}),
        (rf"duplicate clip ({ID})", lambda m: {"op":"duplicateClips","clipIds":[m[1]]}),
        (rf"set clip ({ID}) speed to ({NUM})x", lambda m: {"op":"setClipSpeed","clipId":m[1],"speed":number(m[2],.1,16),"ripple":False}),
        (rf"set clip ({ID}) rotation to (-?{NUM}) degrees", lambda m: {"op":"setClipTransform","clipId":m[1],"rotation":number(m[2],-360,360)}),
        (rf"remove clip ({ID})( ripple)?", lambda m: {"op":"removeClips","clipIds":[m[1]],"ripple":bool(m[2])}),
        (rf"detach audio from clip ({ID})", lambda m: {"op":"detachAudio","clipId":m[1]}),
    ]:
        match = re.fullmatch(pattern, line, re.IGNORECASE)
        if match:
            return fn(match)
    raise ValueError("Unrecognized edit: " + line[:120])

def compile_plan(project, instructions):
    if not project or len(project)>4096 or "\x00" in project:
        raise ValueError("Invalid project folder")
    lines = [line.strip() for line in instructions.splitlines() if line.strip()]
    if not 1 <= len(lines) <= 100:
        raise ValueError("Enter 1–100 explicit editing instructions")
    commands = [compile_line(line) for line in lines]
    return {"jsonrpc":"2.0","id":1,"method":"edit.apply","params":{
        "path":project,"command":{"op":"batch","commands":commands}}}

def caption_plan(project, clip_id, source):
    if not project or len(project)>4096 or "\x00" in project or not re.fullmatch(ID,clip_id):
        raise ValueError("Invalid project or clip ID")
    data=json.loads(source)
    if isinstance(data,dict) and data.get("method")=="captions.place":
        data=data.get("params",{}).get("segments")
    if not isinstance(data,list) or not 1<=len(data)<=50000:
        raise ValueError("Expected 1–50000 caption segments")
    cues=[]
    for cue in data:
        if not isinstance(cue,dict) or type(cue.get("start")) not in (int,float) or type(cue.get("end")) not in (int,float):
            raise ValueError("Invalid caption time")
        start,end=number(cue["start"]),number(cue["end"])
        text=cue.get("text")
        if end<=start or not isinstance(text,str) or not text.strip() or len(text)>10000:
            raise ValueError("Invalid caption segment")
        cues.append({"start":start,"end":end,"text":text})
    return {"jsonrpc":"2.0","id":1,"method":"captions.place","params":{
        "path":project,"clipId":clip_id,"segments":cues}}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    edit=sub.add_parser("edit");edit.add_argument("project");edit.add_argument("instructions",type=Path)
    captions=sub.add_parser("captions");captions.add_argument("project");captions.add_argument("clip_id");captions.add_argument("file",type=Path)
    args=parser.parse_args()
    try:
        source=args.instructions if args.action=="edit" else args.file
        if source.stat().st_size>10*1024*1024: raise ValueError("Input exceeds 10 MiB")
        contents=source.read_text(encoding="utf-8")
        plan=compile_plan(args.project,contents) if args.action=="edit" else caption_plan(args.project,args.clip_id,contents)
        print(json.dumps(plan,ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,OSError) as err:
        parser.error(str(err))

if __name__=="__main__":
    main()
