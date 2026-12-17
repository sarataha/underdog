#!/usr/bin/env bash
# Install the GitOps tools on the GPU machine: Flux CLI, SOPS and age.
#   ssh -F ~/.config/amd-poc/ssh_config underdog 'bash -s' < gpu/tools.sh
set -euo pipefail

FLUX_VERSION=2.10.2
SOPS_VERSION=3.13.3
AGE_VERSION=1.4.0

tmp=$(mktemp -d)
cd "$tmp"

base=https://github.com/fluxcd/flux2/releases/download/v${FLUX_VERSION}
curl -sfLO "$base/flux_${FLUX_VERSION}_linux_amd64.tar.gz"
curl -sfLO "$base/flux_${FLUX_VERSION}_checksums.txt"
grep " flux_${FLUX_VERSION}_linux_amd64.tar.gz$" "flux_${FLUX_VERSION}_checksums.txt" | sha256sum -c -
tar xzf "flux_${FLUX_VERSION}_linux_amd64.tar.gz" -C /usr/local/bin flux

base=https://github.com/getsops/sops/releases/download/v${SOPS_VERSION}
curl -sfLO "$base/sops-v${SOPS_VERSION}.linux.amd64"
curl -sfLO "$base/sops-v${SOPS_VERSION}.checksums.txt"
grep " sops-v${SOPS_VERSION}.linux.amd64$" "sops-v${SOPS_VERSION}.checksums.txt" | sha256sum -c -
install -m 0755 "sops-v${SOPS_VERSION}.linux.amd64" /usr/local/bin/sops

# age publishes no checksum file; it is fetched over HTTPS from the release.
curl -sfLO "https://github.com/FiloSottile/age/releases/download/v${AGE_VERSION}/age-v${AGE_VERSION}-linux-amd64.tar.gz"
tar xzf "age-v${AGE_VERSION}-linux-amd64.tar.gz" --strip-components=1 -C /usr/local/bin age/age age/age-keygen

rm -rf "$tmp"
flux version --client
sops --version | head -1
age --version
