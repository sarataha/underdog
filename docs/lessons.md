# Lessons

What running this platform taught, with the reason behind each. Results live in [`experiments/`](../experiments/).

## Serving

- **The gateway saturates long before the GPU.** vLLM handled ~600 requests a second; one LiteLLM pod handled 44, because it runs one Python worker that fills one CPU core.
- **vLLM's scheduler runs on one CPU core.** With very short requests it saturates while the GPU waits. More API server processes and async scheduling did not help; only more engines would.
- **Scale model servers on queued requests, not CPU.** CPU says nothing about a full GPU queue; vLLM's `num_requests_waiting` does.
- **A LoRA adapter costs throughput.** About 24% here against the base model, in exchange for serving many tasks from one GPU.

## Gateway

- **One worker per pod, scale with pods.** LiteLLM's own Kubernetes advice. A 1-CPU limit per pod cost no throughput and keeps the gateway off the cores vLLM needs.
- **Without Redis, LiteLLM budgets lag across pods.** Spend still syncs through Postgres, but about 20 seconds late, so a key can overspend in that window.

## FP8 and kernels

- **FP8 speed depends on the kernel path, not the format.** On vLLM's defaults FP8 was slower than BF16 at every load, through a generic kernel with no tuned settings for this model on this GPU. On the recipe's settings it ran AMD's own FP8 kernel and was the fastest at every load, with the same accuracy and 21 GiB less memory.
- **The MI300X uses a different FP8 format.** It runs `float8_e4m3fnuz`; most code assumes `float8_e4m3fn`. vLLM's block-FP8 tuner hard-codes the latter, so on the MI300X it times a path 8 to 12 times slower than the one serving uses.
- **Triton compiles once per kind of input.** Tuning spends most of its time compiling 1,280 kernel variants: about 25 minutes each for batch size 1 and 2, then 2 seconds each for 4 and 8, which reuse batch size 2's kernels. Keep the compile cache on disk so a restart skips it.
- **A shape that divides by 16 recompiles everything.** Triton builds a separate kernel when an integer argument is a multiple of 16. K=6144 gives 48 blocks of 128, a multiple of 16, so that shape recompiled all 1,280 variants while K=5120 (40 blocks) and K=17408 (136 blocks) shared one build.
- **GPU partitioning needs the host.** Splitting the MI300X into slices is set by the cloud provider; inside the VM the setting is read-only.

## Models and data

- **A small model trained for one job beats a large general one on it.** The fine-tuned 4B model scored 93.8%, Claude 84.7%, a 27B model zero-shot 77.1%.
- **A model trained on another model's answers learns its mistakes too.** Trained on Claude's labels, the 4B model matched Claude, not the humans.
- **Break-even against the API was ~950 requests an hour.** Below that the idle GPU cost more than paying Claude per call.
- **Batch API plus prompt caching cut labelling cost.** 10,003 labels cost $3.33 against an estimated $10.
