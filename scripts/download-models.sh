#!/usr/bin/env bash
set -euo pipefail

echo "=== Downloading AI models for remixX ==="

# Create models directory
mkdir -p models

# Demucs htdemucs_ft (stem separation)
echo ">> Downloading Demucs htdemucs_ft model..."
python -c "
from demucs.pretrained import get_model
model = get_model('htdemucs_ft')
print('Demucs htdemucs_ft downloaded successfully')
"

# MusicGen (audio generation) - small model for dev
echo ">> Downloading MusicGen small model..."
python -c "
from audiocraft.models import MusicGen
model = MusicGen.get_pretrained('facebook/musicgen-small')
print('MusicGen small downloaded successfully')
"

echo "=== All models downloaded ==="
