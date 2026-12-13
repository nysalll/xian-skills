<h1 align="center">
  <img src="docs/assets/xian-skills.svg" width="100%" alt="xian-skills · Agent Skills + Python CLI">
</h1>

<p align="center"><strong>A local research toolkit for 一念逍遥</strong> · Explore game data, trace Lua logic and compare builds.</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="Status: Alpha" src="https://img.shields.io/badge/status-alpha-C68A37?style=flat-square"></a>
  <a href="pyproject.toml"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square"></a>
  <a href="docs/first-run.md"><img alt="Windows 10 / 11" src="https://img.shields.io/badge/Windows-10%20%2F%2011-246B89?style=flat-square"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-16796F?style=flat-square"></a>
</p>

<p align="center">
  <a href="README.md">中文说明</a> · <a href="#quick-start">Quick start</a> · <a href="#examples">Examples</a> · <a href="docs/cli.md">CLI</a> · <a href="docs/architecture.md">Architecture</a> · <a href="CONTRIBUTING.md">Contributing</a>
</p>

**xian-skills** pairs [Agent Skills](skills/) that guide an assistant through game mechanics research with a [Python CLI](src/xian_skills/) that processes local data. Run `xian` independently and use `--json` to feed the results into your own scripts.

| Area | What to investigate | Source |
| --- | --- | --- |
| Snapshots | Compare configuration records and Lua conditions across builds and channels. | [client](src/xian_skills/client/) · [updates](src/xian_skills/updates/) |
| Game logic | Trace a display name to a record ID, references and candidate reader functions. | [lua](src/xian_skills/lua/) · [query](src/xian_skills/query/) |
| Progression | Compare training milestones, prerequisites and material costs. | [research](src/xian_skills/research/) |
| Events | Inspect reward groups, pool selection and reset conditions. | [events](src/xian_skills/events/) |

## Quick start

Use Windows 10/11, Python 3.10+ and Git. Replace `cursor` with your [client ID](docs/platforms.md) if needed.

```powershell
git clone https://github.com/nysalll/xian-skills.git
cd xian-skills
powershell -NoProfile -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform cursor
.\.venv\Scripts\xian.exe status --no-device
```

The installer adds skills to the project by default. Start a new chat in the repository and point the assistant to your local exports or snapshots. Client packages and data tables are not included. See [first run](docs/first-run.md) for data preparation. Most linked guides are in Chinese.

## Examples

### Why does 灵画点睛 show a red dot if I can't activate it?

![Notification flag common_bodydraw_new, activation function switch_bodydraw_common and one required 琳琅仙玉](docs/assets/bodydraw-checks.webp)

In test build `1.0.26120301`, the dot appeared for an unseen prompt if you owned a permanent, non-default 灵画. Only the confirmation dialog checked for one 琳琅仙玉.

<details>
<summary>Compare the two checks</summary>

```mermaid
flowchart LR
    A["Notification"] --> B["Own a permanent, non-default 灵画"] --> C["Hint unseen"] --> D["Show dot"]
    E["Confirmation"] --> F["Select an eligible 灵画"] --> G{"Have 1 琳琅仙玉?"}
    G -->|Yes| H["Submit request"]
    G -->|No| I["Show item sources"]
```

Compare the `common_bodydraw_new` flag with `switch_bodydraw_common`. A table diff alone would miss changes to either check.

</details>

### Is the next training level worth it?

![大日沉渊 training: 12 manuals for +1.12 at level 10, then 24 for +0.12 at level 11](docs/assets/training-gains.webp)

In official build `1.0.26090901`, level 10 replaced the previous node bonus; level 11 kept it. The second step cost twice as many manuals for a much smaller multiplier increase.

<details>
<summary>Reproduce the calculation and check prerequisites</summary>

With matching exports in `.\tables`, compare two steps for 大日沉渊:

```powershell
.\.venv\Scripts\xian.exe research training --tables .\tables --skill-id 5134 --from-level 9 --to-level 11
```

| Training | Required skill level | Manuals | Multiplier bonus | Gain |
| --- | ---: | ---: | ---: | ---: |
| 9 → 10 | 50 | 12 | 2.08 → 3.20 | **+1.12** |
| 10 → 11 | 55 | 24 | 3.20 → 3.32 | **+0.12** |

Check the reader in your build before applying these results. The multiplier alone does not predict combat damage.

</details>

[Implementation](src/xian_skills/research/training.py) · [Regression cases](tests/test_research_evidence.py) · [More questions](examples/questions.md)

## Contributing

Edit the [source skills](skills/) rather than installed copies. For new calculations, add the implementation to the [Python package](src/xian_skills/), register the [CLI command](src/xian_skills/cli/main.py) and cover edge cases with [synthetic tests](tests/). See the [contribution guide](CONTRIBUTING.md) and [test instructions](docs/testing.md).

> [!NOTE]
> Use only data you have permission to access. Processing is local, but your AI host may relay prompts and terminal output to a model provider. Do not share account details, raw records or client files. See [privacy](docs/privacy.md).

[Report an issue](https://github.com/nysalll/xian-skills/issues/new/choose) · [Troubleshooting](docs/troubleshooting.md) · [Changelog](CHANGELOG.md) · [Code: MIT](LICENSE) · [Game artwork and third-party notices](docs/licenses.md)
