import shutil
from pathlib import Path

import pytest

from fhir_flat.analysis import analyze_loaded
from fhir_flat.demo import build
from fhir_flat.loader import load_inputs

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def demo():
    return build()


@pytest.fixture(scope="session")
def demo_an(demo):
    inputs = [(n, b) for n, b in demo.files.items() if n.endswith((".json", ".ndjson"))]
    return analyze_loaded(load_inputs(inputs))


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("demo") / "demo"
    from fhir_flat.cli import main

    assert main(["demo", str(d)]) == 0
    return d


@pytest.fixture(scope="session")
def example_copy(tmp_path_factory):
    d = tmp_path_factory.mktemp("example")
    shutil.copytree(ROOT / "examples" / "demo", d / "demo")
    return d / "demo"
