"""Derive inline research figures from individual Python output lines."""
import json
import math
import re

PALETTE = ("#62ebd1", "#c7b6ff", "#ffc479", "#84bfff", "#ff929a", "#c4eb86")


def graph(data):
    n, edges = data["vertices"], data["edges"]
    colors = data.get("colors")
    # Keep isolated vertices, reject ambiguous multigraphs and numbering.
    if type(n) is not int or n < 1 or not isinstance(edges, list) or n > 512:
        return
    neighbors = [set() for _ in range(n)]
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2:
            return
        a, b = edge
        if any(type(i) is not int or not 0 <= i < n for i in edge) or a == b or b in neighbors[a]:
            return
        neighbors[a].add(b)
        neighbors[b].add(a)
    triangles = sum(len(neighbors[a] & neighbors[b]) for a, b in edges) // 3
    summary = " · ".join(f"{count} {one if count == 1 else many}" for count, one, many in (
        (n, "vertex", "vertices"), (len(edges), "edge", "edges"), (triangles, "triangle", "triangles")))
    palette = [PALETTE[0]] * n
    valid = None
    if colors is not None:
        if not isinstance(colors, list) or len(colors) != n or any(type(c) is not int for c in colors):
            return
        classes = dict.fromkeys(colors)
        def tint(i):
            if i < len(PALETTE):
                return PALETTE[i]
            import colorsys
            rgb = colorsys.hsv_to_rgb((i * .618034) % 1, .52, .94)
            return "#" + "".join(f"{round(v * 255):02x}" for v in rgb)

        lookup = {c: tint(i) for i, c in enumerate(classes)}
        palette = [lookup[c] for c in colors]
        valid = all(colors[a] != colors[b] for a, b in edges)
        summary += f" · {'valid' if valid else 'invalid'} {len(classes)}-coloring"
    points = []
    for i, adjacent in enumerate(neighbors):
        angle = math.tau * i / n
        radius = 104 if n > 1 else 0
        label = f"Vertex {i} · degree {len(adjacent)}"
        if colors is not None:
            label += f" · color {colors[i]}"
        points.append([round(160 + radius * math.sin(angle), 2),
                       round(120 - radius * math.cos(angle), 2), label, palette[i]])
    degrees = [len(row) for row in neighbors]
    facts = f"Minimum degree {min(degrees)}"
    target = data.get("target_degree")
    if type(target) is int and 0 <= target < n:
        deficits = [max(0, target - degree) for degree in degrees]
        lower = max(max(deficits), (sum(deficits) + 1) // 2)
        facts += (f" · degree target {target} · {sum(deficits)} missing endpoints"
                  f" · at least {lower} added edges by degree alone")
    return dict(kind="graph", summary=summary, facts=facts, coloring_valid=valid, points=points, edges=edges)


def plot(data):
    values = data["values"]
    if not isinstance(values, list) or len(values) < 2:
        return
    if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
        return
    lo, hi = min(values), max(values)
    if not math.isfinite(hi - lo):
        return
    points = [[round(16 + 288*i/(len(values)-1), 2),
               round(216 - 192*((v-lo)/(hi-lo)), 2) if hi != lo else 120,
               f"Sample {i} · {v}", PALETTE[0]] for i, v in enumerate(values)]
    return dict(kind="plot", summary=f"{len(values)} samples · min {lo} · max {hi}", points=points)


# A model may print a short identifier before its JSON. Keep ordinary prose inert.
_LABEL = re.compile(r"^([A-Za-z_]\w*)\s*(?:[:=]\s*|\s+)(?=\{)")
_SAMPLE = re.compile(r"NEAR alive_sample (\d+) restart (\d+) step (\d+)")


def figures(stdout):
    samples = {}
    for index, line in enumerate(stdout.split("\n")):
        line = line.strip()
        match = _SAMPLE.fullmatch(line)
        if match:
            value, restart, step = match.groups()
            series = samples.setdefault(restart, [])
            if step == str(len(series)) and len(value) < 16:
                series.append(int(value))
            continue
        label = _LABEL.match(line)
        if label:
            line = line[label.end():]
        if not line.startswith("{"):
            continue
        try:
            data = json.loads(line)
            build = {"graph": graph, "plot": plot}.get(data.get("type"))
            if build and (figure := build(data)):
                if label:
                    figure["summary"] = label[1] + " · " + figure["summary"]
                yield dict(line=index, **figure)
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            continue  # Ordinary output remains available verbatim.
    for restart, values in samples.items():
        if len(values) >= 2:
            chart = plot(dict(values=values))
            chart["summary"] = f"Sampled survivors · restart {restart} · " + chart["summary"]
            yield chart


def attach_figures(run):
    stdout = run.get("stdout", "")
    if "{" in stdout or "NEAR alive_sample" in stdout:
        drawings = list(figures(stdout))
        if drawings:
            run["figures"] = drawings
