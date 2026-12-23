"""Preparation agent for transforming data to meet target requirements.

Implements ReAct pattern with functional validation (try-the-purpose approach).
"""

import re
from typing import Any, Callable
from collections.abc import MutableMapping

from aw.base import StepConfig, Context
from aw.tools import CodeInterpreterTool
from aw.util import compute_dataframe_info, default_llm_factory
from aw.validation import functional_validator


# Generated-code snippet: text columns that hold numbers become numeric, the others
# (names, labels, dates) are left as they are. A column holds numbers when more than
# half of its non-null values parse as one; what does not parse becomes null. Categories
# that are numbers already (codes, cluster ids) stay categories.
_CONVERT_NUMERIC_TEXT_COLUMNS = """
for col in transformed_df.select_dtypes(include=['object', 'string', 'category']).columns:
    categories = getattr(transformed_df[col].dtype, 'categories', None)
    if categories is not None and pd.api.types.is_numeric_dtype(categories):
        continue
    as_numbers = pd.to_numeric(transformed_df[col], errors='coerce')
    if as_numbers.notna().sum() * 2 > transformed_df[col].notna().sum():
        transformed_df[col] = as_numbers
"""

# Generated-code snippet: only a null in a numeric column costs a row.
_DROP_ROWS_WITH_NUMERIC_NULLS = """
transformed_df = transformed_df.dropna(
    subset=list(transformed_df.select_dtypes(include='number').columns)
)
"""

# The same two for given columns (templates: ``columns``)
_CONVERT_COLUMNS = """
for col in {columns!r}:
    transformed_df[col] = pd.to_numeric(transformed_df[col], errors='coerce')
"""
_DROP_ROWS_WITH_NULLS = """
transformed_df = transformed_df.dropna(subset={columns!r})
"""


