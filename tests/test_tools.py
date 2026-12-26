"""What SafeCodeInterpreter refuses, and what it leaves alone."""

import pytest

from aw import CodeInterpreterTool, ExecutionResult, SafeCodeInterpreter

REFUSED = ["os", "sys", "subprocess", "socket", "urllib"]


@pytest.mark.parametrize("name", REFUSED)
@pytest.mark.parametrize(
    "code", ["import {}", "import {} as m", "from {} import *", "import math, {}", "__import__('{}')"]
)
def test_the_named_modules_are_not_imported(name, code):
    result = SafeCodeInterpreter()(code.format(name))
    assert not result.success
    assert f"does not import '{name}'" in result.error


def test_a_part_of_a_refused_module_is_refused():
    for code in ("import os.path", "from urllib.request import urlopen", "import urllib.parse"):
        assert "does not import" in SafeCodeInterpreter()(code).error


def test_refused_modules_are_not_there_already():
    interpreter = SafeCodeInterpreter(allowed_modules=["math", "os", "urllib.parse"])
    assert interpreter.allowed_modules == ["math"]
    assert "urllib" in interpreter("urllib").error


def test_other_modules_are_imported_with_all_they_import_themselves():
    code = "import tempfile\nfrom collections import Counter\nimport os_like_name_that_is_not_there"
    result = SafeCodeInterpreter()(code)
    assert result.error == "No module named 'os_like_name_that_is_not_there'"
    assert {"tempfile", "Counter"} <= set(result.locals)


def test_the_forms_of_import_keep_their_meaning():
    result = SafeCodeInterpreter()("from xml.dom import minidom\nimport xml.dom")
    assert result.locals["minidom"].__name__ == "xml.dom.minidom"
    assert result.locals["xml"].__name__ == "xml"
    package = {"__package__": "aw", "__name__": "aw"}
    result = SafeCodeInterpreter(global_context=package)("from .tools import ExecutionResult")
    assert result.locals["ExecutionResult"] is ExecutionResult
    result = SafeCodeInterpreter(global_context=package)("from .os import x")
    assert result.error == "No module named 'aw.os'"


def test_the_plain_interpreter_imports_them():
    assert CodeInterpreterTool()("import os").success


def test_an_executor_gets_the_code_as_it_is():
    seen = []

    def executor(code, context):
        seen.append(code)
        return ExecutionResult(success=True)

    assert SafeCodeInterpreter(executor=executor)("import os").success
    assert seen == ["import os"]
