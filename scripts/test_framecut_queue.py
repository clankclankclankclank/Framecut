import tempfile
import unittest
from pathlib import Path
from framecut_queue import add_job, load_state, write_state, run_jobs

class FakeClient:
    def __init__(self,output):self.output=output;self.calls=[]
    def call(self,name,args,**kwargs):
        self.calls.append(name)
        if name=="export_start":return {"job":"j1"}
        if name=="export_wait":self.output.write_bytes(b"test");return {"state":"done","fraction":1}
        return {}

class QueueTests(unittest.TestCase):
    def test_durable_queue_and_execution(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);project=root/"project";project.mkdir();output=root/"result.mp4";path=root/"jobs.json"
            state=load_state(path);add_job(state,project,output);write_state(path,state)
            client=FakeClient(output);run_jobs(load_state(path),path,client)
            self.assertEqual(load_state(path)["jobs"][0]["state"],"done")
            self.assertEqual(client.calls,["project_open","export_start","export_wait","project_close"])
    def test_interrupted_job_not_replayed(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);project=root/"project";project.mkdir();output=root/"result.mp4";path=root/"jobs.json"
            state=load_state(path);add_job(state,project,output)["state"]="running"
            client=FakeClient(output);run_jobs(state,path,client)
            self.assertEqual(load_state(path)["jobs"][0]["state"],"needs_review")
            self.assertEqual(client.calls,[])