class PreparationAgent:
    """Agent that prepares data to meet target requirements.

    Uses ReAct loop with functional validation:
    1. Thought: Analyze current data state vs. requirements
    2. Action: Generate transformation code
    3. Observe: Execute code and capture result
    4. Validate: Try to use data for its purpose (e.g., visualization)
    5. Repeat or finish

    Example:
        >>> agent = PreparationAgent(target='cosmo-ready')  # doctest: +SKIP
        >>> context = Context({'loading': {'df': df}})  # doctest: +SKIP
        >>> prepared_df, metadata = agent.execute(df, context)  # doctest: +SKIP
    """

    def __init__(
        self,
        config: StepConfig = None,
        target: str = "generic",
        target_validator: Callable = None,
    ):
        """Initialize preparation agent.

        Args:
            config: Configuration for the agent
            target: Target format/purpose (e.g., 'cosmo-ready', 'ml-ready')
            target_validator: Custom validator for target requirements
        """
        self.config = config or StepConfig()
        self.llm = self.config.resolve_llm()
        self.target = target

        # Set up code interpreter
        self.code_interpreter = CodeInterpreterTool()

        # Set up validator
        if target_validator:
            self.validator = target_validator
        elif self.config.validator:
            self.validator = self.config.resolve_validator()
        else:
            # Use a basic validator
            self.validator = lambda df: (True, {"note": "No validation specified"})

    def execute(
        self, input_df: Any, context: MutableMapping[str, Any]
    ) -> tuple[Any, dict[str, Any]]:
        """Execute preparation agent to transform data.

        Args:
            input_df: Input DataFrame to prepare
            context: Context for storing intermediate results

        Returns:
            Tuple of (prepared_dataframe, metadata)
        """
        import pandas as pd

        # Initialize
        attempts = []
        current_df = input_df.copy() if hasattr(input_df, "copy") else input_df

        # Get initial info
        initial_info = compute_dataframe_info(current_df)
        attempts.append({"step": "initial_analysis", "info": initial_info})

        # Iterate with transformations
        for attempt_num in range(self.config.max_retries):
            # Step 1: Generate transformation code
            code = self._generate_transformation_code(
                current_df, initial_info, attempts, attempt_num
            )

            attempts.append(
                {"attempt": attempt_num, "step": "generate_code", "code": code}
            )

            # Step 2: Execute transformation
            exec_result = self.code_interpreter(
                code, context={"df": current_df, "pd": pd}
            )

            attempts.append(
                {
                    "attempt": attempt_num,
                    "step": "execute",
                    "success": exec_result.success,
                    "output": exec_result.output,
                    "error": exec_result.error,
                }
            )

            if not exec_result.success:
                # Execution failed - try again
                continue

            # Get transformed DataFrame
            transformed_df = exec_result.locals.get("transformed_df", current_df)

            # Step 3: Validate with target validator
            is_valid, validation_info = self.validator(transformed_df)
            attempts.append(
                {
                    "attempt": attempt_num,
                    "step": "validate",
                    "success": is_valid,
                    "info": validation_info,
                }
            )

            if is_valid:
                # Success!
                final_info = compute_dataframe_info(transformed_df)
                metadata = {
                    "success": True,
                    "target": self.target,
                    "initial_info": initial_info,
                    "final_info": final_info,
                    "validation_result": validation_info,
                    "attempts": attempts,
                    "num_attempts": attempt_num + 1,
                }

                # Store in context
                context["preparing"] = {"df": transformed_df, "metadata": metadata}

                return transformed_df, metadata

            # Validation failed but code ran - build on the result, unless it lost
            # every row: nothing can be prepared from an empty table
            if len(transformed_df):
                current_df = transformed_df

        # Max retries exceeded
        return current_df, {
            "success": False,
            "error": "Max retries exceeded",
            "target": self.target,
            "attempts": attempts,
        }

    def _generate_transformation_code(
        self, df: Any, initial_info: dict, attempts: list[dict], attempt_num: int
    ) -> str:
        """Generate transformation code.

        Args:
            df: Current DataFrame
            initial_info: Initial analysis info
            attempts: History of attempts
            attempt_num: Current attempt number

        Returns:
            Python code string
        """
        if attempt_num == 0:
            return self._generate_initial_transformation(df, initial_info)
        else:
            return self._generate_retry_transformation(df, initial_info, attempts)

    def _generate_initial_transformation(self, df: Any, info: dict) -> str:
        """Generate initial transformation based on target."""
        if self.target == "cosmo-ready":
            return self._generate_cosmo_transformation(df, info)
        else:
            # Generic: just ensure no nulls
            return """
transformed_df = df.copy()
transformed_df = transformed_df.dropna()
"""

    def _generate_cosmo_transformation(self, df: Any, info: dict) -> str:
        """Generate transformation for cosmograph requirements.

        Cosmograph needs:
        - At least 2 numeric columns for x/y coordinates
        - No nulls in those columns
        """
        numeric_cols = info.get("numeric_columns", [])

        if len(numeric_cols) >= 2:
            # We have numeric columns - just clean them
            return f"""
transformed_df = df.copy()
# Ensure numeric columns are clean
numeric_cols = {numeric_cols[:5]}  # Use first few numeric columns
for col in numeric_cols:
    if col in transformed_df.columns:
        transformed_df[col] = pd.to_numeric(transformed_df[col], errors='coerce')
# Drop rows with nulls in numeric columns
transformed_df = transformed_df.dropna(subset=numeric_cols)
"""
        else:
            # Need to create or convert numeric columns
            return f"""
import numpy as np
transformed_df = df.copy()
{_CONVERT_NUMERIC_TEXT_COLUMNS}
# If still too few numeric columns, create coordinates
numeric_cols = transformed_df.select_dtypes(include='number').columns
if len(numeric_cols) < 2:
    transformed_df['_x'] = np.arange(len(transformed_df))
    transformed_df['_y'] = np.random.randn(len(transformed_df))
{_DROP_ROWS_WITH_NUMERIC_NULLS}"""

    def _generate_retry_transformation(
        self, df: Any, initial_info: dict, attempts: list[dict]
    ) -> str:
        """Generate retry transformation based on validation errors."""
        # Get last validation error
        last_validation = [a for a in attempts if a.get("step") == "validate"][-1]

        error_info = last_validation.get("info", {})
        error_msg = error_info.get("error", "")

        # What the validator says of a column by its name goes for any kind of column
        named = [
            c
            for c in df.columns
            if re.search(rf"(?<!\w){re.escape(str(c))}(?!\w)", error_msg)
        ]
        to_convert = named or list(
            df.select_dtypes(exclude=["number", "object", "string", "category"]).columns
        )
        convert_others = _CONVERT_COLUMNS.format(columns=to_convert)
        drop_named_nulls = _DROP_ROWS_WITH_NULLS.format(columns=named) if named else ""

        # Adjust based on error
        if "not numeric" in error_msg.lower():
            return f"""
transformed_df = df.copy()
{_CONVERT_NUMERIC_TEXT_COLUMNS}{convert_others}{_DROP_ROWS_WITH_NUMERIC_NULLS}"""
        elif "too few" in error_msg.lower() or "column" in error_msg.lower():
            return f"""
import numpy as np
transformed_df = df.copy()
# Ensure we have enough numeric columns
numeric_cols = list(transformed_df.select_dtypes(include='number').columns)
while len(numeric_cols) < 2:
    new_col = '_generated_' + str(len(numeric_cols))
    transformed_df[new_col] = np.random.randn(len(transformed_df))
    numeric_cols.append(new_col)
{_DROP_ROWS_WITH_NUMERIC_NULLS}{drop_named_nulls}"""
        else:
            # Generic retry - more aggressive cleaning
            return """
transformed_df = df.copy()
# Drop all non-numeric columns
transformed_df = transformed_df.select_dtypes(include='number')
# Fill nulls with mean
transformed_df = transformed_df.fillna(transformed_df.mean())
"""


def create_preparation_agent(
    target: str = "generic",
    validator: Callable = None,
    llm: str = None,
    max_retries: int = 3,
) -> PreparationAgent:
    """Factory function to create a preparation agent.

    Args:
        target: Target format/purpose
        validator: Custom validator function
        llm: LLM model name or callable
        max_retries: Maximum retry attempts

    Returns:
        Configured PreparationAgent

    Example:
        >>> agent = create_preparation_agent(  # doctest: +SKIP
        ...     target='cosmo-ready',
        ...     validator=cosmo_validator,
        ...     max_retries=5
        ... )
    """
    config = StepConfig(
        llm=llm or "gpt-4", validator=validator, max_retries=max_retries
    )
    return PreparationAgent(config=config, target=target, target_validator=validator)
