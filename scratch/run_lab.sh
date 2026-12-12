#!/usr/bin/env bash
# Chạy các bước "có bằng chứng" của lab theo từng phase, có trace Langfuse, log lưu vào submission/evidence/.
# Dùng: bash scratch/run_lab.sh <phase>
#   cp1     CP1: trace agent Google ADK (cần GOOGLE_API_KEY)
#   cp2     init v1 + baseline eval            -> commit registry.json + report, push main
#   cp3     2 lần gate (INCONCLUSIVE + scratch)
#   cp4     ci v2, release PAUSED rồi PROMOTED -> (sau khi PR v2 xanh) commit + merge
#   cp5a    make-fault + diff + ci v3          -> mở PR v3 (phải đỏ, không merge)
#   cp5b    BLOCKED -> OVERRIDE -> quan sát production -> ROLLBACK về v2
#   bonus   drift + eval peak
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
EV=submission/evidence
mkdir -p "$EV"
INC=${INC:-INC-2611}

log() { # log <file> <lệnh...>: in ra màn hình và lưu log; giữ exit code của lệnh
  local out="$EV/$1"; shift
  { echo "\$ python $*"; echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ)"; } | tee -a "$out"
  set +e; "$PY" "$@" 2>&1 | tee -a "$out"; local rc=${PIPESTATUS[0]}; set -e
  echo "# exit=$rc" | tee -a "$out"; echo | tee -a "$out"
  return 0
}

case "${1:-}" in
  cp1)
    log cp1-adk-run.txt src/part1_adk_tracing.py ;;
  cp2)
    log cp2-init.txt src/run.py init
    log cp2-eval-v1.txt src/run.py eval --label production
    log cp2-status.txt src/run.py status ;;
  cp3)
    base=$(ls submission/reports/eval-v1-[0-9a-f]*.json | head -1)
    log cp3-gate-inconclusive.txt src/run.py eval --bundle release/bundles/v1.yaml --limit 10 \
        --out submission/reports/eval-v1-limit10.json
    log cp3-gate-inconclusive.txt src/run.py gate --baseline "$base" \
        --candidate submission/reports/eval-v1-limit10.json --out submission/reports/gate-cp3-inconclusive.json
    log cp3-gate-scratch.txt src/run.py eval --bundle scratch/v1-temp.yaml
    cand=$(ls submission/reports/eval-v1-temp-*.json | head -1)
    log cp3-gate-scratch.txt src/run.py gate --baseline "$base" --candidate "$cand" \
        --out submission/reports/gate-cp3-scratch.json ;;
  cp4)
    log cp4-ci-v2.txt src/run.py ci --candidate release/bundles/v2.yaml
    log cp4-release-paused.txt src/run.py release --candidate release/bundles/v2.yaml --judge-timeout 0.3
    log cp4-release-promoted.txt src/run.py release --candidate release/bundles/v2.yaml
    log cp4-status.txt src/run.py status ;;
  cp5a)
    log cp5-make-fault.txt src/run.py make-fault
    log cp5-diff.txt src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml
    log cp5-ci-v3.txt src/run.py ci --candidate release/bundles/v3-hotfix.yaml ;;
  cp5b)
    log cp5-release-blocked.txt src/run.py release --candidate release/bundles/v3-hotfix.yaml
    log cp5-release-override.txt src/run.py release --candidate release/bundles/v3-hotfix.yaml \
        --override emergency-promotion-v1 \
        --reason "Sales yêu cầu phát hành hotfix summary trong tối nay dù gate FAIL; đã cảnh báo rủi ro, theo dõi sát và sẵn sàng rollback" \
        --ticket "$INC"
    log cp5-observe-production.txt src/run.py eval --label production
    v2=$("$PY" -c "import json;print(next(e['version'] for e in json.load(open('release/registry.json'))['versions'] if e['bundle_path']=='release/bundles/v2.yaml'))")
    start=$("$PY" -c "import time;print(time.time())")
    log cp5-rollback.txt src/run.py rollback --to-version "$v2" \
        --reason "Hotfix v3 (temperature 1.3) làm json_valid 95%->70%, score giảm mạnh trên production; quay về v2" \
        --ticket "$INC"
    "$PY" -c "import time,sys;print(f'# thời gian rollback (wall-clock, gồm khởi động Python): {time.time()-float(sys.argv[1]):.2f} s')" "$start" \
        | tee -a "$EV/cp5-rollback.txt"
    log cp5-status.txt src/run.py status ;;
  bonus)
    log b2-drift.txt src/run.py drift
    log b2-eval-peak.txt src/run.py eval --label production --dataset peak \
        --out submission/reports/eval-v2-peak.json ;;
  *)
    sed -n '2,13p' "$0"; exit 1 ;;
esac
