# Provider Configuration

## NorthDipper

ADNovelFactory currently supports multiple NorthDipper channels. Each channel can use a different Keychain Service and model allow-list so roles can select `provider::model` independently.

NorthDipper is a third-party service. This repository is not affiliated with or endorsed by it. Model names, availability, prices, limits, and privacy terms may change independently of this codebase.

## Local MLX

Install a local server environment:

```bash
uv venv ~/.mlx-env --python 3.12
source ~/.mlx-env/bin/activate
uv pip install mlx mlx-lm
```

Start a model:

```bash
MLX_MODEL=/absolute/path/to/model scripts/mlx_server.sh start
```

Optional variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `MLX_BIN` | `~/.mlx-env/bin/mlx_lm.server` | Server executable |
| `MLX_MODEL` | none | Required model directory |
| `MLX_HOST` | `127.0.0.1` | Bind address |
| `MLX_PORT` | `8080` | OpenAI-compatible port |

The app resolves the loaded model ID from `/v1/models` when its configured model is `local`.

## Regression provider

`regression::local-regression` is a deterministic test provider. It validates orchestration and persistence contracts only; it does not represent literary quality and is hidden from normal production configuration.

## Cost estimates

Displayed costs are estimates based on local model-price tables and returned token usage. Always treat the provider invoice as authoritative.
