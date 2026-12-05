#!/usr/bin/env bash
# One-time host setup for Ubuntu 24.04 on EC2. Safe to re-run.
set -euo pipefail
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh   # installs engine + compose plugin + buildx
fi
if ! command -v make >/dev/null; then
  sudo apt-get update -y && sudo apt-get install -y make git python3
fi
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
echo "Log out and back in, then: git clone https://github.com/tmarhguy/cis1912-final.git roofline && cd roofline && make setup"
