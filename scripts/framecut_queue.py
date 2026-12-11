#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Local, persistent Framecut export queue through the existing MCP server."""
import argparse
import json
import os
import queue
import subprocess
import tempfile
import threading
from pathlib import Path

def write_state(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as handle:
            json.dump(data,handle,indent=2,ensure_ascii=False,allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load_state(path):
    if not Path(path).exists(): return {"version":1,"jobs":[]}
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("version")!=1 or not isinstance(data.get("jobs"),list):raise ValueError("Unsupported queue file")
    return data

class Client:
    def __init__(self,binary):
        self.process=subprocess.Popen([str(binary),"--mcp","headless"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8",bufsize=1)
        self.inbox=queue.Queue()
        self.serial=0
        def reader():
            for line in self.process.stdout:
                try:self.inbox.put(json.loads(line))
                except ValueError:self.inbox.put({"transportError":"Invalid MCP response"})
            self.inbox.put({"transportError":"MCP server closed"})
        threading.Thread(target=reader,daemon=True).start()
    def __enter__(self):
        try:
            self.request("initialize",{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"Framecut queue","version":"1.0"}})
            self.send({"jsonrpc":"2.0","method":"notifications/initialized"})
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise
    def __exit__(self,*_):
        self.process.stdin.close()
        try:self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
    def send(self,message):
        self.process.stdin.write(json.dumps(message,allow_nan=False)+"\n");self.process.stdin.flush()
    def request(self,method,params,timeout=90):
        self.serial+=1;ident=self.serial
        self.send({"jsonrpc":"2.0","id":ident,"method":method,"params":params})
        while True:
            response=self.inbox.get(timeout=timeout)
            if response.get("transportError"):raise RuntimeError(response["transportError"])
            if response.get("id")!=ident:continue
            if "error" in response:raise RuntimeError(str(response["error"]))
            return response["result"]
    def call(self,name,args,timeout=90):
        response=self.request("tools/call",{"name":name,"arguments":args},timeout)
        if response.get("isError"):raise RuntimeError(str(response.get("content")))
        if isinstance(response.get("structuredContent"),dict):return response["structuredContent"]
        for entry in response.get("content",[]):
            if entry.get("type")=="text":
                try:return json.loads(entry["text"])
                except ValueError:continue
        raise RuntimeError("MCP tool did not return structured JSON")

def add_job(state,project,output,codec="h264",crf=20):
    project=str(Path(project).expanduser().resolve());output=str(Path(output).expanduser().resolve())
    if not Path(project).is_dir():raise ValueError("Project folder does not exist")
    if Path(output).suffix.lower()!=".mp4" or Path(output).exists():raise ValueError("Choose a new .mp4 output path")
    if not Path(output).parent.is_dir():raise ValueError("Output parent must exist")
    if any(j["output"]==output for j in state["jobs"]):raise ValueError("Output already in queue")
    job={"id":max([j["id"] for j in state["jobs"]],default=0)+1,"path":project,"output":output,"codec":codec,"crf":crf,"state":"queued"}
    state["jobs"].append(job);return job

def run_jobs(state,path,client):
    for job in state["jobs"]:
        if job["state"]=="running":job["state"]="needs_review"
    write_state(path,state)
    for job in state["jobs"]:
        if job["state"]!="queued":continue
        if Path(job["output"]).exists():
            job["state"]="needs_review";job["error"]="Output already exists; never overwrite automatically";write_state(path,state);continue
        job["state"]="running";write_state(path,state)
        opened=False
        try:
            client.call("project_open",{"path":job["path"]});opened=True
            result=client.call("export_start",{k:job[k] for k in ["path","output","codec","crf"]})
            job["engineJob"]=result["job"];write_state(path,state)
            while True:
                status=client.call("export_wait",{"job":job["engineJob"],"timeoutSeconds":60},timeout=90)
                job["progress"]=status.get("fraction",0);write_state(path,state)
                if status["state"]=="running":continue
                job["state"]="done" if status["state"]=="done" and Path(job["output"]).is_file() else "needs_review"
                if job["state"]!="done":job["error"]=status.get("error") or "Export did not complete"
                break
        except Exception as err:
            job["state"]="needs_review";job["error"]=str(err)[:1000]
        finally:
            if opened:
                try:client.call("project_close",{"path":job["path"]})
                except Exception as err:
                    job["closeError"]=str(err)[:1000]
            write_state(path,state)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue",type=Path,required=True)
    sub=parser.add_subparsers(dest="action",required=True)
    add=sub.add_parser("add");add.add_argument("project");add.add_argument("output");add.add_argument("--codec",choices=["h264","hevc","av1"],default="h264");add.add_argument("--crf",type=int,choices=range(0,52),default=20)
    sub.add_parser("list")
    run=sub.add_parser("run");run.add_argument("--binary",required=True,type=Path)
    args=parser.parse_args()
    # Exclusive queue-file lock: do not let two workers render the same output.
    lock=args.queue.with_name(args.queue.name+".lock")
    lock.parent.mkdir(parents=True,exist_ok=True)
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:parser.error("Queue is locked. Confirm no worker is running before removing the stale lock.")
    try:
        with os.fdopen(fd,"w") as out:out.write(str(os.getpid()))
        state=load_state(args.queue)
        if args.action=="add":add_job(state,args.project,args.output,args.codec,args.crf);write_state(args.queue,state)
        elif args.action=="run":
            if not args.binary.is_file():raise ValueError("Choose the actual Framecut/Concat executable")
            with Client(args.binary.resolve()) as client:run_jobs(state,args.queue,client)
        print(json.dumps(state,indent=2,ensure_ascii=False))
    except (ValueError,OSError,RuntimeError) as err:parser.error(str(err))
    finally:lock.unlink(missing_ok=True)

if __name__=="__main__":main()
