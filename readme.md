# Suzi

**The flexible processing queue for your terminal.**

![Terminal UI showing a 'Run' in progress](docs/suzi-runs.png?raw=true "Run Route")

## What is Suzi?

Suzi is a terminal-based (TUI) application for building and running data processing pipelines. Define actions, arrange them into pipelines with dependencies, and run them against datasources - all from your terminal.

1. **Define Actions:** Create reusable action templates using plugins (e.g., "Generate German sentences with Claude", "Translate with local Ollama model")
2. **Build Pipelines:** Chain actions together with optional dependencies (e.g., "translate only after generation completes")
3. **Execute & Monitor:** Run pipelines in the background with real-time progress tracking and retry support.

**Current Plugin Ecosystem** (included):
- **Sources:** Anki (via AnkiConnect)
- **Actions:** Claude API, Ollama (local LLMs)

**Example Use Case:** Create a pipeline that generates German example sentences for vocabulary cards using an external LLM provider for accuracy, then generate English translations using a local Ollama model.

## Features

- **Plugin Architecture:** Extensible datasource and action providers, decoupled from core processing logic
- **Pipeline Builder:** Multi-step pipelines with dependency ordering
- **Terminal UI:** Tabbed, themeable, mouse-and-keyboard interface built with Textual
- **File Reference Tracking:** Allows power users to edit Action (json) files directly. Pipelines will always use the latest version of Actions, even when you rename files.
- **Background Processing:** Create and refine actions and pipelines while current Runs process in the background.

![Terminal UI showing the edit route for an Action](docs/suzi-actions.png?raw=true "Action Route")

# Development Setup

After pulling the repo, refer to dev-readme.md for full instructions on how to run.

# Roadmap

Suzi is under active development and the API surface is not stable. Expect significant changes to the plugin system and wholesale renaming of core components. 

The core pipeline execution, plugin system, and UI are functional. Current priorities are expanding the plugin ecosystem and improving run visibility.

Refer to the issue tracker for more information.

# Attributions

- Heavily inspired by Bagels, Posting and Harlequin
- Suzi is built with textual
- It's called Suzi after "Suzi Q" (Susan Quatro) - because it's... a queue processing app :-)

# License

This project is licensed under the GNU Lesser General Public License v3.0 - see the [LICENSE](LICENSE) file for details.
