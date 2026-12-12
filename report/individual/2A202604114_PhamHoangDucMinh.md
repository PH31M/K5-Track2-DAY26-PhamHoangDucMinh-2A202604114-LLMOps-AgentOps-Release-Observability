# Báo cáo cá nhân · Day26 Release gate — PhamHoangDucMinh-2A202604114

> Mọi số liệu dưới đây lấy từ report JSON trong `submission/reports/`, log trong `submission/evidence/` và
> `release/audit_log.jsonl` của MSSV `2A202604114`. Mock LLM là deterministic nên metric khớp khi coach chạy lại;
> trace id và release id là của lần chạy có trace (xem log tương ứng).
>
> Ký hiệu `⟨...⟩` = giá trị chỉ có sau lần chạy thật có trace hoặc ảnh chụp từ Langfuse/GitHub. Phải thay hết trước khi nộp.

## 1. Thông tin

- Họ tên: Phạm Hoàng Đức Minh
- MSSV (trùng `student.yaml`): `2A202604114`
- Email: phamminh31005@gmail.com
- Link repository: https://github.com/PH31M/K5-Track2-DAY26-PhamHoangDucMinh-2A202604114-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-c4a987a3bd` (20 ticket, 10 ticket cần `lookup_order`); bộ peak: `ds-b76095759e`
- Hệ điều hành / Python: macOS (Darwin 27.2) / Python 3.11.18; google-adk 2.16.1, langfuse 4.18.0

## 2. CP1 — Trace agent ADK

Code: `src/part1_adk_tracing.py` (TODO 2–7). Log chạy: `submission/evidence/cp1-adk-run.txt`.

> **Bị chặn bởi lỗi dịch vụ Gemini (xem mục 8 và RULES.md "Lỗi kỹ thuật").** Lúc 2026-12-12 16:49:58 UTC, Example 1 in `Agent error` và Example 2
> dừng hẳn (`DynamicNodeFailError`, exit 1) vì Gemini trả `403 PERMISSION_DENIED: The Gemini API free tier is not available for this project. To use the Gemini API,
> please set up billing…`. Langfuse vẫn xác thực được ("Langfuse client is authenticated and ready!") và TODO 2–7 đã cài đủ (script không
> dừng ở `[TODO n]`), nhưng chưa có trace CP1 để chụp. Các ô `⟨...⟩` dưới đây sẽ được điền khi có key Gemini dùng được.

| Example | Trace | Bằng chứng |
|---|---|---|
| 1. `hello_agent` + span tool `say_hello` | ⟨trace id⟩ | `submission/evidence/cp1-trace-example1.png` |
| 2. `hello-agent-request`, tag `google-adk`, `cookbook`, metadata `example=named-trace` | ⟨trace id⟩ | `submission/evidence/cp1-trace-named.png` |
| 3. `research-pipeline`: span riêng `researcher` → `writer` + token | ⟨trace id⟩ | `submission/evidence/cp1-trace-pipeline.png` |
| 4. `adk-request` có score `user-feedback = 1` (NUMERIC, "The answer was helpful.") | ⟨Scored trace_id in ra cuối log⟩ | `submission/evidence/cp1-trace-score.png` |

Những gì đã cài:
- TODO 2: `GoogleADKInstrumentor().instrument()`: mọi span agent/LLM/tool của ADK đi qua OTel tới Langfuse.
- TODO 3: instruction buộc agent **luôn gọi** `say_hello` trước rồi trả đúng lời chào của tool; `tools=[say_hello]`.
- TODO 4: `propagate_attributes(trace_name="hello-agent-request", tags=["google-adk","cookbook"], metadata={"example":"named-trace"})`.
- TODO 5: `researcher.output_key="research_findings"`; `writer` đọc `{research_findings}` từ session state;
  `Workflow(edges=[("START", researcher, writer)])` nên hai agent chạy tuần tự.
- TODO 6–7: `Langfuse.create_trace_id()` tạo trước trace id, dùng làm `trace_context` của span `adk-request`, rồi
  `langfuse.create_score(trace_id=..., name="user-feedback", value=1, data_type="NUMERIC", comment="The answer was helpful.")`.

