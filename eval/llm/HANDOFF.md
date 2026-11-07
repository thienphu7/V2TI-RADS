# Tài liệu bàn giao: chạy benchmark các model SLMs trích xuất

## 0. Đọc trước khi bắt đầu 
1. **`docs/CONVENTIONS.md`: đọc toàn bộ** trước khi tạo branch hay commit bất cứ thứ gì. Các
   phần dùng trực tiếp trong việc này: §1 (ngôn ngữ), §3 (git: branch, commit, PR), §7 (đánh giá).
2. Tài liệu này.
3. `eval/llm/README.md`: chi tiết kỹ thuật của benchmark.

## 1. Bối cảnh 

**Voice2TI-RADS** là màn hình phụ đặt cạnh máy siêu âm tuyến giáp. Hệ thống hoạt động như sau:

1. Bác sĩ đọc kết quả bằng tiếng Việt, ASR chuyển giọng nói thành chữ.
2. Đặc điểm của nốt được trích xuất thành JSON theo chuẩn **ACR TI-RADS**.
3. Rule engine tính điểm và mức TR, rồi sinh báo cáo.

Mọi thứ chạy **local**: không dùng dịch vụ cloud trong sản phẩm, vì dữ liệu là của bệnh nhân.

Nguyên tắc của dự án: **LLM chỉ trích xuất, luật rule-based mới quyết định**. LLM không bao giờ tính điểm.
Toàn bộ tri thức TI-RADS (giá trị, từ vựng, điểm, ràng buộc) nằm trong một file ontology,
`data/ontology/tirads.yaml`. Prompt, JSON schema, nhãn gold và bộ chấm của benchmark đều được sinh
từ file này.

**Câu hỏi benchmark cần trả lời:** SLM (model ngôn ngữ nhỏ, chạy qua Ollama) nào trích xuất đúng
nhất từ lời bác sĩ ra JSON, và có chạy được trên máy triển khai không?

Trên máy có cấu hình **GTX 1650 4 GB VRAM, RAM 16 GB, i7-9750H**,  model 4B mất
khoảng 150 giây mỗi ca, nên benchmark phải chạy trên máy có GPU mạnh hơn (mục 5).

## 2. Nhiệm vụ 

| Làm | Không làm |
| --- | --- |
| Chạy benchmark theo mục 7 trên GPU cloud | Sửa code, ontology, prompt, dữ liệu, `models.json` |
| Nộp kết quả thô và báo cáo theo mục 8 | Commit file dự đoán thô vào repo |
| Báo lại lỗi gặp phải (mục 10) | Tự sửa lỗi trên branch kết quả; sửa lỗi phải làm trên branch `fix/...` riêng, sau khi đã hỏi |

## 3. Input

### 3.1 Code

- Branch nguồn: **`develop`**. Không dùng `main` (chỉ dành cho bản phát hành) 
- Các file của benchmark (chỉ đọc, không sửa):

| File | Vai trò |
| --- | --- |
| `eval/llm/run_benchmark.py` | Gọi Ollama cho từng ca, ghi kết quả; có preflight `--check` |
| `eval/llm/score.py` | Chấm kết quả, xuất `summary.csv` và `per_case.csv` |
| `eval/llm/prompt.py` | Dựng prompt, schema, few-shot, tham số sinh và `PROMPT_VERSION` |
| `eval/llm/models.json` | Danh sách 16 model (mục 4) |
| `eval/llm/system_prompt.md` | Bản đọc được của system prompt (sinh tự động) |
| `data/ontology/tirads.yaml` | Nguồn tri thức mà prompt, schema và gold sinh ra từ đó |

### 3.2 Dữ liệu: `eval/llm/data/cases.jsonl` (đã có trong repo, không cần tải thêm)

180 ca **synthetic** (giả lập lời bác sĩ, không có dữ liệu bệnh nhân thật), mỗi dòng là một JSON:

```json
{"id": "SYN-046", "type": "nhiều nốt", "split": "test",
 "input": "<lời bác sĩ đọc, tiếng Việt>",
 "asr": {"phowhisper-large": "<transcript ASR>", "zipformer-30m-rnnt": "<transcript ASR>"},
 "gold": { "...JSON trích xuất đúng, theo data/schemas/tirads_extraction.schema.json..." }}
```

- `split`: **157 ca `test`** dùng để chấm, **23 ca `fewshot`** làm ví dụ trong prompt. Script
  luôn chọn đúng 3 ca few-shot: SYN-046, SYN-036, SYN-129.
