#!/bin/sh
# M2 and M4 both want most of the machine, so run M2 only once M4 is done. M2 checkpoints per
# fit, so stopping it at any point keeps the fits it has already finished.
cd "$(dirname "$0")/.." || exit 1
while pgrep -f "m4_bkmr.R" > /dev/null; do sleep 120; done
exec Rscript r/m2_wqs.R
