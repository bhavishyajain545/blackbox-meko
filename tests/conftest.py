import os
import sys
from pathlib import Path

os.environ["BLACKBOX_FAKE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from blackbox import world
from blackbox.fake_meko import seeded
from blackbox.llm import ScriptedLLM
from blackbox.server import scripted_answer


@pytest.fixture
def meko():
    return seeded()


@pytest.fixture
def llm():
    return ScriptedLLM(scripted_answer)


@pytest.fixture
def incident():
    return world.get_incident("INC-204")
