#!/bin/bash
# Two models: the smart 4B for writing, explaining, code and files, and the fast 2B for quick questions and the
# background jobs (titles, practice, self-training). Pi AI picks one for every answer, and shows which (🧠 4B or ⚡ 2B).
#
#   bash setup-two-models.sh
#
# Needs a Pi 5 with 8 GB or more (the two use about 4.5 GB together). Downloads about 3.8 GB the first time.
# To go back to one model:  sudo systemctl disable --now llamafast
set -e
cd "$(dirname "$0")"
MEM_GB=$(awk '/MemTotal/ {print int($2/1048576)}' /proc/meminfo)
if [ "$MEM_GB" -lt 7 ]; then
  echo "Two models need a Pi with 8 GB or more (this one has about $MEM_GB GB). Use one model: bash setup-llamacpp.sh 2b"
  exit 1
fi
echo "════════ The smart model: 4B, on port 8099 ════════"
bash setup-llamacpp.sh 4b
echo
echo "════════ The fast model: 2B, on port 8098 ════════"
PORT=8098 SERVICE=llamafast bash setup-llamacpp.sh 2b
echo
sudo systemctl restart selflearning
echo "Done! Pi AI now uses 🧠 the 4B for writing and explaining, and ⚡ the 2B for quick questions."
echo "Each answer shows which one wrote it, next to how long it took."
