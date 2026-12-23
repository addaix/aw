"""Loading agent for converting data sources to pandas DataFrames.

Implements the ReAct pattern to iteratively try different loading strategies
until successful or max retries reached.
"""

import codecs
from typing import Any
from collections.abc import MutableMapping

from aw.base import StepConfig, Context
from aw.routing import DEFAULT_MAGIC_BYTES_MAP
from aw.tools import CodeInterpreterTool, ExecutionResult
from aw.util import (
    FileSamplerTool,
    infer_loader_from_extension,
    infer_loader_params,
    compute_dataframe_info,
    default_llm_factory,
)
from aw.validation import is_type, is_not_empty, all_validators


#: The longer marks first: UTF-32's little-endian one begins with UTF-16's
_BYTE_ORDER_MARKS = (
    ("utf-32", (codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)),
    ("utf-16", (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)),
)


class LoadingAgent:
    """Agent that loads data from various sources into pandas DataFrames.

    Uses ReAct loop:
    1. Thought: Analyze source (extension, sample) to choose loader
    2. Action: Generate code to load data
    3. Observe: Execute code and capture result/error
    4. Validate: Check if result is valid DataFrame
    5. Repeat or finish

    Example:
        >>> agent = LoadingAgent()
        >>> context = Context()
        >>> df, metadata = agent.execute('/path/to/data.csv', context)
    """

    def __init__(self, config: StepConfig = None):
        """Initialize loading agent.

        Args:
            config: Configuration for the agent (LLM, validator, tools, etc.)
        """
        self.config = config or StepConfig()
        self.llm = self.config.resolve_llm()

        # Set up tools
        self.file_sampler = FileSamplerTool()
        self.code_interpreter = CodeInterpreterTool()

        # Set up validator (DataFrame type + not empty)
        if self.config.validator is None:
            import pandas as pd

            self.validator = all_validators(is_type(pd.DataFrame), is_not_empty())
        else:
            self.validator = self.config.resolve_validator()

    def execute(
        self, source_uri: str, context: MutableMapping[str, Any]
    ) -> tuple[Any, dict[str, Any]]:
        """Execute loading agent to load data from source.

        Args:
            source_uri: URI of data source (file path or URL)
            context: Context for storing intermediate results

        Returns:
            Tuple of (dataframe, metadata)
        """
        # Initialize attempt history
        attempts = []

        # Step 1: Sample the file
        file_info = self.file_sampler(source_uri)
        attempts.append({"step": "file_sample", "result": file_info})

        if "error" in file_info:
            return None, {
                "success": False,
                "error": file_info["error"],
                "attempts": attempts,
            }

        # Try to load with increasingly sophisticated approaches
        for attempt_num in range(self.config.max_retries):
            # Step 2: Generate loading code
            code = self._generate_loading_code(file_info, attempts, attempt_num)

            attempts.append(
                {"attempt": attempt_num, "step": "generate_code", "code": code}
            )

            # Step 3: Execute code
            exec_result = self.code_interpreter(code)
            attempts.append(
                {
                    "attempt": attempt_num,
                    "step": "execute",
                    "success": exec_result.success,
                    "output": exec_result.output,
                    "error": exec_result.error,
                    "error_type": _error_type(exec_result),
                }
            )

            if not exec_result.success:
                # Execution failed - try again with error info
                continue

            # Get the DataFrame from execution result
            df = exec_result.locals.get("df")
            skipped_lines = len(exec_result.locals.get("skipped_lines", ()))
            if skipped_lines and skipped_lines >= len(df):
                attempts[-1] |= {
                    "success": False,
                    "error": f"{skipped_lines} lines do not fit the first one",
                }
                continue

            # Step 4: Validate
            is_valid, validation_info = self.validator(df)
            attempts.append(
                {
                    "attempt": attempt_num,
                    "step": "validate",
                    "success": is_valid,
                    "info": validation_info,
                }
            )

            if is_valid:
                # Success! Compute metadata and return
                df_info = compute_dataframe_info(df)
                metadata = {
                    "success": True,
                    "source_uri": source_uri,
                    "file_info": file_info,
                    "df_info": df_info,
                    "attempts": attempts,
                    "num_attempts": attempt_num + 1,
                }
                if "encoding_errors='replace'" in code:
                    metadata["encoding_errors"] = "replace"
                if skipped_lines:
                    metadata["skipped_lines"] = skipped_lines

                # Store in context
                context["loading"] = {"df": df, "metadata": metadata}

                return df, metadata

        # All attempts failed
        return None, {
            "success": False,
            "error": "Max retries exceeded",
            "attempts": attempts,
        }

    def _generate_loading_code(
        self, file_info: dict, attempts: list[dict], attempt_num: int
    ) -> str:
        """Generate Python code to load the data.

        Uses LLM for sophisticated reasoning, or falls back to heuristics.

        Args:
            file_info: Information about the file
            attempts: History of previous attempts
            attempt_num: Current attempt number

        Returns:
            Python code string to execute
        """
        # For first attempt, use simple heuristics
        if attempt_num == 0:
            return self._generate_initial_code(file_info)

        # For subsequent attempts, use LLM or refined heuristics
        return self._generate_retry_code(file_info, attempts)

    def _generate_initial_code(self, file_info: dict) -> str:
        """Generate initial loading code based on file info."""
        extension = file_info.get("extension", ".csv")
        uri = file_info.get("uri")

        # Infer loader and params
        loader_func = infer_loader_from_extension(extension)
        sample_text = file_info.get("sample_text")
        params = infer_loader_params(extension, sample_text)

        # Build params string
        params_str = ", ".join(f"{k}={repr(v)}" for k, v in params.items())
        if params_str:
            params_str = ", " + params_str

        code = f"""import pandas as pd
df = pd.{loader_func}({repr(uri)}{params_str})
"""
        return code

    def _generate_retry_code(self, file_info: dict, attempts: list[dict]) -> str:
        """Generate retry code based on previous failures.

        Analyzes error messages to adjust parameters.
        """
        extension = file_info.get("extension", ".csv")
        uri = file_info.get("uri")
        loader_func = infer_loader_from_extension(extension)

        # Start from the first attempt's parameters, then adjust for every error so far
        params = infer_loader_params(extension, file_info.get("sample_text"))
        error_types = {a.get("error_type") for a in attempts}

        sample = file_info.get("sample_bytes", b"")
        if "UnicodeDecodeError" in error_types:
            decoding = _decoding_params(sample)
            sample_text = sample.decode(decoding.get("encoding", "utf-8"), "ignore")
            params |= infer_loader_params(extension, sample_text) | decoding

        params_str = ", ".join(f"{k}={repr(v)}" for k, v in params.items())
        if "ParserError" in error_types and loader_func == "read_csv":
            # Leave out the lines with too many fields, and keep count of them
            params_str += ", on_bad_lines=skipped_lines.append, engine='python'"
        params_str = params_str.removeprefix(", ")
        if params_str:
            params_str = ", " + params_str

        code = f"""import pandas as pd
skipped_lines = []
df = pd.{loader_func}({repr(uri)}{params_str})
"""
        return code


