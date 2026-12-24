# SLM extraction benchmark

Chọn một SLM chạy local (Ollama) cho bước **transcript → JSON trích xuất** (`TiradsExtraction`,
`data/forms/tirads-acr-2017/schemas/tirads_extraction.schema.json`, bản 1.1). Tính điểm TI-RADS, khuyến nghị và báo cáo do
rule engine của project làm, nên benchmark chấm đúng việc của SLM: trích xuất.

**Mọi tri thức TI-RADS của benchmark sinh từ ontology** `data/forms/tirads-acr-2017/ontology.yaml` (xem
`docs/ontology.md`):

- system prompt và JSON schema do chính hàm của app dựng (`app.forms.tirads.prompt.system_prompt`,
  `app.forms.tirads.artifacts.extraction_schema`), nên benchmark đo đúng thứ app sẽ gửi cho model;
- gold enum được tra trong ontology theo đúng cụm từ bác sĩ đọc (`Ontology.term`); cụm từ nào
  ontology không có thì `build_dataset.py` dừng;
- `score.py` lấy danh sách trường chấm (`eval: field`), đánh giá hạch cần FNA (`fna: true`), bộ
  luật tính điểm và các ràng buộc từ ontology.

Sửa ontology thì app và benchmark đổi cùng lúc; test `backend/tests/unit/test_ontology.py` bắt
mọi chỗ lệch.

## Dữ liệu — `data/cases.jsonl`

180 ca synthetic (157 test, 23 few-shot), mỗi dòng:

```json
{"id": "SYN-046", "type": "nhiều nốt", "split": "test",
 "input": "<cột 'Lời bác sĩ nói'>",
 "asr": {"phowhisper-large": "...", "zipformer-30m-rnnt": "..."},
 "gold": { "...TiradsExtraction JSON..." }}
```

- **Gold** không đọc ngược từ báo cáo: `build_dataset.py` chạy lại `gen.py` (seed 2026), lấy dict
  cấu trúc của từng ca và đổi sang schema. Báo cáo dựng lại được kiểm tra khớp 100% với
  `synthetic_all.jsonl`.
- Theo hợp đồng: chỉ điều bác sĩ nói mới có giá trị, còn lại `null`. Từ vựng → enum theo ACR
  TI-RADS (vd "bờ không đều" → `irregular`, "nốt tăng âm lấm tấm" → `punctate_echogenic_foci`).
- Kích thước: ngang × trước-sau × dọc theo thứ tự đọc; khi chấm so tập giá trị (không phạt
  việc gán nhầm trục).
- Lớp input: `clean` (157 ca, lời đọc gốc) và `asr:<engine>` (38 ca test có audio, transcript
  ASR thật từ `eval/results/asr/per_file.csv`).

## Chạy

```bash
uv run --all-extras python eval/slm/run_benchmark.py --check --all          # preflight, không chạy gì
uv run --all-extras python eval/slm/run_benchmark.py --all --layer clean
uv run --all-extras python eval/slm/run_benchmark.py --all --layer asr:phowhisper-large
uv run --all-extras python eval/slm/score.py
```

Có `make` thì dùng `make bench-check`, `make bench MODELS="qwen3:4b" LAYER=clean` và
`make bench-score`. Chỉ dựng lại gold khi bộ synthetic thay đổi:
`uv run --all-extras --with openpyxl python eval/slm/build_dataset.py --src ../dataset/synthetic_tuyen_giap_benchmark`.

(`--all-extras` để `uv run` không gỡ thư viện ASR khỏi venv, xem docs/operations.md.)

Cần Ollama đang chạy; model lưu ở `OLLAMA_MODELS=D:\ollama\models`.

**Preflight.** Mỗi lần chạy (và `--check`) đều dừng trước khi gọi model nếu gặp một trong các lỗi
sau:

- file sinh từ ontology đã cũ;
- gold không còn hợp lệ với schema của ontology;
- few-shot không phải 3 ca thuộc split few-shot;
- Ollama không phản hồi;
- model chưa được pull.

**Dừng và chạy tiếp.** Kết quả ghi theo từng ca, nên có thể dừng (Ctrl+C, tắt Ollama) bất cứ lúc nào
rồi chạy lại cùng lệnh. Khi Ollama bị tắt hoặc mất kết nối, lần chạy dừng ngay và không ghi gì. Ca
nào từng bị ghi lỗi hạ tầng thì sẽ được chạy lại. Chỉ quá thời gian (900 s) và câu trả lời hỏng
mới tính là kết quả của model. Khi Ollama báo lỗi 5xx cho một model (ví dụ thiếu bộ nhớ), model đó
bị bỏ qua và các model còn lại vẫn chạy.

### Model qua API (bản demo trực tuyến, không GPU)