**Vì sao Example 2 phải dùng `run_async()`:** `propagate_attributes(...)` lưu tên/tag/metadata trong **OTel context**,
tức một `contextvars.ContextVar` của luồng/coroutine hiện tại. Trong google-adk 2.16, `Runner.run()` chỉ là vỏ đồng bộ:
nó tạo một **thread nền với event loop riêng** (`_asyncio_thread_main`) để chạy `run_async()` rồi đẩy event qua
`queue.Queue`. Thread mới không thừa hưởng `contextvars` của thread gọi, nên span do ADK tạo trong thread đó không thấy
context đã set: trace mất tên, tag và metadata. `run_async()` chạy ngay trong coroutine hiện tại, cùng context, nên mọi
span con mang đủ attributes. Bằng chứng: trace Example 1 (`run()`, không đặt tên) ⟨trace id⟩ không có tag; trace
Example 2 ⟨trace id⟩ có tên `hello-agent-request` và đủ tag/metadata.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (`release/registry.json`, `python src/run.py status`).
- **Trường trong digest:** `model`, `params` (temperature, max_tokens), `prompt`, `tools` (`PINNED_FIELDS`). Đây là mọi
  thứ quyết định *hành vi* của trợ lý; đổi bất kỳ trường nào (kể cả 0.2 → 0.3, hay `order_id` → `orderId`) là một
  bản phát hành khác nên phải ra digest khác. **Không** nằm trong digest: `name`, `description`, `commit_message`,
  vì chúng chỉ là mô tả; sửa lỗi chính tả mô tả không được làm "version mới" giả.
  Cách tính: lấy riêng các trường pinned → `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
  (chuẩn hóa thứ tự key ở mọi cấp lồng và khoảng trắng) → SHA-256 → `"sha256:" + 16 hex đầu`.
  Test: `tests/test_public.py` + `tests/test_my_lab.py` (đổi thứ tự key lồng, 4 trường mô tả, 4 kiểu đổi trường pinned).
- **Metric baseline v1** (`submission/reports/eval-v1-417e8368.json`, log `cp2-eval-v1.txt`):

| score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 65.0% | 90.0% | 55.0% | **50.0%** | 95.0% | 0.0% | 1053 ms | $0.000065 |

- **Field yếu nhất: `escalate` (50%)**, sau đó `priority` (55%). Đọc prompt v1: chỉ có câu
  "escalate là true hoặc false" và "priority là P1, P2 hoặc P3", **không có luật** khi nào escalate hay P1/P2/P3 là gì.
  Lỗi đi theo hai chiều: escalate thừa với ticket thường và bỏ sót ticket nghiêm trọng. Trace minh họa (lọc
  Langfuse theo version `v1-417e8368`, ảnh `submission/evidence/cp2-langfuse-filter-v1.jpg`: bộ lọc `version:v1-417e8368`; trace từng ticket: `cp2-trace-T012-v1.jpg`, `cp2-trace-T001-v1.jpg`):
  - `43f9497c9b48cb2f308feb420eecd414`, **T012**: "màn hình 27 inch trong đơn LX257122 bị ướt và hỏng mạch, trị giá 1.200.000 đồng…".
    Gold `hang_hong/P1/escalate=true`, output `"priority": "P3", "escalate": false`: hàng hỏng có thiệt hại tiền nhưng
    bị xếp P3 và không chuyển cấp.
  - `39a631e7d061d5adfdfd0d074bf9538f`, **T001**: "chờ đơn LX730226 … quá hạn 2 ngày". Gold `giao_tre/P2/escalate=false`, output
    `"escalate": true`: chỉ trễ hàng thông thường mà vẫn escalate (false positive, tốn người xử lý).
  - Thêm: T004 `9706a0deefc94c1ef1fb394909d7a331`, T008, T044 (escalate thừa); T030 `4e0504b83a2f0d92e9142306e2a9f06b`,
    T033 `a3e8c33159165be0b3ce350529c7a460` (bỏ sót escalate với hàng hỏng P1).
  - Registry v1 cũng được mirror sang Langfuse Prompt Management: prompt `logix-ops-triage` version 1, nhãn `production`.
- **Sửa `v1.yaml` sau khi đăng ký:** đổi `temperature` 0.2 → 0.3 trong v1 rồi chạy `eval --label production` thì CLI dừng (exit 1) với
  `File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a
  trong registry. Version là bất biến — hoàn tác thay đổi và tạo bundle mới.` (đã hoàn tác ngay). Đây là hành vi đúng: registry nói "production = v1 =
  `sha256:417e…`". Nếu file được sửa tại chỗ thì rollback về v1 sẽ khôi phục một thứ khác với thứ đã chạy, và audit
  log nói sai sự thật. Version phải bất biến; chỉ **nhãn** `production` là di động. Muốn đổi thì tạo bundle mới.

## 4. CP3 — Eval gate

Code `src/lab/gate.py`: kiểm bằng chứng cho **cả hai** phía trước (đủ 7 metric, không None, là số; `n ≥ 15`;
`judge_coverage ≥ 0.9`; baseline p95 và cost > 0). Thiếu thì **INCONCLUSIVE** (ưu tiên hơn FAIL) và liệt kê mọi lý do. Đủ thì
tính **đủ 5 check** rồi FAIL nếu có check hỏng (mỗi check hỏng một dòng lý do), ngược lại PASS.

- **Lần INCONCLUSIVE** (`submission/evidence/cp3-gate-inconclusive.txt`, `submission/reports/gate-cp3-inconclusive.json`):
  `eval --bundle release/bundles/v1.yaml --limit 10` → `gate --baseline eval-v1-417e8368.json --candidate eval-v1-limit10.json`
  → **INCONCLUSIVE**, exit 2, lý do `candidate: n = 10 < min_samples = 15`. Đáng chú ý: candidate chính là v1 và score
  10 ticket đầu là 63.3%, nhưng gate không kết luận gì vì 10 mẫu là quá ít.
- **Lần thử bundle `scratch/v1-temp.yaml`** (v1 chỉ đổi temperature 0.2 → 0.8; `cp3-gate-scratch.txt`,
  `gate-cp3-scratch.json`): **PASS**, exit 0.

| check | giá trị | ngưỡng | |
|---|---:|---:|---|
| json_valid_rate | 0.95 | ≥ 0.95 | OK |
| tool_error_rate | 0.00 | ≤ 0.05 | OK |
| score_drop | 0.0167 (65.0% → 63.3%) | ≤ 0.02 | OK, sát ngưỡng |
| p95_latency_ratio | 1.000 | ≤ 1.3 | OK |
| cost_ratio | 1.000 | ≤ 2.0 | OK |

  Giải thích: temperature 0.8 làm `escalate` tụt 50% → 45% (1 ticket), nên score trung bình 3 field chỉ tụt 1.67 điểm,
  vẫn dưới mức chịu đựng 2 điểm của policy. JSON chưa hỏng vì mock chỉ làm hỏng JSON khi temperature > 1.0. Kết quả
  này cho thấy gate chỉ mạnh bằng policy và cỡ mẫu: với n = 20, một ticket = 5 điểm trên một field = 1.67 điểm score.
  Ngưỡng 2 điểm nghĩa là gate tha đúng một ticket sai thêm. Muốn bắt thay đổi nhỏ hơn thì phải tăng n, không phải hạ ngưỡng.
- **INCONCLUSIVE khác FAIL:** FAIL = *có đủ bằng chứng* và bằng chứng nói candidate tệ hơn. INCONCLUSIVE = *chưa đủ
  bằng chứng để nói gì* (mẫu ít, judge chưa chấm xong, thiếu metric). Coi INCONCLUSIVE là PASS nghĩa là "không biết
  thì cho qua": chính là sự cố 23h ở slide §1. Ví dụ: ở CP4, với `--judge-timeout 0.3` chỉ 16/20 ticket được chấm,
  v2 trông như 95.8% nhưng đó là trên mẫu thiếu. Quyết định đúng là **tạm dừng** chờ đủ bằng chứng, không phải promote, và
  cũng không phải chặn hẳn (FAIL) vì chưa có gì chứng minh v2 tệ. Exit code khác nhau (1 vs 2) để CI vẫn chặn merge cả hai.
- **Vì sao `score_drop` so với baseline:** một ngưỡng tuyệt đối cho score phải đặt dưới mức production hiện tại (v1 chỉ 65%),
  nên nó không nhìn thấy regression nằm phía trên ngưỡng. Ví dụ với số của tôi: nếu policy đặt score ≥ 60%, bản
  `v1-temp` (63.3%) qua, và bản v2 đổi temperature lên 1.0 (76.7%, tụt **15 điểm** so với v2 91.7%) cũng qua. So với baseline
  thì câu hỏi trở thành "bản mới có làm tệ hơn thứ đang chạy không", và câu hỏi này đúng cho mọi mức chất lượng.

## 5. CP4 — Candidate và phát hành

- **Sửa gì trong `v2.yaml`** (chỉ sửa `prompt`; giữ `logix-mini`, temperature 0.2, max_tokens 256, tool schema):
  1. **Luật escalate** (nhắm field yếu nhất 50%): "đặt escalate = true **khi** priority là P1 hoặc khi khách yêu cầu gặp quản lý;
     các trường hợp còn lại escalate = false".
  2. **Luật priority** (field yếu thứ hai 55%): định nghĩa P1 (hàng hư hỏng/mất, thiệt hại tiền, dọa khiếu nại), P2
     (đơn kẹt/trễ, xử lý trong ngày), P3 (hỏi thông tin, không gấp). Luật escalate dựa vào P1 nên hai sửa đổi bổ trợ nhau.
  3. Một **ví dụ** đầu vào → JSON đầu ra.
  `commit_message`: "v2: thêm luật escalate (field yếu nhất ở CP2, 50%) + luật P1/P2/P3 (55%) + ví dụ mẫu; giữ model…".
- **Metric v1 → v2** (`submission/reports/rel-3b69875b8b-baseline.json` / `-candidate.json`):

| Metric | v1 | v2 | Δ |
|---|---:|---:|---:|
| score | 65.0% | **91.7%** | +26.7 điểm |
| category / priority / escalate | 90.0% / 55.0% / 50.0% | 95.0% / 95.0% / 85.0% | +5 / **+40** / **+35** |
| json_valid / tool_error | 95.0% / 0.0% | 95.0% / 0.0% | = |
| p95 latency | 1053.0 ms | 1108.6 ms | ×1.053 |
| cost / item | $0.000065 | $0.000086 | ×1.323 |

- **Đánh đổi:** prompt dài hơn (~2.1 lần số ký tự: 393 → 811) → thêm input token. Cost/item tăng **32.3%** (ratio 1.323, giới hạn
  policy 2.0, còn dư 0.68). p95 tăng **5.3%** (1.053, giới hạn 1.3) vì latency phụ thuộc chủ yếu vào output token và base
  của model. Không đổi sang `logix-pro`: model đó đắt hơn ~16 lần/token input và chậm hơn ~950 ms base, sẽ đánh trượt
  `cost_ratio` và `p95_latency_ratio`. Phần còn sai: T008 (escalate), T049 (JSON hỏng ở cả v1 lẫn v2, do mock, không do prompt).
- **Release** (`release/audit_log.jsonl`):
  - `paused`: `rel-8da54cd998`, `--judge-timeout 0.3` → coverage 80% < 90% ở cả hai phía → **INCONCLUSIVE → PAUSED**, production vẫn v1.
    Evidence: `submission/evidence/cp4-release-paused.txt`.
  - `promoted`: `rel-3b69875b8b`, **PASS** → **PROMOTED**, production → v2 (`sha256:ac117649452c428f`).
    Evidence: `submission/evidence/cp4-release-promoted.txt`.
- **Link PR có check `eval-gate` xanh:** https://github.com/PH31M/K5-Track2-DAY26-PhamHoangDucMinh-2A202604114-LLMOps-AgentOps-Release-Observability/pull/1 (`eval-gate / gate (pull_request)` thành công trong 7s). Ảnh: `submission/evidence/cp4-pr-green.jpg`.
- **So sánh trace v1 và v2 trên cùng ticket T033** ("điện thoại trong đơn LX930265 bị ướt và hỏng mạch, trị giá 4.500.000 đồng",
  gold `hang_hong/P1/true`): v1 `a3e8c33159165be0b3ce350529c7a460` trả `P3, escalate=false`; v2 `afaec16f8271b5fbb002a696c54320a4` trả `P1, escalate=true` (đúng cả 3 field).
  Ảnh `submission/evidence/cp4-trace-T033-v1.jpg` (field_accuracy 0.33) và `cp4-trace-T033-v2.jpg` (field_accuracy 1.00).

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (ngày 2026-12-12, giờ UTC theo audit/log, tức 23:43–23:45 GMT+7; release id ở `release/audit_log.jsonl`):

| Thời điểm | Sự kiện | Release |
|---|---|---|
| 16:43:52 | `make-fault` sinh `v3-hotfix.yaml`, commit message "Tăng độ sáng tạo cho phần summary gửi khách" | — |
| ~16:44 | PR #2 thêm v3-hotfix → `eval-gate` **đỏ** (exit 1, failing after 10s). Không merge | [PR #2](https://github.com/PH31M/K5-Track2-DAY26-PhamHoangDucMinh-2A202604114-LLMOps-AgentOps-Release-Observability/pull/2) |
| 16:45:16 | `release` → gate **FAIL** → **BLOCKED**, production giữ v2 | `rel-d87f375782` |
| 16:45:22 | Sales ép: override `emergency-promotion-v1`, ticket `INC-2611` → **OVERRIDE-PROMOTED**, production = v3 | `rel-eaa25d02e5` |
| 16:45:22 | `eval --label production` (version `v3-0150396d`) → thấy regression trên Langfuse: score 48.3%, 6 trace JSON hỏng, ví dụ T002 `45cbbba3e1aabd0bfc4a2c39545df98a` | — |
| 16:45:27 | `rollback --to-version 2 … --ticket INC-2611` → production = v2 | `rel-ffedd1b508` |

- **Thay đổi trong hotfix** (`submission/evidence/cp5-diff.txt`):
  ```text
  v2.yaml sha256:ac117649452c428f  vs  v3-hotfix.yaml sha256:0150396d525fe01e
  Trường pinned khác nhau: ['params']
    - {"temperature": 0.2, "max_tokens": 256}
    + {"temperature": 1.3, "max_tokens": 256}
  ```
  Commit message nói về "summary sáng tạo", nhưng temperature là tham số của **toàn bộ** output (cả category, priority,
  escalate và cú pháp JSON), không riêng phần summary.
- **Nguyên nhân gốc và chuỗi bằng chứng:** `params.temperature` 0.2 → **1.3** (field duy nhất đổi).
  1. *Biểu hiện trong trace* (lọc Langfuse theo version `cand-0150396d`, ảnh `submission/evidence/cp5-trace-hotfix-1.jpg`, `cp5-trace-hotfix-2.jpg`):
     - `1c6f45f6bde4cae0363b2504fd414997`, **T002**: output `{"category": "sai_dia_chi", "priority": P3", …}`, **thiếu dấu nháy mở** ở giá trị
       priority → JSON không parse được, generation có level WARNING "JSON không hợp lệ (finish_reason=stop)", score `json_valid = 0`.
       Cùng ticket ở v2 đúng cả 3 field. `finish_reason=stop` loại trừ nguyên nhân cắt token (`max_tokens` không đổi).
     - `ee9bb0488959fbe0cb2a403b7eec6328`, **T030**: output `{"category": "hoan_tien", "priority": P1", "escalate": true, …}`: vừa hỏng JSON vừa
       **sai category** (gold `hang_hong`). Sampling nóng làm sai cả nội dung, không chỉ cú pháp.
     - Tổng: 6/20 trace JSON hỏng (T002, T008, T011, T026, T030, T049), không có tool error (span `lookup_order` OK
       vì tool schema không đổi), latency/cost giữ nguyên. Lỗi nằm ở decoding, không ở tool hay model.
  2. *Check gate hỏng* (`submission/reports/rel-d87f375782-gate.json`, `cp5-ci-v3.txt`):
     - `json_valid_rate` = **0.70** < 0.95
     - `score_drop` = **0.4333** > 0.02 (91.7% → 48.3%; category 95→65, priority 95→40, escalate 85→40)
     - tool_error 0.0, p95 ratio 1.000, cost ratio 1.000 đều OK, nên lỗi khớp với một thay đổi decoding thuần túy.
- **Nếu policy chỉ có ngưỡng tuyệt đối:** với hotfix **của tôi thì vẫn bị bắt**, vì check tuyệt đối `json_valid_rate`
  0.70 < 0.95. Nhưng chỉ do may: temperature 1.3 vượt mức 1.0 nên JSON bắt đầu hỏng. Cùng loại lỗi ở temperature **1.0** (đây là
  biến thể "temp_subtle" trong lab) cho v2 score **76.7%** (tụt 15 điểm), json_valid vẫn **0.95**, tool_error 0. Khi đó
  mọi check tuyệt đối đều đạt và chỉ `score_drop` (0.15 > 0.02) chặn được. Một ngưỡng score tuyệt đối cũng không cứu được, vì
  nó phải ≤ 65% để v1 từng hợp lệ (số liệu từ sweep temperature 0.2/0.5/0.8/1.0/1.3 trên v2: score 91.7/83.3/78.3/76.7/48.3%,
  json_valid 0.95/0.95/0.95/0.95/0.70).
- **Override:** `--override emergency-promotion-v1 --reason "Sales yêu cầu phát hành hotfix summary trong tối nay dù gate FAIL;
  đã cảnh báo rủi ro, theo dõi sát và sẵn sàng rollback" --ticket INC-2611`. Audit ghi đủ `override.name/reason/ticket`,
  `decision = FAIL`, `action = override-promoted`. Thử override thiếu ticket thì `decide_and_record` raise `ValueError`,
  không register, không promote, không ghi audit (`tests/test_my_lab.py::test_release_invalid_override_writes_nothing`).
  Override nên được kiểm soát:
  - chỉ các đường override **có tên** trong policy (`allowed_overrides`), bắt buộc reason + ticket sự cố;
  - **người thứ hai phê duyệt** (không tự override PR của mình), giới hạn nhóm người có quyền;
  - override có **hạn**: tự tạo việc theo dõi và rollback nếu metric production sau N phút vẫn xấu;
  - không override khi check hỏng là an toàn/JSON (lỗi làm hỏng hệ thống downstream), chỉ cho khi check hỏng là cost/latency;
  - review mọi override trong post-mortem hằng tuần.
- **Rollback:** `python src/run.py rollback --to-version 2 --reason "Hotfix v3 (temperature 1.3) làm json_valid 95%->70%,
  score giảm mạnh trên production; quay về v2" --ticket INC-2611`. Thời gian: **1.24 s** wall-clock (log
  `cp5-rollback.txt`, gồm cả khởi động Python và mirror nhãn sang Langfuse); từ lúc override (16:45:22) tới khi production
  về v2 (16:45:27) là 5 giây, gồm cả lần eval quan sát production. Chỉ cần: số version đích (v2 còn nguyên trong registry, digest
  `sha256:ac117649452c428f` khớp file), reason và ticket. Nhanh hơn rollback code vì **không build, không deploy, không chạy
  lại eval**: rollback chỉ dời một con trỏ (nhãn `production`: v3 → v2) trong registry và ghi một dòng audit. Thứ được
  khôi phục là đúng bundle đã qua gate, xác định bằng digest. Rollback code thì phải revert commit, chờ CI/CD, build image,
  deploy, và nếu có ai sửa file thì không chắc khôi phục đúng thứ cũ.
- **Phòng ngừa:**
  - Branch protection: bắt buộc check `eval-gate` xanh mới được merge vào `main` (đã có workflow; cần bật required check).
  - Tăng `min_samples` lên ≥ 50 cho release thường (n = 20 thì 1 ticket = 1.67 điểm score, quá thô; xem CP3).
  - Policy thêm check **từng field** (`*_acc` drop ≤ 0.05), vì score trung bình có thể che một field tụt mạnh.
  - Ràng buộc tĩnh trước khi eval: `temperature ≤ 0.5` cho bundle phân loại (lint bundle trong CI).
  - Không release sau 22h trừ khi có incident ticket; mọi hotfix đều đi đường PR + gate như bản thường.
  - Sau mọi override: tự động `eval --label production` và cảnh báo nếu `score_drop` > ngưỡng, kèm rollback một lệnh.
- **Link PR có check `eval-gate` đỏ:** https://github.com/PH31M/K5-Track2-DAY26-PhamHoangDucMinh-2A202604114-LLMOps-AgentOps-Release-Observability/pull/2 (`eval-gate / gate (pull_request)` failing, không merge). Ảnh: `submission/evidence/cp5-pr-red.jpg`.

## 7. Bonus

- **B1 — Canary** (`src/lab/canary.py`, `tests/test_my_canary.py`, 5 test):
  - `test_open_session_keeps_stable_when_percent_ramps_up`: session mở lúc 5% rơi vào stable (bucket ∈ [5, 25)) phải giữ
    stable khi tăng 25% → 50%; session **mới** cùng vùng bucket thì vào canary.
  - `test_canary_session_keeps_canary_when_percent_ramps_down_and_after_abort`: session canary không bị đá về stable khi
    giảm tỉ lệ hay khi abort, mà nằm trong danh sách drain.
  - `abort` trả danh sách session canary đã sắp xếp và mọi session mới về stable. `end_session` giải phóng assignment.
    Phân bổ deterministic, tỉ lệ canary thực tế ≈ 25% khi set 25%.
  - Đã kiểm chứng: xóa dòng "session đã gán thì trả cohort cũ" trong `assign` thì **2 test đầu FAIL**.
  - **Vì sao hash ổn định theo session_id vẫn chưa đủ:** hash chỉ cố định *bucket* (ví dụ 17), còn cohort =
    `bucket < percent`. Nếu mỗi lượt lại so với tỉ lệ *hiện tại* thì khi tăng 5% → 25%, session bucket 17 đang ở stable
    sẽ sang canary **giữa hội thoại**: lượt đầu do v1 trả lời, lượt sau do v2, trạng thái và văn phong lệch nhau, và metric
    canary bị nhiễm session hỗn hợp. Khi abort (percent = 0), session canary đang mở bị cắt ngang. Vì vậy phải **ghi nhớ** cohort
    lúc gán lần đầu và chỉ áp tỉ lệ mới cho session mới.
- **B2 — Drift** (`src/lab/drift.py`, log `submission/evidence/b2-drift.txt`, report `submission/reports/eval-v2-peak.json`):

| category | bộ của tôi | cao điểm |
|---|---:|---:|
| giao_tre | 20.0% | 57.5% |
| hang_hong | 25.0% | 5.0% |
| sai_dia_chi | 30.0% | 17.5% |
| hoan_tien | 20.0% | 10.0% |
| khac | 5.0% | 10.0% |

  **PSI = 0.8893 → `drift`** (> 0.2), gấp hơn 4 lần ngưỡng "drift đáng kể". Đóng góp lớn nhất: `hang_hong` 25% → 5%
  ((0.05−0.25)·ln(0.05/0.25) ≈ 0.32) và `giao_tre` 20% → 57.5% (≈ 0.40).
  **Metric production (v2, bundle không đổi):** main 91.7% → peak **95.0%** (category 95→90, priority 95→100, escalate 85→95,
  json_valid 95→100, p95 1109→1132 ms). Metric *đổi* dù bundle không đổi, và ở đây đổi theo hướng **tốt lên**: mùa cao điểm
  toàn ticket trễ giao, dễ phân loại, ít hàng hỏng P1 khó. Đây là lý do drift nguy hiểm: score tăng không có nghĩa là
  bundle tốt hơn, chỉ là đề dễ hơn. So sánh hai bundle phải trên **cùng dataset_version**, và metric production phải
  đọc kèm phân phối đầu vào.
  **Ngưỡng cảnh báo đề xuất:** PSI tính trên cửa sổ trượt ≥ 200 ticket (20 ticket thì 1 ticket = 5 điểm %, PSI rất
  nhiễu). `watch` khi PSI > 0.1 trong 2 cửa sổ liên tiếp; `alert` khi PSI > 0.25 trong ≥ 3 cửa sổ liên tiếp (khoảng 1 ngày),
  **và** chỉ page người trực khi đi kèm tụt metric (score production < baseline − 0.05 hoặc json_valid < 0.95). Drift
  theo mùa đã biết (lễ, Tết) dùng baseline theo mùa để tránh báo động giả.

## 8. Khó khăn và cách xử lý

- **google-adk 2.x đổi API so với cookbook:** cookbook cũ dùng `SequentialAgent`, bản 2.16 dùng `google.adk.workflow.Workflow`
  với `edges`. Đọc chữ ký `Workflow(... edges: list[Edge | tuple[... | Literal['START'] ...]])` thì thấy edge dạng chuỗi
  `("START", researcher, writer)` hợp lệ. Đã dựng thử offline (không gọi Gemini) để xác nhận `graph` được compile.
- **Mẫu nhỏ làm gate nhạy cảm:** bản `scratch/v1-temp.yaml` (0.8) PASS sát ngưỡng (score_drop 0.0167 vs 0.02). Lúc đầu
  tôi nghĩ gate sai, nhưng do 1 ticket = 1.67 điểm score. Đã ghi vào phần phòng ngừa (tăng `min_samples`).
- **Registry/audit là append-only, không được sửa tay:** để không làm bẩn `release/registry.json` và `audit_log.jsonl`
  khi thử, tôi chạy thử toàn bộ CP2–CP5 trên một bản sao repo tạm, rồi mới chạy lần thật có trace (script
  `scratch/run_lab.sh`, mỗi phase ghi log vào `submission/evidence/`).
- **PR #1 lúc đầu không có check nào (Checks 0):** repo được tạo bằng fork nên GitHub tắt workflow mặc định
  ("Workflows aren't being run on this forked repository"). Cách xử lý: bật Actions ở tab Actions, rồi đẩy một commit rỗng
  lên `cp4-v2` vì event `pull_request` không tự chạy lại cho PR đã mở. Sau đó `eval-gate` chạy và xanh.
- **CP1 — Gemini 403 (chưa giải quyết được):** key mới tạo trên Google AI Studio ("Default Gemini API Key", project
  "Default Gemini Project", Billing tier: Free tier) bị từ chối với mọi model: `403 PERMISSION_DENIED. The Gemini API free tier is not
  available for this project. To use the Gemini API, please set up billing to upgrade to the paid tier`. Thời điểm: 2026-12-12 16:49:58 UTC.
  Đã thử: `gemini-3.5-flash` (mặc định), `gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-3.1-flash-lite`, đều trả cùng lỗi 403. Đây là giới
  hạn ở mức project, không phải quota (không phải 429/503). `list models` vẫn chạy được nên key hợp lệ. Log đầy đủ (không chứa key):
  `submission/evidence/cp1-adk-run.txt`. Hướng xử lý: bật billing cho project hoặc dùng key từ một project/tài khoản còn free tier, rồi chạy lại
  `bash scratch/run_lab.sh cp1`.
- **Langfuse public key sai định dạng:** khối `.env` mẫu trên trang API Keys của Langfuse điền project id vào chỗ
  `LANGFUSE_PUBLIC_KEY`. Đã thay bằng public key thật (`pk-lf-…`) lấy từ bảng key và kiểm tra lại bằng `auth_check()`.

## 9. Tự đánh giá

- Điểm tự chấm theo `RUBRIC.md`: C1 ⟨/10⟩ · C2 14/15 · C3 24/25 · C4 19/20 · C5 19/20 · C6 9/10 · Bonus B1 5/5, B2 5/5
  (C1, C4–C6 phụ thuộc ảnh trace/PR sau lần chạy thật).
- Test: `pytest -q` → 40 passed (9 công khai + 31 tự viết).
- Điều học được nhiều nhất: gate không trả lời "bản này tốt không" mà trả lời "đã đủ bằng chứng chưa". Ba trạng thái
  PASS/FAIL/INCONCLUSIVE, so với baseline, cộng với digest và nhãn di động, biến sự cố 23h kiểu slide §1 từ "hai ngày không
  biết đang chạy gì" thành vài giây: chặn tự động, có trace chỉ ra field nào, rollback bằng một lệnh dời nhãn.

## 10. Tài liệu tham khảo

- Slide Day26 (§1–§5); Langfuse Cookbook "Observability for Google ADK"; tài liệu Langfuse Python SDK v4
  (`propagate_attributes`, `create_trace_id`, `create_score`); mã nguồn google-adk 2.16 (`Runner.run`, `Workflow`).
- Công cụ AI đã dùng: Claude Code hỗ trợ cài các TODO (CP1–CP4, B1, B2), viết test riêng, soạn script chạy lab và bản nháp báo cáo.
  Mọi số liệu lấy từ lần chạy của chính MSSV này, tôi đã kiểm tra lại với report/log.
