import json
import unittest
from unittest.mock import patch

from appendix_b.figures import figures
from desktop_bridge import Provider, chat


class FigureTests(unittest.TestCase):
    def test_graph_checks(self):
        data = dict(type="graph", vertices=4, edges=[[0, 1], [2, 0], [1, 2]], colors=[0, 1, 2, 0])
        graph, = figures(json.dumps(data))
        self.assertEqual(graph["summary"], "4 vertices · 3 edges · 1 triangle · valid 3-coloring")
        self.assertIn("degree 0", graph["points"][3][2])
        data["colors"][1] = 0
        self.assertIn("invalid 2-coloring", next(figures(json.dumps(data)))["summary"])

    def test_ordinary_output(self):
        for edges in ([[0, 0]], [[1, 2]], [[0, 1], [1, 0]], [[False, 1]], [None]):
            self.assertFalse(list(figures(json.dumps(dict(type="graph", vertices=2, edges=edges)))))
        self.assertFalse(list(figures('{"type":"plot","values":[1,NaN]}\n{"type":[] }\n{"type":')))

    def test_stream_and_saved_result(self):
        calls, events = [], []
        replies = iter(['''```python run
import json
print("cycle")
print(json.dumps(dict(type="graph",vertices=5,edges=[(i,(i+1)%5) for i in range(5)])))
print(json.dumps(dict(type="plot",values=[-2,0,4])))
```''', 'The cycle has five edges.'])

        def stream(provider, messages, system, *args, **kwargs):
            calls.append(system)
            provider.last_thinking = ""
            provider.last_tool_calls = []
            return next(replies)

        with patch.object(Provider, "stream", stream):
            result = chat(dict(provider=dict(name="ollama-local", model="m"), code=True,
                               messages=[dict(role="user", content="Draw a five-cycle and plot values")]),
                          on_delta=lambda s: None, on_tool=events.append)
        self.assertEqual(len(calls), 2)
        self.assertIn('type="graph"', calls[0])
        graph, plot = events[0]["figures"]
        self.assertEqual(graph["line"], 1)
        self.assertEqual(graph["summary"], "5 vertices · 5 edges · 0 triangles")
        self.assertEqual(plot["points"][2][:2], [304, 24])
        self.assertIn(events[0], result["segments"])
        self.assertNotIn("figures", result["turns"][0]["executions"][0])

    def test_labeled_graph_and_degree_deficit(self):
        data = dict(type="graph", vertices=10, edges=[], target_degree=1)
        line = "SUBSTRATE_GRAPH " + json.dumps(data)
        g, p = figures(line + '\nPLOT_JSON: {"type":"plot","values":[40,40]}')
        self.assertEqual((g["line"], p["line"]), (0, 1))
        self.assertIn("10 missing endpoints · at least 5 added edges", g["facts"])
        self.assertFalse(list(figures("ordinary prose " + line)))

    def test_separate_samples(self):
        rows = [f"NEAR alive_sample {9-i} restart {r} step {i}" for r in range(2) for i in range(3)]
        first, second = figures("\n".join(rows))
        self.assertIn("restart 0", first["summary"])
        self.assertIn("restart 1", second["summary"])
        self.assertEqual(len(first["points"]), 3)
        self.assertNotIn("line", second)

    def test_reopen_saved_output(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from research import Projects
        with TemporaryDirectory() as d:
            db = Projects(Path(d))
            pid = db.action(dict(op="create", name="Review"))["id"]
            raw = 'PLOT_JSON {"type":"plot","values":[2,3]}'
            db.save(pid, "test", dict(segments=[dict(type="run", stdout=raw)]))
            saved = db.action(dict(op="open", project=pid))["items"][0]["result"]["segments"][0]
            self.assertEqual(saved["stdout"], raw)
            self.assertEqual(saved["figures"][0]["kind"], "plot")

    def test_utf8_and_long_enumeration(self):
        from code_runner import run_code, result_message
        r = run_code('import sys\nprint(sys.flags.utf8_mode, "√5 ± χ")\n'
                     'for i in range(2000): print("C", i, "color class")\nprint("FINAL")')
        self.assertTrue(r["ok"])
        self.assertTrue(r["stdout"].startswith("1 √5 ± χ"))
        self.assertIn("C 22 color class", r["stdout"])
        self.assertIn("omitted from model feedback", result_message([r]))
        self.assertIn("FINAL", result_message([r]))
