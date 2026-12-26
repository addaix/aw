# aw.tools

Tools for executing code and other agent actions.

Runs code in this process by default; a backend that isolates it (a container, a
service) is passed as an `executor`.

### Functions

| [`create_dspy_executor`](#aw.tools.create_dspy_executor)()      | Create an executor using DSPy's code execution (if available).       |
|------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`create_langchain_executor`](#aw.tools.create_langchain_executor)() | Create an executor using LangChain's CodeInterpreter (if available). |

### Classes

| [`CodeInterpreterTool`](#aw.tools.CodeInterpreterTool)([allowed_modules, ...])    | Tool for executing Python code, by default with exec() in this process.   |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`ExecutionResult`](#aw.tools.ExecutionResult)(success[, output, error, ...]) | Result of code execution.                                                 |
| [`SafeCodeInterpreter`](#aw.tools.SafeCodeInterpreter)(\*\*kwargs)                | Code interpreter that refuses to import a few modules, against mistakes.  |

### *class* aw.tools.CodeInterpreterTool(allowed_modules=None, global_context=None, executor=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Tool for executing Python code, by default with exec() in this process.

The default gives the code a short list of builtins and some modules that are already
imported. That is a convenience, not isolation: the code can import what this process
can, and act with its rights. For code you do not trust, pass an `executor` that
runs it elsewhere.

### Example

```pycon
>>> tool = CodeInterpreterTool()
>>> result = tool("x = 5; y = x * 2; print(y)")
>>> result.success
True
>>> result.output.strip()
'10'
```

### *class* aw.tools.ExecutionResult(success, output='', error='', traceback_str='', result=None, locals_dict=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of code execution.

#### success

Whether execution succeeded without exceptions

#### output

Standard output captured during execution

#### error

Error message if execution failed

#### traceback

Full traceback if execution failed

#### result

The return value or final expression value

#### locals

Local variables after execution

### *class* aw.tools.SafeCodeInterpreter(\*\*kwargs)

Bases: [`CodeInterpreterTool`](#aw.tools.CodeInterpreterTool)

Code interpreter that refuses to import a few modules, against mistakes.

An import of `os`, `sys`, `subprocess`, `socket` or `urllib` in the code
fails, and so does the little that compiled functions import on its behalf (some
unpickling, numpy’s `tofile`). Beyond the short list of builtins, which has no
`open`, that is all it refuses: other modules are imported, and they can read files
or reach the network. It is not a sandbox. For code you do not trust, pass an
`executor` that runs it elsewhere (with an `executor`, what is refused is up to
that executor).

```pycon
>>> interpreter = SafeCodeInterpreter()
>>> interpreter("import math; print(math.floor(2.5))").output.strip()
'2'
>>> interpreter("import subprocess").error
"SafeCodeInterpreter does not import 'subprocess'"
```

### aw.tools.create_dspy_executor()

Create an executor using DSPy’s code execution (if available).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)], [`ExecutionResult`](#aw.tools.ExecutionResult)]
* **Returns:**
  Executor function compatible with CodeInterpreterTool

### aw.tools.create_langchain_executor()

Create an executor using LangChain’s CodeInterpreter (if available).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)], [`ExecutionResult`](#aw.tools.ExecutionResult)]
* **Returns:**
  Executor function compatible with CodeInterpreterTool

### Example

```pycon
>>> try:
...     executor = create_langchain_executor()
...     tool = CodeInterpreterTool(executor=executor)
... except ImportError:
...     # LangChain not available - use default
...     tool = CodeInterpreterTool()
```
