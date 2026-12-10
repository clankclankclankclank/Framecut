import json
import unittest
from framecut_plan import compile_plan, caption_plan

class PlanTests(unittest.TestCase):
    def test_batch(self):
        result=compile_plan("/tmp/project","split clip abc at 2.5s\nset clip xyz speed to 1.5x")
        self.assertEqual(result["params"]["command"],{"op":"batch","commands":[{"op":"splitClips","clipIds":["abc"],"time":2.5},{"op":"setClipSpeed","clipId":"xyz","speed":1.5,"ripple":False}]})
    def test_refuse_unknown(self):
        for line in ["execute shell", "set clip x speed to 0x", "split clip x at 100000s"]:
            with self.assertRaises(ValueError): compile_plan("/project",line)
    def test_caption_exchange(self):
        payload={"method":"captions.place","params":{"path":"/other","clipId":"other","segments":[{"start":0,"end":1,"text":"日本語"}]}}
        plan=caption_plan("/my-project","clip-1",json.dumps(payload))
        self.assertEqual(plan["params"]["path"],"/my-project")
        self.assertEqual(plan["params"]["segments"][0]["text"],"日本語")
    def test_invalid_caption(self):
        with self.assertRaises(ValueError): caption_plan("/project","clip",json.dumps([{"start":1,"end":0,"text":"bad"}]))

if __name__=="__main__":
    unittest.main()