`--api` gọi một API tương thích OpenAI (Groq, Gemini, ...) thay cho Ollama, với đúng request mà
app gửi khi `V2R_SLM_BACKEND=openai` (`backend/app/adapters/slm/openai_compat.py`): cùng prompt,
few-shot, JSON schema (`response_format` json_schema; provider nào từ chối thì lùi về json_object),
`temperature=0`, `seed=0`; `num_predict` thành `max_tokens`. Key đọc từ `V2R_SLM_API_KEY`
(biến môi trường hoặc `.env`), không ghi ra log hay file kết quả. Có key của nhiều provider thì
đặt mỗi key một biến và chọn bằng `--key-env`, ví dụ:

```bash
uv run --all-extras python eval/slm/run_benchmark.py \
  --api https://generativelanguage.googleapis.com/v1beta/openai --key-env V2R_GEMINI_API_KEY \
  --models gemini-3.1-flash-lite --rpm 8 --layer clean
```

```bash
uv run --all-extras python eval/slm/run_benchmark.py --api https://api.groq.com/openai/v1 \
  --models qwen/qwen3.8-27b --reasoning-effort none --rpm 1.4 --check
uv run --all-extras python eval/slm/run_benchmark.py --api https://api.groq.com/openai/v1 \
  --models qwen/qwen3.8-27b --reasoning-effort none --rpm 1.4 --layer clean
```

`--rpm` giữ dưới giới hạn request/phút của gói miễn phí. Gặp 429 (hết hạn mức) hoặc 503
(provider quá tải) thì chờ theo `Retry-After` (không có thì 20 s) rồi gửi lại. File kết quả có
hậu tố `__api` và ghi provider, nên không lẫn với kết quả Ollama. Model qua API không lượng tử Q4
và không chạy trên máy bệnh viện: kết quả chỉ để chọn model cho bản demo. Kết quả lần chạy
2026-12-04/05: `eval/results/2026-12-04-slm-api-benchmark.md`.

## Điều kiện công bằng

Mọi model: lượng tử mặc định của tag Ollama (Q4_K_M), cùng system prompt sinh từ ontology (bản
đọc được: `system_prompt.md`, do `make ontology` sinh ra, không sửa tay), cùng 3 ca
few-shot (SYN-046, SYN-036, SYN-129), structured output theo JSON schema, `temperature=0`,
`seed=0`, `num_ctx=8192`, tắt thinking. Danh sách model: `models.json`.

## Chấm — `score.py`

Ca **đạt** khi không có lỗi nghiêm trọng: JSON sai schema, sai kích thước thùy, sai số nốt mỗi
thùy, sai kích thước nốt, sai TI-RADS bác sĩ đọc, sai hạch cần FNA (đánh giá "cần phân biệt" hoặc
"nghi bệnh lý") ở bên nào đó. Nốt được ghép theo kích
thước trong từng thùy. Ngoài ra: độ đúng từng trường ACR, `e2e_tr` (đặc điểm model trích xuất →
`scoring.assess` của project → so với mức ACR đúng), độ trễ p50/p95, tok/s, VRAM.

`constraint_ok`: tỉ lệ nốt model trích xuất không vi phạm ràng buộc ACR nào trong `constraints`
của ontology mà gold không vi phạm. Chỉ số này bắt các mâu thuẫn do model tự tạo, ví dụ "bọt biển"
kèm "cao hơn rộng".

**Phiên bản.** `PROMPT_VERSION` = `onto<phiên bản>-<hash>`, với hash tính từ system prompt, schema,
3 lượt few-shot và tham số sinh (`OPTIONS`). File dự đoán được đặt tên
`<model>__<layer>__<PROMPT_VERSION>__<digest trọng số>.jsonl`, nên hai trường hợp sau sẽ sang file
mới thay vì ghi nối vào run cũ:

- đổi ontology làm đổi prompt hoặc schema;
- pull lại một model và nhận trọng số khác.

Sửa ontology mà không đổi thứ model nhìn thấy (ví dụ chỉ thêm constraint) thì phiên bản giữ
nguyên, và lần chấm sau tự áp dụng constraint mới cho mọi run.

`score.py` lấy bản ghi mới nhất của từng ca và bỏ qua các ca bị lỗi hạ tầng. Bảng tổng có các cột
`prompt`, `digest`, `n`/`expected`/`complete`. Script sẽ cảnh báo khi bảng trộn nhiều phiên bản
prompt hoặc có run chưa chạy đủ ca. Chỉ so sánh các dòng cùng `prompt` và có `complete = True`.
Các kết quả trước khi có cơ chế này (prompt `bench-v2`) nằm ở
`eval/results/slm/archive/2026-11-05-before-ontology-sync/`.

Kết quả: `eval/results/slm/summary.csv`, `per_case.csv`, `predictions/`.

## Hạn chế

- Synthetic từ 3 ca / 1 bác sĩ; TI-RADS đọc luôn khớp công thức ACR, chưa có ca mâu thuẫn.
- Transcript ASR là bản `hyp_norm` (số đọc bằng chữ) của benchmark ASR.
- `evidence` để null để giữ thời gian chạy hợp lý; chưa đo khả năng trích dẫn nguyên văn.
