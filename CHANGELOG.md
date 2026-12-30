# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-29

### Added
- GitHub Action that runs the gate and keeps one comment with the verdict on the pull request.
- Benchmark of the same agent in LangChain, OpenAI Agents SDK, Pydantic AI and smolagents.
- Release workflow.

## [0.1.0] - 2026-12-19

### Added
- Cases with checks on tool calls, arguments, order and answers.
- Exact statistical comparison with three outcomes: pass, regression, inconclusive.
- Rules that must never be broken, whatever the statistics say.
- Import of OpenTelemetry GenAI spans.
- Simulation of false alarms and missed regressions, and a live example on a local model.
- Test suite and GitHub Actions CI.
