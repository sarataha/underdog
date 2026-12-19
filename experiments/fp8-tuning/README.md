# Tuning FP8 kernels for the MI300X

**Question:** how much of FP8's slowdown in the [larger model experiment](../large-model/) comes from vLLM having no tuned kernel settings for this model on this GPU?

**Setup:** vLLM v0.35 logged "Using default W8A8 Block FP8 kernel config" for five weight shapes of Qwen3.8-27B-FP8. vLLM's tuner (`benchmarks/kernels/benchmark_w8a8_block_fp8.py`) searches 1,280 kernel settings per shape and batch size and writes the fastest as JSON. `tune.patch` points it at this model's five shapes at one GPU, and makes it use the platform's FP8 type: the script hard-codes `float8_e4m3fn`, while the MI300X runs `float8_e4m3fnuz`, and the hard-coded type runs 8 to 12 times slower there. These configs are used by vLLM's default FP8 path. With AMD's recommended `VLLM_ROCM_USE_AITER=1`, vLLM uses AMD's own FP8 kernels instead and these configs do not apply.

## Results

Tuning took 3.1 hours, almost all of it Triton compiling the 1,280 kernel variants. With the five tuned configs mounted, vLLM logged "Using configuration from ..." for every shape. Same chat load as the larger model experiment, output tokens per second:

| Users | BF16 | FP8, default kernels | FP8, tuned kernels |
|---|---|---|---|
| 1 | 63 | 33 | 49 |
| 4 | 198 | 117 | 176 |
| 16 | 627 | 409 | 565 |
| 32 | 1,037 | 711 | 945 |
| 64 | 1,464 | 1,130 | 1,399 |
| 128 | 1,776 | 1,539 | 1,742 |
| 256 | 2,004 | 1,779 | 1,967 |

- Tuning recovered most of FP8's loss: within about 2% of BF16 from 128 users up, with 21 GiB less GPU memory. With few users BF16 is still faster.
- On the [recommended setup](../large-model/) FP8 does better without these configs: 83 tokens/s for one user and 2,461 at 256 users, because it runs AMD's own FP8 kernel. Tuning only matters when vLLM runs on its defaults.
- Banking77 accuracy unchanged: 77.21% tuned against 77.14% untuned.

Raw output and the five tuned configs are in [`results/`](results/).

## Rerun

Free the GPU first: suspend Flux's `flux-system` and `serving` Kustomizations and scale `models/qwen35-4b` to 0.

```sh
sh experiments/fp8-tuning/run.sh              # all batch sizes; several hours, mostly Triton compiles
kubectl -n models logs -f fp8-tune            # tuned JSON lands in /var/lib/fp8-tuning on the node
```

`run.sh` downloads the v0.35.0 tuner, applies `tune.patch` and runs it in a pod. Triton's compile cache is kept on the node, so a restarted run skips finished compiles.

To use the configs, mount a folder holding vLLM's shipped configs plus these five over `vllm/model_executor/layers/quantization/utils/configs` in the vLLM container; the startup log then reads "Using configuration from ..." for each shape.