- `type` của 157 ca test: 1 nốt (40), nhiều nốt (31), bình thường (22), hạch (22), viêm giáp +
  nốt (11), nang (11), viêm giáp (10), theo dõi (10).
- **Lớp input (layer)**, mỗi lớp là một lần chạy riêng:
  - `clean`: lời đọc gốc, 157 ca.
  - `asr:phowhisper-large`: transcript ASR thật của 38 ca có ghi âm (engine GPU của app).
  - `asr:zipformer-30m-rnnt`: transcript ASR thật của 38 ca đó (engine CPU của app).
- Gold được sinh từ bộ tạo dữ liệu (nằm ngoài repo, không cần dùng). Quy ước: điều gì bác sĩ không
  nói thì để `null`.

### 3.3 Điều kiện sinh (cố định cho mọi model, không được đổi)

Các điều kiện sau đều do `prompt.py` cố định:
- Lượng tử mặc định của tag Ollama (thường là Q4_K_M).
- Output ràng buộc theo JSON schema (tham số `format` của Ollama).
- `temperature=0`, `seed=0`, `num_ctx=8192`, `num_predict=3072`, tắt thinking.

Tất cả gộp lại thành **`PROMPT_VERSION`**. Ở commit hiện tại giá trị này là
**`onto1.0-3def7143`**. Preflight sẽ in giá trị này ra; mọi lần chạy phải ra cùng một giá trị.

## 4. Danh sách model (16)

Dung lượng lấy theo trang Ollama; con số chỉ để ước lượng VRAM.

| # | Tag Ollama | Họ | Tham số | Nhóm | Dung lượng | URL |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `qwen3.5:0.8b` | Qwen3.5 | 0.8B | tiny | ~1.2 GB | https://ollama.com/library/qwen3.5:0.8b |
| 2 | `gemma3:1b` | Gemma 3 | 1B | tiny | ~0.8 GB | https://ollama.com/library/gemma3:1b |
| 3 | `llama3.2:1b` | Llama 3.2 | 1.2B | tiny | ~1.3 GB | https://ollama.com/library/llama3.2:1b |
| 4 | `qwen3:1.7b` | Qwen3 | 1.7B | tiny | ~1.4 GB | https://ollama.com/library/qwen3:1.7b |
| 5 | `qwen3.5:2b` | Qwen3.5 | 2B | tiny | ~3.1 GB | https://ollama.com/library/qwen3.5:2b |
| 6 | `llama3.2:3b` | Llama 3.2 | 3.2B | small | ~2.0 GB | https://ollama.com/library/llama3.2:3b |
| 7 | `granite4:micro` | Granite 4 | 3B | small | ~2.1 GB | https://ollama.com/library/granite4:micro |
| 8 | `ministral-3:3b` | Ministral 3 | 3B | small | ~3.0 GB | https://ollama.com/library/ministral-3:3b |
| 9 | `phi4-mini` | Phi-4 | 3.8B | small | ~2.5 GB | https://ollama.com/library/phi4-mini |
| 10 | `qwen3:4b` | Qwen3 | 4B | small | ~2.5 GB | https://ollama.com/library/qwen3:4b |
| 11 | `qwen3.5:4b` | Qwen3.5 | 4B | small | ~4.0 GB | https://ollama.com/library/qwen3.5:4b |
| 12 | `gemma3:4b` | Gemma 3 | 4B | small | ~3.4 GB | https://ollama.com/library/gemma3:4b |
| 13 | `gemma4:e2b` | Gemma 4 | E2B | small | ~7.5 GB | https://ollama.com/library/gemma4:e2b |
| 14 | `qwen2.5:7b-instruct` | Qwen2.5 | 7.6B | reference | ~4.7 GB | https://ollama.com/library/qwen2.5:7b-instruct |
| 15 | `llama3.1:8b` | Llama 3.1 | 8B | reference | ~4.9 GB | https://ollama.com/library/llama3.1:8b |
| 16 | `qwen3:8b` | Qwen3 | 8.2B | reference | ~5.2 GB | https://ollama.com/library/qwen3:8b |

Nhóm `reference` là các model 7–8B, dùng làm mốc so sánh. Chúng không chạy được trên máy triển
khai.

## 5. Môi trường chạy

**Yêu cầu:** GPU NVIDIA từ 16 GB VRAM trở lên (để chạy cả model 8B), Linux, Internet.
Khuyến nghị **Kaggle Notebook**: GPU T4 ×2 hoặc P100, khoảng 30 giờ GPU mỗi tuần, mỗi phiên tối
đa 12 giờ. Colab T4 cũng được. Yêu cầu bắt buộc: **toàn bộ 16 model chạy trên cùng một loại GPU
và cùng một phiên bản Ollama**.

