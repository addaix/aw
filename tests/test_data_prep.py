"""Tests of the data path without a model: file type, loading, preparing, cosmograph names."""

import inspect

import pandas as pd
import pytest

from aw import load_for_cosmo
from aw.base import Context, StepConfig
from aw.cosmo import create_cosmo_validator, infer_cosmo_params
from aw.loading import LoadingAgent
from aw.preparing import PreparationAgent
from aw.routing import ExtensionContext, ExtensionRouter
from aw.util import FileSamplerTool, infer_loader_params


def cosmo_stub(data=None, *, point_x_by=None, point_y_by=None, **kwargs):
    """Takes cosmograph's own names (0.5.3) and, like it, no misspelt ones."""
    allowed = {"point_size_by", "point_color_by"}
    assert set(kwargs) <= allowed, kwargs
    assert point_x_by in data and point_y_by in data
    return "widget"


@pytest.fixture
def csv_file(tmp_path):
    def write(text, name="data.csv", encoding="utf-8"):
        path = tmp_path / name
        path.write_bytes(text.encode(encoding))
        return str(path)

    return write


def load(path, **config):
    return LoadingAgent(StepConfig(**config)).execute(path, Context())


# --- file type ---------------------------------------------------------------


@pytest.mark.parametrize(
    "context, expected",
    [
        (dict(url="https://x.org/table.csv"), ".csv"),
        (dict(url="https://x.org/picture.png"), ".png"),
        (dict(url="https://x.org/archive.zip"), ".zip"),
        (dict(url="", explicit_extension="csv"), ".csv"),
        (dict(url="https://x.org/get", content_type="text/csv; charset=utf-8"), ".csv"),
        (dict(url="https://x.org/get", content=b"PK\x03\x04...."), ".zip"),
        # the first ordinary answer is kept ...
        (dict(url="https://x.org/book.xlsx", content=b"PK\x03\x04...."), ".xlsx"),
        # ... unless a later strategy finds a priority extension
        (dict(url="https://x.org/get.php", content=b"%PDF-1.5"), ".pdf"),
        (dict(url="https://x.org/get"), ".bin"),
    ],
)
def test_extension_router(context, expected):
    assert ExtensionRouter()(ExtensionContext(**context)) == expected


def test_extension_router_with_an_added_strategy():
    router = ExtensionRouter().with_appended_strategy(lambda ctx: ".custom")
    assert router("https://x.org/table.csv") == ".csv"
    assert router("https://x.org/get") == ".custom"


# --- loading -----------------------------------------------------------------


def test_a_latin_1_file_is_loaded_on_the_second_attempt(csv_file):
    path = csv_file("name,city\nZoé,Orléans\n", encoding="latin-1")
    df, metadata = load(path)
    assert df.to_dict("list") == {"name": ["Zoé"], "city": ["Orléans"]}
    assert metadata["num_attempts"] == 2


@pytest.mark.parametrize("name, sep", [("d.csv", ";"), ("d.tsv", "\t"), ("d.txt", "|")])
def test_a_retry_keeps_the_separator(csv_file, name, sep):
    text = "name,city,n\nZoé,Orléans,1\n".replace(",", sep)
    df, _ = load(csv_file(text, name, encoding="latin-1"))
    assert list(df.columns) == ["name", "city", "n"]


def test_a_retry_keeps_the_json_lines_setting(csv_file):
    text = '{"name": "Zoé", "n": 1}\n{"name": "Ana", "n": 2}\n'
    df, _ = load(csv_file(text, "d.jsonl", encoding="latin-1"))
    assert df.to_dict("list") == {"name": ["Zoé", "Ana"], "n": [1, 2]}


def test_a_line_with_too_many_fields_is_skipped_on_retry(csv_file):
    df, _ = load(csv_file("a,b\n1,2\n3,4,5\n6,7\n"))
    assert df.to_dict("list") == {"a": [1, 6], "b": [2, 7]}


def test_both_faults_in_one_file(csv_file):
    text = "a;b\né;2\n3;4;5\n6;7\n"
    df, _ = load(csv_file(text, encoding="latin-1"))
    assert df.to_dict("list") == {"a": ["é", "6"], "b": [2, 7]}


def test_the_number_of_skipped_lines_is_reported(csv_file):
    metadata = load(csv_file("a,b\n1,2\n3,4,5\n6,7\n"))[1]
    assert metadata["skipped_lines"] == 1
    assert "skipped_lines" not in load(csv_file("a,b\n1,2\n"))[1]


