#!/usr/bin/env bash
# Install single-node Kubernetes (k3s) on the GPU machine. Safe to re-run.
#   ssh -F ~/.config/amd-poc/ssh_config underdog 'bash -s' < gpu/k3s.sh
set -euo pipefail

K3S_VERSION=v1.37.4+k3s1

# Pods and services talk to the host; the API (6443) stays closed and is
# reached through an SSH tunnel.
ufw allow from 10.42.0.0/16 to any comment "k3s pods"
ufw allow from 10.43.0.0/16 to any comment "k3s services"

if ! k3s --version 2>/dev/null | grep -q "${K3S_VERSION}"; then
  curl -sfL https://get.k3s.io -o /root/k3s-install.sh
  INSTALL_K3S_VERSION="${K3S_VERSION}" sh /root/k3s-install.sh --disable traefik --node-name underdog
fi

until k3s kubectl get node 2>/dev/null | grep -q " Ready"; do sleep 3; done
k3s kubectl get node -o wide