**Kaggle:**
1. Tạo notebook. Vào *Settings*: *Accelerator* chọn GPU T4 x2 (hoặc P100), bật *Internet*
   (cần xác minh số điện thoại).
2. Tạo GitHub fine-grained token: chỉ cấp quyền repo này, *Contents: Read-only*. Lưu token vào
   *Add-ons → Secrets* với tên `GH_TOKEN`. **Không dán token trực tiếp vào cell.**
3. Chạy các cell Python dưới đây theo thứ tự. Mở phiên mới thì chạy lại cell (b) và (c); cell (a)
   chỉ cần chạy lại nếu thư mục repo không còn.

```python
# (a) clone repo; xoá token khỏi .git/config ngay sau khi clone
from kaggle_secrets import UserSecretsClient
import os, subprocess
token = UserSecretsClient().get_secret("GH_TOKEN")
subprocess.run(["git", "clone", "-b", "develop",
                f"https://x-access-token:{token}@github.com/thienphu7/V2TI-RADS.git"], check=True)
subprocess.run(["git", "-C", "V2TI-RADS", "remote", "set-url", "origin",
                "https://github.com/thienphu7/V2TI-RADS.git"], check=True)
```

```python
# (b) cài uv và Ollama; chạy Ollama nền bằng Popen để nó sống qua các cell
import os, subprocess, time
os.chdir("/kaggle/working/V2TI-RADS")
os.environ["PATH"] = os.path.expanduser("~/.local/bin") + ":" + os.environ["PATH"]
subprocess.run("curl -LsSf https://astral.sh/uv/install.sh | sh", shell=True, check=True)
subprocess.run("curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=0.40.15 sh", shell=True, check=True)
ollama = subprocess.Popen(["ollama", "serve"], stdout=open("ollama.log", "w"), stderr=subprocess.STDOUT)
time.sleep(5)
```

```python
# (c) môi trường Python, model, preflight
!git rev-parse --short HEAD          # ghi lại commit
!ollama --version                    # ghi lại phiên bản
!nvidia-smi --query-gpu=name,memory.total --format=csv
!uv sync                             # không cần --all-extras (benchmark không dùng ASR)
!for t in $(grep -o '"tag": *"[^"]*"' eval/llm/models.json | cut -d'"' -f4); do ollama pull "$t"; done
!uv run python eval/llm/run_benchmark.py --check --all
```

Preflight đạt khi in ra `note: prompt onto1.0-3def7143 ...` và **không có dòng `PROBLEM`**.
Các lệnh ở mục 7 chạy trong cell với tiền tố `!`, ví dụ:
`!uv run python eval/llm/run_benchmark.py --all --layer clean --limit 30`.

## 6. Quy trình git

- Chạy benchmark **không cần commit gì**. Chỉ commit báo cáo ở cuối (mục 8.2).
- Branch: tạo từ `develop` mới nhất, đặt tên **`docs/slm-benchmark-results`**:
  ```bash
  git switch develop && git pull --ff-only && git switch -c docs/slm-benchmark-results
  ```
- Commit theo Conventional Commits (CONVENTIONS §3): subject ≤ 72 ký tự, thể mệnh lệnh, viết bằng
  tiếng Anh, không có dấu chấm cuối. Ví dụ: `docs(eval): add SLM extraction benchmark results`.
- PR: **base `develop`** ← `docs/slm-benchmark-results`, dùng PR template, cần approval từ @thienphu7. Merge bằng **Create a merge commit**. **Không assign Copilot** vào PR để sửa nếu không vượt qua CI (liên hệ với @thienphu7)
- File dự đoán thô đã bị `.gitignore` chặn. Không dùng `git add -f` để ép commit chúng.

## 7. Cách chạy

Chạy mọi lệnh từ thư mục gốc của repo. Mỗi lệnh đều chạy preflight trước và tự dừng nếu có vấn đề.

**Vòng 1: lọc nhanh, 16 model × 30 ca đầu của lớp `clean`** (30 ca này phủ đủ 8 loại ca):
```bash
uv run python eval/llm/run_benchmark.py --all --layer clean --limit 30
uv run python eval/llm/score.py
```
`score.py` sẽ cảnh báo `incomplete runs ... 30/157`. Ở vòng này cảnh báo đó là bình thường.
Chọn **shortlist 4 model**:
- 3 model có `case_ok` cao nhất. Hòa thì xét tiếp `e2e_tr`, rồi `latency_p50_s` thấp hơn.
- Cộng thêm model có `case_ok` cao nhất trong số các model **dung lượng ≤ 2.5 GB** (có khả năng
  chạy trên máy triển khai), nếu model đó chưa nằm trong 3 model trên.

