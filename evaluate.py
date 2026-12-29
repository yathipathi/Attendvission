"""Evaluate separately consented portrait sets without writing biometric data."""

from pathlib import Path
from collections import Counter
import sys
import vision


def evaluate(folder):
    profiles = {}
    for path in sorted((folder / "gallery").glob("*")):
        if not path.is_file():
            continue
        faces = vision.scan(path.read_bytes(), True)
        if len(faces) != 1 or faces[0][1] is None or path.stem in profiles:
            raise ValueError("Each gallery ID needs exactly one clear portrait")
        profiles[path.stem] = faces[0][1]
    if not profiles:
        raise ValueError("No gallery portraits")
    results = Counter()
    for path in sorted((folder / "probes").glob("*/*")):
        if not path.is_file():
            continue
        expected = path.parent.name
        if expected not in profiles and expected != "_unknown":
            raise ValueError("Probe ID missing from gallery")
        faces = vision.scan(path.read_bytes())
        if len(faces) != 1 or faces[0][1] is None:
            results["unclear"] += 1
            continue
        sid, _, _ = vision.match(faces[0][1], profiles)
        if expected == "_unknown":
            results["false_accept" if sid else "correct_rejection"] += 1
        elif not sid:
            results["missed"] += 1
        else:
            results["correct" if sid == expected else "wrong_identity"] += 1
    if not results:
        raise ValueError("No test portraits")
    return dict(results)


if __name__ == "__main__":
    print(evaluate(Path(sys.argv[1])))
