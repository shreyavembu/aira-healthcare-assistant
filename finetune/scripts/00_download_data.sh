#!/bin/zsh
# Download the licence-checked datasets into finetune/data/raw (git-ignored).
set -e
cd "${0:A:h}/.."
mkdir -p data/raw && cd data/raw
# MedQuAD — CC BY 4.0 (US NLM/NIH). Source licence: readme.txt in the repository.
curl -L -o medquad.zip https://github.com/abachaa/MedQuAD/archive/refs/heads/master.zip && unzip -q -o medquad.zip
# MTS-Dialog — CC BY 4.0. Source licence: README.md in the repository.
curl -L -o mts.zip https://github.com/abachaa/MTS-Dialog/archive/refs/heads/main.zip && unzip -q -o mts.zip
# MedText — CC BY 4.0 (dataset card).  symptom_to_diagnosis — Apache-2.0 (evaluation only).
../../.venv/bin/hf download BI55/MedText --repo-type dataset --local-dir medtext
../../.venv/bin/hf download gretelai/symptom_to_diagnosis --repo-type dataset --local-dir symptom_to_diagnosis
echo "Datasets downloaded to finetune/data/raw"
