#!/usr/bin/env bash
# Downloads the Davidson et al. (2017) labelled tweets (MIT licence) to data/.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p data
curl -fsSL -o data/davidson_labeled_data.csv \
  https://raw.githubusercontent.com/t-davidson/hate-speech-and-offensive-language/master/data/labeled_data.csv
echo "saved data/davidson_labeled_data.csv ($(wc -l < data/davidson_labeled_data.csv) lines)"
