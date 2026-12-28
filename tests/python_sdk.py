"""Exercise the Python client through the actual packaged CLI."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from sculptis import Sculptis


class ClientTest(unittest.TestCase):
    def test_workflow(self):
        client = Sculptis()
        with tempfile.TemporaryDirectory() as root:
            model = Path(root) / "part.glb"
            report = client.eval("a=box(2,3,4)", outputs=[model])
            self.assertEqual(report["parts"]["a"]["volume"], 24)
            self.assertTrue(model.is_file())
            self.assertTrue(all(p["watertight"] for p in client.inspect(model)["parts"].values()))
            stl = model.with_suffix(".stl")
            client.convert(model, stl)
            self.assertTrue(stl.is_file())
            result = client.eval("a=icosphere(1,subdiv=3)", part="a", outputs=[model], lods=3)
            self.assertEqual(len(result["lods"]), 3)
            self.assertTrue(all(Path(level["path"]).is_file() for level in result["lods"]))
            with self.assertRaises(subprocess.CalledProcessError):
                client.eval("assert false")


if __name__ == "__main__":
    unittest.main()