def test_a_table_under_a_title_is_not_replaced_by_the_title(csv_file):
    text = "Sales report\nGenerated 2024-01-01\nregion,q1,q2\nnorth,1,2\nsouth,3,4\n"
    df, metadata = load(csv_file(text))
    assert df is None and not metadata["success"]


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32"])
def test_a_utf_16_or_32_file_is_loaded(csv_file, encoding):
    df, _ = load(csv_file("name;n\nZoé;1\n", encoding=encoding))
    assert df.to_dict("list") == {"name": ["Zoé"], "n": [1]}


def test_a_picture_is_not_a_table(tmp_path):
    path = tmp_path / "d.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\n1,2\n")
    assert load(str(path))[0] is None


def test_a_pdf_without_a_null_byte_is_not_a_table(tmp_path):
    path = tmp_path / "d.csv"
    path.write_bytes(b"%PDF-1.5\n%\xe2\xe3\n1 0 obj\n<<\n>>\nendobj\n" * 60)
    assert load(str(path))[0] is None


def test_a_file_marked_as_utf_8_is_read_as_utf_8(tmp_path):
    path = tmp_path / "d.csv"
    path.write_bytes(b"\xef\xbb\xbfname,n\ncaf\xe9,2\n")
    df, metadata = load(str(path))
    assert list(df.columns) == ["name", "n"]
    assert metadata["encoding_errors"] == "replace"


def test_one_bad_byte_does_not_turn_the_file_into_latin_1(tmp_path):
    path = tmp_path / "d.csv"
    path.write_bytes(("name,n\n" + "Zoé,1\n" * 300).encode() + b"caf\xe9,2\n")
    df, metadata = load(str(path))
    assert df["name"].iloc[0] == "Zoé" and df["name"].iloc[-1] == "caf\ufffd"
    assert metadata["encoding_errors"] == "replace"


def test_a_sample_that_stops_in_the_middle_of_a_character(csv_file):
    text = "名前;n\n" + "東京;1\n" * 200
    for padding in range(3):
        df, metadata = load(csv_file("x" * padding + text))
        assert df.shape == (200, 2) and metadata["num_attempts"] == 1


def test_a_windows_path_is_a_local_file():
    assert "File not found" in FileSamplerTool()(r"c:\no\such\file.csv")["error"]


def test_an_empty_result_is_retried_without_crashing(csv_file):
    df, metadata = load(csv_file("a,b\n"))
    assert df is None
    assert metadata["error"] == "Max retries exceeded"


@pytest.mark.parametrize(
    "extension, text, expected",
    [
        (".csv", "name,note\nx,this | that\n", {}),
        (".csv", "name,note\nx,a\tb\n", {}),
        (".csv", '"a|b|c",d\n1,2\n', {}),
        (".csv", "a|b\n1,5|2,5|\n", {"sep": "|"}),
        (".csv", "a;b\n1,5;2\n", {"sep": ";"}),
        (".csv", "\n\na\tb\n1\t2\n", {"sep": "\t"}),
        (".tsv", "a\tb|c\n", {"sep": "\t"}),
        (".jsonl", '{"a": "x | y"}', {"lines": True}),
        (".json", '{"a": "x | y"}', {}),
        # the lines below decide between two candidates
        (".txt", "city, country\tvalue\nParis, FR\t1\n", {"sep": "\t"}),
        (".csv", "amount, USD|n\n5|1\n", {"sep": "|"}),
        (".csv", "a,b,c|d\n1,2,3|4\n", {}),
        (".txt", "city, country\tvalue\nParis, FR\t1\nNice, F", {"sep": "\t"}),
        (".csv", "", {}),
        (".csv", "\n", {}),
    ],
)
def test_the_separator_comes_from_the_header(extension, text, expected):
    assert infer_loader_params(extension, text) == expected


# --- preparing ---------------------------------------------------------------


def prepare(df):
    validator = create_cosmo_validator(cosmo_function=cosmo_stub)
    agent = PreparationAgent(target="cosmo-ready", target_validator=validator)
    return agent.execute(df, Context())


def test_text_columns_and_rows_survive_preparing():
    df = pd.DataFrame({"name": ["ann", "bob", "cid"], "value": [3, 1, 2]})
    prepared, metadata = prepare(df)
    assert metadata["success"], metadata
    assert list(prepared["name"]) == ["ann", "bob", "cid"]
    assert list(prepared["value"]) == [3, 1, 2]


def test_a_table_of_text_only_gets_coordinates():
    prepared, metadata = prepare(pd.DataFrame({"name": ["ann", None, "cid"]}))
    assert metadata["success"], metadata
    assert len(prepared) == 3


def test_numbers_stored_as_text_are_converted():
    df = pd.DataFrame({"x": ["1", "2", "?"], "y": ["3", "4", "5"], "z": list("abc")})
    prepared, metadata = prepare(df)
    assert metadata["success"], metadata
    assert prepared.to_dict("list") == {"x": [1, 2], "y": [3, 4], "z": ["a", "b"]}


