#!/bin/sh
# Downloads Google's Full pose model (9.4 MB, Apache 2.0) and checks it is the tested file.
set -eu
cd "$(dirname "$0")/.."
mkdir -p assets/models
curl -sSfo assets/models/pose_landmarker_full.task \
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task
echo "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad  assets/models/pose_landmarker_full.task" | shasum -a 256 -c
