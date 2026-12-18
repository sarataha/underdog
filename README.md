# underdog

A self-hosted AI platform on one AMD MI300X: a small open model, fine-tuned for one job, served behind a gateway with a frontier model as fallback, deployed only from signed artifacts.

**Job:** sort online-banking customer messages into 77 intents ([Banking77](https://huggingface.co/datasets/PolyAI/banking77)).

## Results

Full test split, 3,080 messages, 8 requests at a time.

| Model | Accuracy | Cost / 1k requests | Latency p50 / p95 |
|---|---|---|---|
| Claude Sonnet 5.5, zero-shot | 84.71% | $2.11 | 0.88 s / 2.88 s |
| Qwen3.5-4B + LoRA, through the gateway | **93.83%** | **$0.023** | **0.33 s / 0.39 s** |

- Self-hosted cost is GPU time at $1.99/hour. At full load it drops to about $0.002 per 1k (see Capacity).
- A dedicated GPU bills even when idle: below about 950 requests per hour, the API is cheaper.
- Inside the cluster the gateway adds 5 to 10 ms per request.
- Published reference: fine-tuned BERT 93.66%.
- Trained on Claude's labels instead of human ones ($3.33 with the Batch API), the same model scores 84.81%: it matches Claude, mistakes included. Human labels are worth 9 points.

## Capacity

Load test from inside the cluster with `vllm bench serve`, every test message (`experiments/loadtest/`). The vLLM row needed four load generators in parallel; one could not saturate it.

| Path | Peak requests/s | p95 at peak | GPU cost / 1k at peak |
|---|---|---|---|
| vLLM direct | ~600 | 4 s | $0.0009 |
| Gateway, 1 pod | 44 | 0.37 s | $0.013 |
| Gateway, 4 pods | ~157 | 1.6 s | $0.0035 |
| Gateway, 8 pods | ~255 | 1.2 s | $0.0022 |

- One LiteLLM worker is CPU-bound at about 44 requests/s, so the gateway saturates before the GPU. Pods run one worker each and scale on CPU, 2 to 12.
- Pods share rate limits and key budgets through Redis, and each is capped at 1 CPU, which cost no throughput.
- vLLM's scheduler runs on one CPU core, which is full at ~600 requests/s while the GPU waits. The LoRA adapter costs about 24% of that; splitting the GPU into slices for more engines is not possible on this cloud VM.

## Architecture

```mermaid
flowchart LR
  app[App] -->|API key| gw[LiteLLM gateway<br/>keys, budgets, spend]
  gw --> vllm[vLLM<br/>Qwen3.5-4B + banking77 LoRA<br/>MI300X]
  gw -.->|if the GPU model fails| claude[Claude Sonnet 5.5]
  gw --- pg[(Postgres)]
  gw --- redis[(Redis)]
  prom[Prometheus] --> graf[Grafana]
  prom -.-> vllm & gw & gpu[AMD GPU exporter]
```

```mermaid
flowchart LR
  push[Push to main] --> ci[CI: tests, Trivy, Semgrep,<br/>SBOM, policy tests]
  ci --> oci[platform/ as OCI artifact<br/>on ghcr.io, signed keyless]
  oci --> flux[Flux: verifies the signature,<br/>then applies]
  flux --> k8s[k3s cluster]
  kyv[Kyverno] -->|admission rules| k8s
```

| Layer | What runs | Notes |
|---|---|---|
| Cluster | k3s v1.37, AMD GPU device plugin | Only SSH is open; the Kubernetes API is reached through an SSH tunnel |
| Serving | vLLM v0.35, one base model with task adapters loaded as LoRA modules | Adapters arrive as signed images mounted read-only (image volumes). They cost about 16% throughput against a merged model and let one GPU serve many tasks. Only the gateway and Prometheus can reach vLLM (NetworkPolicy). |
| Gateway | LiteLLM v1.114 with Postgres and Redis, 2 to 12 pods | Per-app keys limited to named models and a budget; each request names a fallback model with its own prompt. Pods scale on CPU and share limits through Redis. |
| Monitoring | kube-prometheus-stack, AMD device-metrics-exporter | One dashboard: traffic, latency, cost per 1k requests, GPU activity, memory and power |
| Delivery | Flux v2.10 | Helm charts run as HelmReleases with automatic rollback; secrets are encrypted in git with SOPS and age |
| Policy | Kyverno v1.20 | No privileged pods (one documented exception), fixed image tags, requests and limits; Flux images and adapter images must carry the right signature |

## Supply chain

- Every push runs Trivy (vulnerabilities, secrets, misconfigurations), Semgrep and Syft from images pinned by digest. Results go to GitHub code scanning; the SPDX SBOM is kept as a build artifact.
- On `main`, CI pushes `platform/` to ghcr.io and signs it with Cosign using the workflow's OIDC identity: no signing key exists.
- Flux deploys the artifact only if the signature belongs to this repository's `ci` workflow on `main`.
- Adapters are built from a release whose files must match the hashes in `adapters/<name>/SHA256SUMS`, then signed by the `adapter` workflow. Kyverno rejects any adapter image without that signature.
- Actions are pinned to commit SHAs. The Flux deploy key is read-only.

## Run

```sh
make help       # list targets
make check      # what CI runs: lint, tests, policy tests, security scans
uv run python -m underdog.data    # download Banking77, verify SHA-256
uv run python -m underdog.score --model anthropic/claude-sonnet-5-5   # needs ANTHROPIC_API_KEY
```

Classify one message through the gateway:

```sh
UNDERDOG_API_KEY=... uv run python -m underdog.classify "my card has not arrived"
```

## Rebuild the cluster

1. Create a 1x MI300X droplet with the Unsloth Studio image on AMD Developer Cloud.
2. Prepare it, install Kubernetes and the GitOps tools:
   ```sh
   ssh gpu 'bash -s' < gpu/bootstrap.sh
   ssh gpu 'bash -s' < gpu/k3s.sh
   ssh gpu 'bash -s' < gpu/tools.sh
   ```
3. Create the two secrets that never go into git: the age key in `flux-system/sops-age` and the Anthropic key in `gateway/anthropic`.
4. Add a read-only deploy key to the repository, then bootstrap Flux: `flux bootstrap git --url=ssh://git@github.com/sarataha/underdog --branch=main --path=clusters/underdog --private-key-file=<deploy key>`

Flux then installs everything else from the signed artifact, including the adapter.

## Train

On the GPU machine (Unsloth): LoRA rank 16 on all linear layers, 3 epochs, batch 32, learning rate 2e-4, bf16. Takes 4.5 minutes.

```sh
python gpu/train.py --epochs 3 --out outputs/run
```

To train on Claude's labels instead: `uv run python -m underdog.distill submit`, then `collect` once the batch ends, then add `--labels results/distill/train-claude.jsonl`.

To ship a new adapter: commit its hashes to `adapters/<name>/SHA256SUMS`, publish a release tagged `adapter-<name>-v<n>` with `adapter_config.json` and `adapter_model.safetensors`, then pin the signed image's digest in `platform/serving/`.

## Limits

- One node and one GPU: a model rollout takes the model down for 3 to 4 minutes; the gateway falls back to Claude meanwhile.
- vLLM runs as root with a writable filesystem, because it compiles GPU kernels at runtime.
- Qwen4 is the newest model family, but the latest stable vLLM (v0.35) cannot serve it yet.
- The GPU machine is created by hand until the cloud account can issue API tokens for Terraform.

## Layout

```
underdog/     data download, scoring, gateway client
gpu/          machine setup, training, adapter merge
adapters/     adapter image definition and expected hashes
platform/     everything Flux deploys: gpu, serving, gateway, monitoring, policy
clusters/     Flux entry point for the cluster
tests/        unit tests and Kyverno policy tests
experiments/  measurements run by hand, such as the load test
```

## Licence

Code: MIT. Data: Banking77 by PolyAI, CC BY 4.0.