def test_a_failed_attempt_that_empties_the_table_is_not_built_on():
    agent = PreparationAgent(target_validator=lambda df: (False, {"error": "no"}))
    result, metadata = agent.execute(pd.DataFrame({"a": [None, None]}), Context())
    assert not metadata["success"]
    assert len(result) == 2


def test_a_column_that_the_validator_names_is_dealt_with():
    def validator(df):
        if not pd.api.types.is_numeric_dtype(df["day"]):
            return False, {"error": "[day] not numeric"}
        if df["name"].isna().any():
            return False, {"error": "column name has nulls"}
        return True, {}

    df = pd.DataFrame(
        {
            "day": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
            "name": ["ann", None, "cid"],
            "note": [None, "b", "c"],
            "x": [1, 2, 3],
            "y": [4, 5, 6],
        }
    )
    agent = PreparationAgent(target="cosmo-ready", target_validator=validator)
    prepared, metadata = agent.execute(df, Context())
    assert metadata["success"], metadata
    assert list(prepared["name"]) == ["ann", "cid"]


@pytest.mark.parametrize("problem", ["contains NaN", "has missing values", "has nulls"])
def test_rows_without_a_value_in_a_named_column_are_dropped(problem):
    def validator(df):
        return not df["label ($)"].isna().any(), {"error": f"column label ($) {problem}"}

    df = pd.DataFrame({"label ($)": ["a", None, "c"], "x": [1, 2, 3], "y": [4, 5, 6]})
    agent = PreparationAgent(target="cosmo-ready", target_validator=validator)
    prepared, metadata = agent.execute(df, Context())
    assert metadata["success"] and list(prepared["x"]) == [1, 3]


@pytest.mark.parametrize(
    "days", [pd.to_datetime(["2024-01-01"]), pd.Categorical(["1"])]
)
def test_a_column_is_converted_when_none_is_named(days):
    def validator(df):
        is_numeric = pd.api.types.is_numeric_dtype(df["day"])
        return is_numeric, {"error": "some columns are not numeric"}

    df = pd.DataFrame({"day": days, "x": [1], "y": [4]})
    agent = PreparationAgent(target="cosmo-ready", target_validator=validator)
    assert agent.execute(df, Context())[1]["success"]


def test_categories_that_are_numbers_stay_categories():
    def validator(df):
        is_numeric = pd.api.types.is_numeric_dtype(df["day"])
        return is_numeric, {"error": "column day is not numeric"}

    clusters = pd.Categorical([1, None, 2, None])
    df = pd.DataFrame({"day": list("1234"), "cluster": clusters, "x": 1, "y": 2})
    agent = PreparationAgent(target="cosmo-ready", target_validator=validator)
    prepared, metadata = agent.execute(df, Context())
    assert metadata["success"] and len(prepared) == 4
    assert prepared["cluster"].dtype == "category"


def test_a_marked_binary_file_is_refused(tmp_path):
    path = tmp_path / "d.csv"
    path.write_bytes(b"\xef\xbb\xbfa,b\n" + b"\x00\xe9,1\n" * 9)
    assert load(str(path))[0] is None


def test_a_column_of_lists_is_no_colour():
    df = pd.DataFrame([{"tags": ["x"], "name": "a"}, {"tags": [], "name": "b"}])
    prepared, metadata = prepare(df)
    assert metadata["success"], metadata
    numbers = df.assign(x=[1, 2], y=[3, 4])
    assert infer_cosmo_params(numbers)["point_color_by"] == "name"


# --- cosmograph --------------------------------------------------------------


def test_the_suggested_parameters_are_cosmographs():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4], "c": [5, 6], "kind": ["u", "v"]})
    params = infer_cosmo_params(df)
    assert params == {
        "point_x_by": "a",
        "point_y_by": "b",
        "point_size_by": "c",
        "point_color_by": "kind",
    }
    success, info = create_cosmo_validator(cosmo_function=cosmo_stub)(df)
    assert success, info
    assert info["params"] == params


def test_the_parameters_exist_in_the_installed_cosmograph():
    cosmograph = pytest.importorskip("cosmograph")
    names = inspect.signature(cosmograph.cosmo).parameters
    assert {"point_x_by", "point_y_by", "point_size_by", "point_color_by"} <= set(names)


def test_the_readme_quick_start(csv_file):
    df, metadata = load_for_cosmo(csv_file("name,x,y\nann,1,2\nbob,3,4\n"))
    params = metadata["steps"][-1]["metadata"]["validation_result"]["params"]
    assert cosmo_stub(df, **params) == "widget"
