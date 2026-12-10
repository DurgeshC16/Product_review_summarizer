# Contributing

- Use a dedicated branch and keep acquisition, serving and research artifacts separate.
- Run the API suite with `python -m pytest -q`. Use the browser commands in [operations](docs/OPERATIONS.md) for UI changes.
- Treat downloaded data, reviewer metadata, model weights and local configuration as private. Commit public code, reproducibility instructions and permitted aggregate outputs.
- Report observed inputs, model versions, splits, task scope and failures when updating experiment results.
- Preserve source locators and unknown fields when adding an adapter. A collection failure must produce an availability state.