def _decoding_params(sample: bytes) -> dict[str, str]:
    r"""How to read a text that is not all UTF-8; ``{}`` when it is no text.

    >>> _decoding_params('é'.encode('utf-16')), _decoding_params(b'caf\xe9')
    ({'encoding': 'utf-16'}, {'encoding': 'latin-1'})
    >>> _decoding_params(b'\x89PNG\x00\x00'), _decoding_params(b'%PDF-1.5')
    ({}, {})

    When the sample is UTF-8 with accents, a bad byte further down is an accident:

    >>> _decoding_params('Zoé'.encode())
    {'encoding_errors': 'replace'}
    """
    for encoding, marks in _BYTE_ORDER_MARKS:
        if sample.startswith(marks):
            return {"encoding": encoding}
    is_markup = (".html", ".xml", ".svg")
    formats = {m: e for m, e in DEFAULT_MAGIC_BYTES_MAP.items() if e not in is_markup}
    if b"\0" in sample or sample.startswith(tuple(formats)):
        return {}
    if sample.startswith(codecs.BOM_UTF8):
        return {"encoding_errors": "replace"}
    try:
        text = codecs.getincrementaldecoder("utf-8")().decode(sample)
    except UnicodeDecodeError:
        return {"encoding": "latin-1"}
    return {"encoding": "latin-1"} if text.isascii() else {"encoding_errors": "replace"}


def _error_type(exec_result: ExecutionResult) -> str:
    """Name of the exception that made the code fail, ``""`` when there is none.

    Read from the traceback: ``ExecutionResult.error`` holds the message only.

    >>> _error_type(CodeInterpreterTool()("int('x')"))
    'ValueError'
    >>> _error_type(CodeInterpreterTool()("x = 1"))
    ''
    """
    first_line_of_error = (exec_result.error or "").partition("\n")[0]
    for line in reversed((exec_result.traceback or "").splitlines()):
        qualified_name, _, message = line.partition(": ")
        if first_line_of_error and message == first_line_of_error:
            return qualified_name.rpartition(".")[-1]
    return ""


def create_loading_agent(
    llm: str = None, validator: Any = None, max_retries: int = 3
) -> LoadingAgent:
    """Factory function to create a loading agent.

    Args:
        llm: LLM model name or callable
        validator: Custom validator (uses default if None)
        max_retries: Maximum retry attempts

    Returns:
        Configured LoadingAgent

    Example:
        >>> agent = create_loading_agent(llm="gpt-4", max_retries=5)
    """
    config = StepConfig(
        llm=llm or "gpt-4", validator=validator, max_retries=max_retries
    )
    return LoadingAgent(config)
