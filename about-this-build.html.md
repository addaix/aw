# About this build

This documentation was built on **2026-12-23 18:04 UTC** from commit 6206789 on branch main, for **aw 0.1.15** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 6206789636d22b6a108091235a03804c4f1c25a2 |
| Branch              | main                                     |
| Tags at this commit | 0.1.15                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/aw             |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/aw                                                                     |
| Run          | 51401371238                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | d01211fad9e1bd4ba4c10d65ca0b6a2b5e1ea2b6 (in the history of the built commit) |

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

Latest release: 0.1.15, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/aw && cd aw
git checkout 6206789636d22b6a108091235a03804c4f1c25a2
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
