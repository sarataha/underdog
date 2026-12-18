# A LoRA adapter as an OCI image, mounted into vLLM as a read-only image volume.
FROM scratch
COPY adapter_config.json adapter_model.safetensors /
USER 65532:65532
