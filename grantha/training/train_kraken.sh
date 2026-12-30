#!/usr/bin/env bash
# Two stages: everything, then the real print only. GPU=n picks the card.
set -euo pipefail
cd "$(dirname "$0")"; export CUDA_VISIBLE_DEVICES="${GPU:-0}"
cat real.lst real.lst real.lst bala.lst joined.lst synth.lst > stage1.lst
cat real.lst real.lst bala.lst > stage2.lst
best(){ ls "$1"/*.ckpt | sed -E 's/.*-([0-9.]+)\.ckpt$/\1 &/' | sort -rn | head -1 | cut -d' ' -f2; }
ketos -d cuda:0 --workers 8 train -i base.mlmodel --resize union -f path -t stage1.lst -e val.lst -r 0.0005 -B 32 --augment -q early --lag 6 -N 40 -o stage1
ketos convert -o stage1.safetensors "$(best stage1)"
ketos -d cuda:0 --workers 8 train -i stage1.safetensors --resize union -f path -t stage2.lst -e val.lst -r 0.0001 -B 16 --augment -q early --lag 8 -N 40 -o stage2
ketos convert -o stage2.safetensors "$(best stage2)"
grep /g test.lst > test-g.lst; grep /v test.lst > test-v.lst
for m in stage1 stage2; do for t in test-g test-v bala-test; do
  echo "== $m $t"; ketos -d cuda:0 --workers 8 test -m $m.safetensors -f path -e $t.lst | tee "$m-$t.txt" | grep -E "Characters$|Errors$|Character Accuracy$"; done; done
