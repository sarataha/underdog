#!/usr/bin/env bash
# Prepare a fresh Unsloth Studio MI300X droplet for this project.
# Run once after creating the machine:
#   ssh -F ~/.config/amd-poc/ssh_config underdog 'bash -s' < gpu/bootstrap.sh
set -euo pipefail

# The image publishes the Studio web UI on port 80 and through a Cloudflare
# tunnel. This project uses scripts over SSH only, so close both.
systemctl disable --now unsloth-tunnel.service unsloth-studio.service
ufw --force delete allow 80/tcp || true
ufw --force delete allow 443 || true

# The image also runs an older AMD GPU exporter on the host; the cluster runs
# the current one instead (platform/monitoring/controllers/helm.yaml).
systemctl disable --now amd-metrics-exporter.service gpuagent.service || true

# ROCm paths the Unsloth venv expects, for every login shell.
cat > /etc/profile.d/underdog.sh <<'EOF'
export ROCM_PATH=/opt/rocm/core-7.14
export HIP_PATH=/opt/rocm/core-7.14
export PATH=/opt/rocm/core-7.14/bin:/root/.unsloth/studio/unsloth_studio/bin:$PATH
export LD_LIBRARY_PATH=/opt/rocm/core-7.14/lib
EOF

echo "--- firewall"
ufw status | grep -E "ALLOW|LIMIT"
echo "--- listening on public interfaces"
ss -tln | awk 'NR>1 {print $4}' | grep -v -E '^127\.|^\[::1\]'
echo "--- GPU"
rocm-smi --showproductname | grep -i "card series"