**Vòng 2: chạy đầy đủ cho shortlist.** Thay `A B C D` bằng 4 tag đã chọn. Lệnh đầu chạy tiếp từ
30 ca đã có lên đủ 157 ca:
```bash
uv run python eval/llm/run_benchmark.py --models A B C D --layer clean
uv run python eval/llm/run_benchmark.py --models A B C D --layer asr:phowhisper-large
uv run python eval/llm/run_benchmark.py --models A B C D --layer asr:zipformer-30m-rnnt
uv run python eval/llm/score.py
```
**Vòng 3 (tuỳ chọn, nếu còn quota GPU):** chạy đủ 157 ca `clean` cho cả 16 model:
`--all --layer clean`.

**Dừng và chạy tiếp:**
- Kết quả được ghi sau mỗi ca. Dừng lúc nào cũng được; chạy lại đúng lệnh cũ thì script tiếp tục
  từ chỗ dừng.
- Phiên Kaggle/Colab **mất toàn bộ file khi kết thúc**. Cuối mỗi phiên, nén và tải về
  `eval/results/llm/predictions/`. Đầu phiên sau, giải nén vào đúng chỗ cũ rồi mới chạy tiếp.

**Ghi chép trong lúc chạy:** thời gian thực tế của mỗi vòng, model bị bỏ qua và lý do, mọi
cảnh báo hoặc lỗi lạ.

## 8. Expected output

### 8.1 Kết quả thô, gửi lên Google drive chung của team (không commit)

File nén `slm-benchmark-<YYYY-MM-DD>.zip`, chứa:
- `eval/results/llm/predictions/*.jsonl`: tất cả file dự đoán. Tên file có dạng
  `<model>__<layer>__onto1.0-3def7143__<digest>.jsonl`.
- `eval/results/llm/summary.csv`, `summary.json`, `per_case.csv`: output của lần chạy `score.py`
  cuối cùng.
- `ENV.txt`, gồm: commit (`git rev-parse --short HEAD`), `PROMPT_VERSION`, GPU và VRAM
  (`nvidia-smi`), `ollama --version`, ngày chạy, tổng thời gian từng vòng, các model bị bỏ qua
  và lý do.

Nơi nộp: **https://drive.google.com/drive/u/0/folders/1DdzOsud2KR09fRaJCRpYh9oUXkHEZVxL**

### 8.2 Báo cáo, commit vào repo

File: `eval/results/<YYYY-MM-DD>-slm-benchmark.md`, viết **bằng tiếng Anh** (CONVENTIONS §1).
Theo đúng cấu trúc của báo cáo ASR có sẵn: `eval/results/2026-11-03-asr-benchmark.md`.

```markdown
# SLM extraction benchmark — <YYYY-MM-DD>

## Setup
| Item | Value |   <- GPU, Ollama version, commit, PROMPT_VERSION, cases per layer, decoding options

## Metrics
<- one line per column used below (copy definitions from section 11 of eval/llm/HANDOFF.md)

## Results
### Round 1 — clean, first 30 cases, 16 models
| Model | Params | Size | case_ok | case_ok 95% CI | json_valid | nodule_size | physician_tirads | e2e_tr | constraint_ok | p50 s | tok/s | VRAM MB |
### Round 2 — shortlist, full layers
| Model | Layer | n | case_ok | case_ok 95% CI | e2e_tr | constraint_ok | lymph_fna | p50 s | p95 s | VRAM MB |
### Per-field accuracy (round 2, clean)
| Model | segment | composition | predominant | echogenicity | shape | margin | definition | echogenic_foci |

## Findings
<- 3–6 bullets: what separates good and bad models, ASR vs clean gap, common critical errors
   (read the critical_errors column of per_case.csv)

## Recommendation
<- 1 model for the app + 1 backup, with reasons; say whether it can fit GTX 1650 4 GB (size)

## Limitations
<- synthetic data from 3 cases / 1 physician; latency measured on <GPU>, not the target machine

## Reproduce
<- exact commands from section 7 and the commit used
```

Số liệu trong báo cáo lấy từ `summary.csv`. **Chỉ đưa vào các dòng có cùng `prompt` và
`complete = True`**, trừ bảng vòng 1, vốn chỉ chạy 30 ca nên ghi rõ "30/157".

### 8.3 Pull request

