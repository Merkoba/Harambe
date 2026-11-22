# Agent Guidelines

## Naming Style

- Do **not** prefix "private" or internal helper functions with a leading underscore (e.g., write `def do_something():`, not `def _do_something():`).
- Avoid leading underscores on module-level helper variables/constants and attributes as well — use normal, descriptive names (except standard Python dunder methods like `__init__` or `__post_init__`).
