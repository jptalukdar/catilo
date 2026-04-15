"""Tests for catilo configuration management library.

Covers all original inline tests (ported from unittest) plus
regression tests for each bug fix.
"""
import json
import os

import pytest
import yaml
from unittest.mock import patch, MagicMock

from catilo.catilo import (
    VariableDirectory,
    Source,
    FileSource,
    URLSource,
    Priority,
    UnsupportedFileTypeException,
    UndefinedVariableException,
    DuplicateSourceException,
    IncorrectPriorityException,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def vdir():
    """Fresh VariableDirectory with default flat storage."""
    return VariableDirectory()


@pytest.fixture
def vdir_nonflat():
    """VariableDirectory with store_flat=False."""
    return VariableDirectory(store_flat=False)


# ---------------------------------------------------------------------------
# Original tests – ported from inline unittest.TestCase
# ---------------------------------------------------------------------------

class TestRuntimePriority:
    def test_runtime_var_overrides_source(self, vdir):
        vdir.add_source("test1", priority=5, dictionary={
            "key": "val1"
        })
        vdir.add_runtime_var("key", "val2")
        assert vdir.get("key") == "val2"


class TestFlatDictionary:
    def test_nested_dict_dot_notation(self, vdir):
        vdir.add_source("test1", priority=5, dictionary={
            "key": {"key2": 5}
        })
        assert vdir.get("key.key2") == 5

    def test_keys_with_dot_in_name(self, vdir):
        vdir.add_source("test1", priority=5, dictionary={
            "key.key1": {"key2": 5}
        })
        assert vdir.get("key.key1.key2") == 5


class TestEnvironmentVariables:
    def test_env_vars_with_strip(self, vdir, monkeypatch):
        monkeypatch.setenv("CATILO_INFO", "45")
        vdir.enable_environment_vars(strip=True)
        assert vdir.get("INFO") == "45"

    def test_env_vars_without_strip(self, vdir, monkeypatch):
        monkeypatch.setenv("CATILO_MYVAR", "hello")
        vdir.enable_environment_vars()
        assert vdir.get("CATILO_MYVAR") == "hello"

    def test_env_vars_custom_prefix(self, vdir, monkeypatch):
        monkeypatch.setenv("MYAPP_SETTING", "value")
        vdir.enable_environment_vars(prefix="MYAPP_")
        assert vdir.get("MYAPP_SETTING") == "value"


class TestJsonQuery:
    def test_json_query_non_flat(self, vdir_nonflat):
        vdir_nonflat.add_source("test1", priority=5, dictionary={
            "key": {"key2": 5}
        })
        assert vdir_nonflat.jsonquery("key.key2") == [5]

    def test_json_query_flat_warns(self, vdir):
        vdir.add_source("test1", priority=5, dictionary={
            "key": {"key2": 5}
        })
        with pytest.warns(UserWarning):
            result = vdir.jsonquery("key.key2")
        # Flat dict has "key.key2" as a single key; jsonpath can't traverse it
        assert result != [5]


class TestURLSource:
    def test_url_source_valid_json(self, vdir):
        mock_response = MagicMock()
        mock_response.text = json.dumps({
            "fruit": "Apple", "size": "Large", "color": "Red"
        })
        with patch("catilo.catilo.requests.get", return_value=mock_response):
            vdir.add_url_source(
                "SampleJson", 6,
                "https://raw.githubusercontent.com/jptalukdar/catilo/master/tests/tests_data/json/sample1.json",
            )
        assert vdir.get("color") == "Red"

    def test_url_source_invalid_json_raises(self, vdir):
        mock_response = MagicMock()
        mock_response.text = "<html>404 Not Found</html>"
        with patch("catilo.catilo.requests.get", return_value=mock_response):
            with pytest.raises(UnsupportedFileTypeException):
                vdir.add_url_source(
                    "SampleJson", 6,
                    "https://example.com/nonexistent.json",
                )


class TestFileSource:
    def test_load_json_file(self, vdir, tmp_path):
        data = {"fruit": "apple", "colour": "red"}
        json_file = tmp_path / "config.json"
        json_file.write_text(json.dumps(data))

        vdir.add_file_source("test", 3, str(json_file))
        assert vdir.get("fruit") == "apple"

    def test_load_yaml_file(self, vdir, tmp_path):
        data = {"fruit": "mango", "size": "medium"}
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text(yaml.dump(data))

        vdir.add_file_source("test", 3, str(yaml_file))
        assert vdir.get("fruit") == "mango"

    def test_load_yml_file(self, vdir, tmp_path):
        data = {"key": "value"}
        yml_file = tmp_path / "config.yml"
        yml_file.write_text(yaml.dump(data))

        vdir.add_file_source("test", 3, str(yml_file))
        assert vdir.get("key") == "value"

    def test_file_not_found_raises(self, vdir):
        with pytest.raises(Exception, match="Could not find file"):
            vdir.add_file_source("test", 3, "nonexistent.json")

    def test_unsupported_extension_raises(self, vdir):
        with pytest.raises(UnsupportedFileTypeException):
            vdir.add_file_source("test", 6, "test.xml")


class TestSaveDirectory:
    def test_save_as_json(self, vdir, tmp_path):
        vdir.add_source("test1", priority=5, dictionary={
            "key": {"key2": 5}
        })
        output = tmp_path / "output.json"
        vdir.save_directory(str(output))

        with open(output) as f:
            data = json.load(f)
        assert data["key.key2"] == 5

    def test_save_as_yaml(self, vdir, tmp_path):
        vdir.add_source("test1", priority=5, dictionary={
            "key": {"key2": 5}
        })
        output = tmp_path / "output.yml"
        vdir.save_directory(str(output), extension="yml")

        with open(output) as f:
            data = yaml.safe_load(f)
        assert data["key.key2"] == 5

    def test_save_unsupported_extension_raises(self, vdir):
        with pytest.raises(UnsupportedFileTypeException):
            vdir.save_directory("output.xml", extension="xml")

    def test_save_none_path_raises(self, vdir):
        with pytest.raises(FileNotFoundError):
            vdir.save_directory(None)


class TestExceptions:
    def test_duplicate_source_raises(self, vdir):
        vdir.add_source("SampleJson", 6, {})
        with pytest.raises(DuplicateSourceException):
            vdir.add_source("SampleJson", 6, {})

    def test_undefined_variable_raises(self, vdir):
        vdir.add_source("SampleJson", 6, {})
        with pytest.raises(UndefinedVariableException):
            vdir.get("MyKey")

    def test_unsupported_file_type_str(self):
        exc = UnsupportedFileTypeException("xml")
        msg = str(exc)
        assert "xml" in msg


# ---------------------------------------------------------------------------
# Bug-fix regression tests
# ---------------------------------------------------------------------------

class TestBugFixSetPriority:
    """set_priority() was validating but never assigning self.priority."""

    def test_set_priority_updates_value(self):
        source = Source("test", 5, {"a": 1})
        assert source.priority == 5
        source.set_priority(10)
        assert source.priority == 10

    def test_set_priority_accepts_string_numeric(self):
        source = Source("test", 5, {"a": 1})
        source.set_priority("7")
        assert source.priority == 7

    def test_set_priority_rejects_non_numeric(self):
        source = Source("test", 5, {"a": 1})
        with pytest.raises(IncorrectPriorityException):
            source.set_priority("not_a_number")


class TestBugFixDoubleFlattening:
    """FileSource.load_file() was flattening, then _add_source() flattened again."""

    def test_deeply_nested_via_file(self, tmp_path):
        data = {"a": {"b": {"c": "deep"}}}
        json_file = tmp_path / "nested.json"
        json_file.write_text(json.dumps(data))

        vdir = VariableDirectory()
        vdir.add_file_source("test", 3, str(json_file))
        assert vdir.get("a.b.c") == "deep"

    def test_flat_keys_preserved_via_file(self, tmp_path):
        data = {"simple_key": 42}
        json_file = tmp_path / "flat.json"
        json_file.write_text(json.dumps(data))

        vdir = VariableDirectory()
        vdir.add_file_source("test", 3, str(json_file))
        assert vdir.get("simple_key") == 42


class TestBugFixSaveDirectoryFString:
    """Error message was not interpolating {extension} because it lacked the f prefix."""

    def test_error_message_contains_extension(self, vdir):
        with pytest.raises(UnsupportedFileTypeException, match="toml"):
            vdir.save_directory("output.toml", extension="toml")

    def test_error_message_contains_csv(self, vdir):
        with pytest.raises(UnsupportedFileTypeException, match="csv"):
            vdir.save_directory("output.csv", extension="csv")


class TestBugFixEnvDuplicateCheck:
    """Duplicate env source check was using self.sources (UUIDs) instead of self.uuidMappings (names)."""

    def test_duplicate_env_source_detected(self, vdir, monkeypatch):
        monkeypatch.setenv("CATILO_test", "value")
        vdir.enable_environment_vars()
        with pytest.raises(DuplicateSourceException):
            vdir.enable_environment_vars()

    def test_different_prefixes_allowed(self, vdir, monkeypatch):
        monkeypatch.setenv("CATILO_A", "1")
        monkeypatch.setenv("MYAPP_B", "2")
        vdir.enable_environment_vars(prefix="CATILO_")
        vdir.enable_environment_vars(prefix="MYAPP_")
        assert vdir.get("CATILO_A") == "1"
        assert vdir.get("MYAPP_B") == "2"


class TestBugFixDuplicateStr:
    """UnsupportedFileTypeException had two __str__ methods; only the second was active."""

    def test_str_uses_custom_msg(self):
        exc = UnsupportedFileTypeException("toml", msg="Custom message")
        assert str(exc) == "Custom message"

    def test_str_uses_default_msg(self):
        exc = UnsupportedFileTypeException("toml")
        assert "toml" in str(exc)
        assert "Unsupported File format" in str(exc)


# ---------------------------------------------------------------------------
# Additional coverage: priority ordering, round-trips, Source class
# ---------------------------------------------------------------------------

class TestPriorityOrdering:
    def test_lower_value_is_higher_priority(self, vdir):
        vdir.add_source("low_prio", priority=10, dictionary={"key": "low"})
        vdir.add_source("high_prio", priority=1, dictionary={"key": "high"})
        assert vdir.get("key") == "high"

    def test_default_var_lowest_priority(self, vdir):
        vdir.add_default_var("key", "default")
        vdir.add_source("source", priority=50, dictionary={"key": "source"})
        assert vdir.get("key") == "source"

    def test_default_var_used_when_no_override(self, vdir):
        vdir.add_default_var("key", "default")
        assert vdir.get("key") == "default"

    def test_runtime_var_overrides_all(self, vdir):
        vdir.add_source("source", priority=5, dictionary={"key": "source"})
        vdir.add_default_var("key", "default")
        vdir.add_runtime_var("key", "runtime")
        assert vdir.get("key") == "runtime"


class TestRoundTrip:
    def test_json_round_trip(self, tmp_path):
        vdir1 = VariableDirectory()
        vdir1.add_source("input", 5, {"fruit": "apple", "colour": "red"})
        output = tmp_path / "output.json"
        vdir1.save_directory(str(output))

        vdir2 = VariableDirectory()
        vdir2.add_file_source("test", 3, str(output))
        assert vdir2.get("fruit") == "apple"
        assert vdir2.get("colour") == "red"

    def test_yaml_round_trip(self, tmp_path):
        vdir1 = VariableDirectory()
        vdir1.add_source("input", 5, {"name": "catilo", "version": 1})
        output = tmp_path / "output.yaml"
        vdir1.save_directory(str(output), extension="yaml")

        vdir2 = VariableDirectory()
        vdir2.add_file_source("test", 3, str(output))
        assert vdir2.get("name") == "catilo"
        assert vdir2.get("version") == 1


class TestSourceClass:
    def test_get_var(self):
        source = Source("test", 5, {"a": 1, "b": 2})
        assert source.get_var("a") == 1

    def test_get_var_undefined_raises(self):
        source = Source("test", 5, {"a": 1})
        with pytest.raises(UndefinedVariableException):
            source.get_var("nonexistent")

    def test_get_vars_dict(self):
        source = Source("test", 5, {"a": 1, "b": 2})
        assert source.get_vars_dict() == {"a": 1, "b": 2}

    def test_get_priority(self):
        source = Source("test", 5, {"a": 1})
        assert source.get_priority() == 5

    def test_add_var(self):
        source = Source("test", 5, {})
        source.add_var("key", "value")
        assert source.get_var("key") == "value"


class TestCustomSource:
    def test_add_custom_source(self, vdir):
        source = Source("custom", 5, {"x": 99})
        vdir.add_custom_source(source)
        assert vdir.get("x") == 99

    def test_duplicate_custom_source_raises(self, vdir):
        source1 = Source("custom", 5, {"x": 1})
        source2 = Source("custom", 5, {"x": 2})
        vdir.add_custom_source(source1)
        with pytest.raises(DuplicateSourceException):
            vdir.add_custom_source(source2)


class TestBackwardCompatImports:
    """Verify that the old import path still works."""

    def test_import_from_catilo_catilo(self):
        from catilo.catilo import VariableDirectory as VD
        assert VD is not None

    def test_import_from_catilo(self):
        from catilo import VariableDirectory as VD
        assert VD is not None
