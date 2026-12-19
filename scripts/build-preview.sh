#!/bin/sh
set -eu
esbuild frontend/preview.tsx --bundle --external:livekit-client --outdir=runtime/preview --jsx=automatic --minify --define:process.env.NODE_ENV='"production"'