PR vào `develop` chỉ chứa đúng 1 file báo cáo ở 8.2. Phần mô tả PR nêu shortlist, model đề xuất,
và link file zip ở 8.1.

## 9. Tiêu chí nghiệm thu

- [ ] Đã đọc `docs/CONVENTIONS.md`; branch, commit và PR đúng quy ước.
- [ ] Mọi file dự đoán có cùng `PROMPT_VERSION` = `onto1.0-3def7143` (hoặc đúng giá trị người
      giao việc xác nhận) và chạy cùng một GPU, cùng một phiên bản Ollama.
- [ ] `ollama --version` là `0.40.15` (cài bằng `OLLAMA_VERSION=0.40.15`, mục 5) và được ghi
      trong `ENV.txt`.
- [ ] Vòng 1 có đủ 16 model × 30 ca; model nào thiếu thì có ghi lý do.
- [ ] Vòng 2: shortlist có `complete = True` ở cả 3 lớp (157 / 38 / 38 ca).
- [ ] Đã nộp zip và `ENV.txt` (8.1); báo cáo đủ các mục trong mẫu (8.2); PR vào `develop`.
- [ ] Không có thay đổi nào ngoài file báo cáo.

## 10. Xử lý sự cố

| Hiện tượng | Xử lý |
| --- | --- |
| Preflight in `PROMPT_VERSION` khác `onto1.0-3def7143` | Dừng lại, hỏi @thienphu7. Đây là dấu hiệu `develop` đã đổi prompt, schema hoặc ontology |
| `PROBLEM: not pulled: ...` | `ollama pull <tag>`. Pull lỗi lặp lại thì ghi vào `ENV.txt` rồi bỏ qua model đó |
| `PROBLEM: Ollama not reachable` | Chạy lại `nohup ollama serve > ollama.log 2>&1 &` |
| `PROBLEM: files generated from the ontology are stale` hoặc `gold ... no longer fits` | Code trên branch bị lệch. Không tự sửa, báo lại |
| `[model] skipped, Ollama could not run it` | Thường do thiếu VRAM. Ghi lại rồi tiếp tục; chạy lại sau với GPU lớn hơn nếu có |
| `stopped, Ollama failed` | Ollama đã tắt. Khởi động lại rồi chạy lại cùng lệnh; ca bị lỗi sẽ được chạy lại |
| Một ca chạy rất lâu (gần 900 giây) | Bình thường: model sinh không dừng, ca đó sẽ bị tính là lỗi của model |
| `score.py` cảnh báo `several prompt versions` hoặc `incomplete runs` | Chỉ so các dòng cùng `prompt` và `complete = True` |

## 11. Ý nghĩa các cột trong `summary.csv`

| Cột | Ý nghĩa |
| --- | --- |
| `case_ok` (+ `case_ok_ci`) | Tỉ lệ ca **không có lỗi nghiêm trọng** (khoảng tin cậy Wilson 95%). Lỗi nghiêm trọng gồm: JSON sai schema, sai kích thước thùy, sai số nốt trong một thùy, sai kích thước nốt, sai TI-RADS bác sĩ đọc, sai đánh giá hạch cần FNA. **Chỉ số chính** |
| `json_valid` | Tỉ lệ output đúng JSON schema |
| `lobe_size`, `nodule_count`, `nodule_size` | Độ đúng của kích thước thùy, số nốt mỗi thùy, kích thước nốt |
| `physician_tirads` | Độ đúng của mức TI-RADS mà bác sĩ đọc |
| `e2e_tr` | Đưa đặc điểm model trích xuất qua rule engine của app, rồi so mức TR tính ra với mức đúng |
| `constraint_ok` | Tỉ lệ nốt không tự tạo mâu thuẫn ACR (ví dụ "bọt biển" kèm "cao hơn rộng") |
| `lymph_fna`, `lymph_impression` | Đánh giá hạch: có hoặc không cần FNA, và loại đánh giá |
| `echotexture`, `nodule_<trường>` | Độ đúng của từng trường riêng lẻ |
| `latency_p50_s`, `latency_p95_s`, `tok_s` | Độ trễ mỗi ca (trung vị, p95) và tốc độ sinh token |
| `vram_mb`, `size_mb` | VRAM đã dùng và dung lượng model |
| `prompt`, `digest`, `n`, `expected`, `complete` | Phiên bản chạy, phiên bản trọng số, số ca đã chấm so với số ca cần chấm |

## 12. Liên hệ

Người giao việc: **@thienphu7**. Hỏi ngay khi gặp điều gì không khớp với tài liệu này, đặc biệt
là mục 10 dòng 1 và dòng 4.