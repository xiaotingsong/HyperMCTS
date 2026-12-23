# HyperMCTS

HyperMCTS augments Monte Carlo tree search with a task-specific hypergraph. The tree tracks ordered decision histories, while the hypergraph shares feedback across paths that contain the same decisions.

This repository supports Shopping Planning and Travel Planning on [DeepPlanning](https://qwenlm.github.io/Qwen-Agent/en/benchmarks/deepplanning/).

## 1. Install HyperMCTS

Run the commands below from the repository root in a Bash shell. The setup requires Python 3.10 or later, Git, `curl`, `tar` and `unzip`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

## 2. Obtain the DeepPlanning queries

The [Qwen-Agent repository](https://github.com/QwenLM/Qwen-Agent/tree/main/benchmark/deepplanning) contains the query JSON files under `shoppingplanning/data/` and `travelplanning/data/`. Clone it alongside this repository and set `DATA_ROOT` to the directory containing both domains.

```bash
git clone --depth 1 https://github.com/QwenLM/Qwen-Agent.git ../Qwen-Agent
export DATA_ROOT="$PWD/../Qwen-Agent/benchmark/deepplanning"
```

If you already have a DeepPlanning checkout, set `DATA_ROOT` to its `benchmark/deepplanning` directory. HyperMCTS reads the data directly. Installing Qwen-Agent is optional.

## 3. Download and extract the databases

The following commands use the [DeepPlanning v1.1 database archives](https://huggingface.co/datasets/Qwen/DeepPlanning/tree/213876cce679f993a476d01042e13d111c0e3648). Keep the query files and case databases under the same data root.

```bash
DB_URL="https://huggingface.co/datasets/Qwen/DeepPlanning/resolve/213876cce679f993a476d01042e13d111c0e3648"
ARCHIVES="$DATA_ROOT/archives"
mkdir -p "$ARCHIVES" "$DATA_ROOT/travelplanning/database"
```

### Shopping Planning

Extract each archive into `shoppingplanning/`. Each archive contains its own `database_levelN` directory.

```bash
for level in 1 2 3
do
  file="database_level${level}.tar.gz"
  curl -fL "$DB_URL/$file" -o "$ARCHIVES/$file" &&
    tar -xzf "$ARCHIVES/$file" -C "$DATA_ROOT/shoppingplanning"
done
```

### Travel Planning

Extract both language archives into `travelplanning/database/`.

```bash
for lang in en zh
do
  file="database_${lang}.zip"
  curl -fL "$DB_URL/$file" -o "$ARCHIVES/$file" &&
    unzip -q "$ARCHIVES/$file" -d "$DATA_ROOT/travelplanning/database"
done
```

## 4. Verify the data layout

| Split | Query file relative to `DATA_ROOT` | Case directory relative to `DATA_ROOT` |
| --- | --- | --- |
| Shopping level 1 | `shoppingplanning/data/level_1_query_meta.json` | `shoppingplanning/database_level1/case_1/` |
| Travel English | `travelplanning/data/travelplanning_query_en.json` | `travelplanning/database/database_en/id_0/` |

The same naming convention applies to Shopping levels 2 and 3 and Chinese Travel (`zh`). Shopping cases contain `products.jsonl`, `user_info.json` and `validation_cases.json`. Travel cases contain CSV tables for transport, hotels, attractions, restaurants, locations and road distances.

Check all five splits before running inference. These commands check file presence without calling a model.

```bash
for level in 1 2 3
do
  hypermcts shopping --data-root "$DATA_ROOT" --level "$level" --all --evaluate --check-data
done
for lang in en zh
do
  hypermcts travel --data-root "$DATA_ROOT" --language "$lang" --all --check-data
done
```

## 5. Configure the models

Use a Chat Completions endpoint with function calling. Copy [the configuration template](.env.example) and edit the local `.env` file.

```bash
cp .env.example .env
```

| Variable | Value |
| --- | --- |
| `HYPERMCTS_BASE_URL` | API base URL including the version path. The client appends `/chat/completions`. |
| `HYPERMCTS_MODEL` | Planning model name. |
| `HYPERMCTS_API_KEY` | API key. Leave empty if the endpoint requires no authentication. |
| `HYPERMCTS_JUDGE_MODEL` | Model for Shopping evaluation and Travel plan conversion on the same endpoint. Defaults to the planning model. |

Load the edited file into the current shell.

```bash
set -a
source .env
set +a
```

## 6. Run inference and evaluation

The following commands run complete splits. Each invocation writes predictions and per-case metrics to a new JSONL file and prints aggregate metrics to standard error. Use a different output path for each run.

### Shopping Planning

```bash
for level in 1 2 3
do
  hypermcts shopping --data-root "$DATA_ROOT" --level "$level" \
    --iterations 5 --branches 3 --lambda-hyper 0.5 --all --evaluate \
    --output "outputs/shopping_level${level}.jsonl"
done
```

### Travel Planning

```bash
for lang in en zh
do
  hypermcts travel --data-root "$DATA_ROOT" --language "$lang" \
    --iterations 5 --branches 3 --lambda-hyper 0.3 --all --evaluate \
    --output "outputs/travel_${lang}.jsonl"
done
```

Use `--sample-id ID` or `--limit N` in place of `--all` to select a subset. The runner defaults to the first case. Set `--workers` to process independent cases concurrently. Run `hypermcts shopping --help` or `hypermcts travel --help` for all search options.

## Evaluation

- **Shopping** uses an LLM judge during search. Final evaluation compares product IDs and coupon quantities against the reference. The match score pools matched and expected counts across cases. A case passes when every expected item matches.
- **Travel** converts the itinerary to JSON and checks it against the case databases and constraints. The composite score averages the commonsense and personalized scores. A case passes when both equal one. Final evaluation performs a fresh conversion, so its score can differ from the search reward.

## Implementation scope

This release uses the hypergraph during HyperUCT selection. Expansion and rollout receive only the task state. The earlier Shopping implementation also used hypergraph-derived prompt hints and rollout branch scores. This release omits both, backs up the full selected path and retains feedback after hyperedge merges. Travel uses adapted prompts and database tools. These differences can affect trajectories and scores when comparing with earlier experiments.
