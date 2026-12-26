# About this build

This documentation was built on **2026-12-26 03:29 UTC** from commit 2fdbfc1 on branch main, for **aw 0.1.16** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 2fdbfc1bae8595368c7431f95230838b36bfe2ad |
| Branch              | main                                     |
| Tags at this commit | 0.1.16                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/aw             |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/aw                                                                     |
| Run          | 51890230041                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 155427876b7d10d4de71ad01bafbde088fc8b9c6 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                           |
|---------------|---------------------------|
| theme         | auto (Sphinx theme furo)  |
| accent        | #4e6200                   |
| api_generator | autosummary               |
| ignore        | tests/, scrap/, examples/ |
| agent_outputs | true                      |
| aggregates    | md                        |
| ai_artifacts  | true                      |

## Package on PyPI

Latest release: 0.1.16, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/aw && cd aw
git checkout 2fdbfc1bae8595368c7431f95230838b36bfe2ad
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
