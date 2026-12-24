# Manual test: ASR fine-tuning and clinical dictation scripts

Sixteen Vietnamese thyroid ultrasound dictation scripts grounded in the repository ontology
(`data/forms/tirads-acr-2017/ontology.yaml`, ACR TI-RADS 2017) and dictation lexicon
(`backend/app/domain/tirads/dictation/lexicon.py`). They are designed for voice-actor recording,
ASR error analysis (confusion pairs / WER / CER), log collection for fine-tuning, and
end-to-end extraction checks.

The file is organized into three suites:

1. **Part 1 (K01–K10):** Ten dictation scripts of varying length targeting specific ACR TI-RADS
   vocabulary, measurements, and known ASR acoustic confusions.
2. **Part 2 (C01–C03):** Three realistic live-examination simulations with patient/nurse
   dialogue, probe pauses, re-measurements, and out-of-order updates to the same nodule.
3. **Part 3 (P01–P03):** Three post-exam physician / medical secretary dictations with full
   structured findings and a concluding diagnosis recap (to verify no duplicate/phantom nodules).

## Recording and logging guidelines

- **Synthetic data only:** All cases below are synthetic; never mix real patient identifiers or
  recordings into Git.
- **Spoken numbers:** Readers may pronounce numbers naturally (e.g., `15 nhân 14` or `15 ích 14`,
  `29 phẩy 4` or `29 chấm 4`), while keeping the script text below as the reference ground truth.
- **Stage directions:** Bracketed cues `[...]` in Part 2 are performance/pause cues for the
  reader and are not spoken aloud.
- **Two-pass recommendation:** For long scripts (K07, K08, K10) and live exams (C01–C03),
  record one clear pass and one fast clinical-pace pass to expose VAD cuts and slurred terms.

---

## Summary matrix

| ID | Suite | Est. length | Clinical focus | Target terms / ASR challenges |
| --- | --- | --- | --- | --- |
| K01 | Part 1 | ~15 s | Normal thyroid | `thùy phải/trái`, `eo tuyến giáp`, `nhu mô đồng nhất`, `Doppler màu`, negated nodules/lymph |
| K02 | Part 1 | ~25 s | Cyst & spongiform (TR1) | `nang đơn thuần`, `trống âm`, `bọt biển`, `đuôi sao chổi lớn`, single-diameter > 20 mm |
| K03 | Part 1 | ~30 s | Mixed predominantly cystic (TR2) | `hỗn hợp nang đặc`, `chủ yếu là phần nang`, `đồng âm`, decimals and `nhân` separator |
| K04 | Part 1 | ~40 s | Large isoechoic solid nodule (TR3) | `tổ chức đặc`, `tăng âm`/`đồng âm`, `bờ đều`, `giới hạn rõ`, 3D size ≥ 25 mm, `FNA` |
| K05 | Part 1 | ~45 s | Subcapsular isthmus nodule (TR4) | `eo tuyến giáp`, `sát vỏ bao phía trước`, `giảm âm`, `bờ đa cung`, `bờ` vs `giới hạn` |
| K06 | Part 1 | ~50 s | High-suspicion + metastatic node (TR5) | `rất giảm âm`, `trục lớn vuông góc`, `bờ tua gai`, `xâm lấn phá vỡ vỏ bao`, `vi vôi hóa`, node groups |
| K07 | Part 1 | ~60 s | Chronic thyroiditis + non-mass lesions | `nhu mô giảm âm không đồng nhất`, `tăng tưới máu mạnh`, `dải/vùng giảm âm không tạo khối`, reactive vs indeterminate nodes |
| K08 | Part 1 | ~85 s | Multi-nodule bilateral (TR1/3/4/5) | 4 nodules in sequence, `1/3 trên/giữa/dưới`, additive foci (`vôi hóa thô` + `vôi hóa viền` + `vi vôi hóa`) |
| K09 | Part 1 | ~55 s | Post-lobectomy follow-up + comparison | `cắt thùy phải`, `giường tuyến giáp`, `mô giáp tồn dư`, `so với lần trước`, `nhóm VI` |
| K10 | Part 1 | ~75 s | Spoken stress test | Self-corrections (`TI-RADS 3 à nhầm 4`), `KT`, `không xác định thành phần do vôi hóa`, acoustic minimal pairs |
| C01 | Part 2 | ~90 s | Live routine screening (TR1 + TR3) | Patient onboarding/closing chatter, swallowing cue, re-measured size |
| C02 | Part 2 | ~150 s | Live suspicious exam (TR5 + TR4 + node) | Nurse chatter, history Q&A, returning to re-check capsule on N1, self-corrections |
| C03 | Part 2 | ~120 s | Live post-op + thyroiditis follow-up | Patient interruption mid-scan, non-mass vs real nodule, prior comparison |
| P01 | Part 3 | ~45 s | Post-exam secretary dictation (TR1/3/4) | Structured report + conclusion recap of 3 nodules (phantom-nodule check) |
| P02 | Part 3 | ~50 s | Post-exam terse physician dictation (TR5) | Brisk pace, `KT`, ETE + suspicious nodes, malignancy diagnosis recap |
| P03 | Part 3 | ~40 s | Post-exam total thyroidectomy follow-up | `cắt toàn bộ tuyến giáp`, remnant vs recurrence, indeterminate node + FNA/follow-up |

---

## Part 1 — Targeted ASR vocabulary and context scripts (K01–K10)

### K01 — Very short: Normal thyroid (negated findings)

- **Target terms:** `thùy phải`, `thùy trái`, `eo tuyến giáp`, `nhu mô đồng nhất`, `tưới máu bình thường`, `không thấy nhân`, `không thấy hạch bệnh lý`.

```text
Tuyến giáp nằm đúng vị trí, di động tốt theo nhịp nuốt. Thùy phải kích thước 15 nhân 14 nhân 42 mi li mét. Thùy trái kích thước 14 nhân 13 nhân 40 mi li mét. Bề dày eo tuyến giáp 3 phẩy 2 mi li mét. Nhu mô tuyến giáp hai thùy đồng nhất, không thấy nhân hay khối khu trú bất thường. Trên siêu âm Doppler màu tưới máu mô tuyến bình thường. Hạch cổ hai bên không thấy hạch bệnh lý. Kết luận: hình ảnh siêu âm tuyến giáp hiện tại bình thường.
```

Expected clinical extraction:
- **Gland:** Right `15 x 14 x 42 mm`, left `14 x 13 x 40 mm`, isthmus `3.2 mm`, `homogeneous`, `normal` vascularity, `mobility: true`.
- **Nodule count = 0.**
- **Lymph nodes:** Bilateral `normal`.

### K02 — Short: Simple cyst and spongiform nodule (TR1)

- **Target terms:** `nang đơn thuần`, `trống âm`, `xảo ảnh đuôi sao chổi lớn`, `dạng bọt biển`, `29 phẩy 4 mi li mét`, `TI-RADS 1`.

```text
Tuyến giáp hai thùy kích thước bình thường, nhu mô đồng nhất. Một phần ba dưới thùy phải có một nang đơn thuần, đường kính 29 phẩy 4 mi li mét, trống âm hoàn toàn, bên trong có vài chấm tăng âm kèm xảo ảnh đuôi sao chổi lớn, bờ đều, giới hạn rõ, phân loại TI-RADS 1. Một phần ba giữa thùy trái có một nhân dạng bọt biển, kích thước 12 phẩy 5 nhân 8 phẩy 3 mi li mét, trục lớn song song với bề mặt da, bờ đều, không có vi vôi hóa, phân loại TI-RADS 1. Không thấy hạch cổ bệnh lý hai bên.
```

Expected clinical extraction:
- **Gland:** Lobe sizes not dictated (null), `homogeneous`.
- **Nodule 1 (right, lower):** `cystic`, `anechoic`, `29.4 mm`, `smooth`, `well_defined`, `large_comet_tail` → **TR1 (0 pts)**.
- **Nodule 2 (left, middle):** `spongiform`, `12.5 x 8.3 mm`, `wider_than_tall`, `smooth`, `none` → **TR1 (0 pts)**; spongiform scores 0 and no other category is added.
- **Lymph nodes:** Bilateral `normal`.

### K03 — Short: Mixed predominantly cystic nodule (TR2)

- **Target terms:** `nhân hỗn hợp nang đặc`, `chủ yếu là phần nang`, `đồng âm`, `không có vi vôi hóa`, `TI-RADS 2`.

```text
Thùy phải tuyến giáp nhu mô đồng nhất. Tại một phần ba giữa thùy phải có một nhân hỗn hợp nang đặc, chủ yếu là phần nang, phần tổ chức đặc đồng âm với nhu mô tuyến, kích thước 16 phẩy 8 nhân 11 phẩy 2 nhân 14 phẩy 5 mi li mét. Trục lớn song song với bề mặt da, bờ đều, giới hạn rõ, có xảo ảnh đuôi sao chổi lớn, không có vi vôi hóa, phân loại TI-RADS 2. Thùy trái không thấy tổn thương khu trú. Bề dày eo tuyến 2 phẩy 8 mi li mét. Hạch cổ hai bên không thấy hạch bất thường.
```

Expected clinical extraction:
- **Gland:** Isthmus `2.8 mm`, `homogeneous` (right lobe only dictated).
- **Nodule 1 (right, middle):** `mixed_cystic_solid`, `predominant: cystic`, `isoechoic`, `16.8 x 11.2 x 14.5 mm`, `wider_than_tall`, `smooth`, `well_defined`, `large_comet_tail` → **TR2 (2 pts)**.
- **Lymph nodes:** Bilateral `normal`.

### K04 — Medium: Large isoechoic/hyperechoic solid nodule (TR3, FNA threshold)

- **Target terms:** `tổ chức đặc`, `đồng âm`, `tăng âm`, `trục lớn song song với bề mặt da`, `bờ đều`, `ranh giới rõ`, `ACR TI-RADS 3`, `chọc hút tế bào kim nhỏ FNA`.

```text
Tuyến giáp hai thùy kích thước hơi to, bề dày eo tuyến giáp 4 phẩy 1 mi li mét, nhu mô tuyến đồng nhất. Tại một phần ba dưới thùy trái có một nhân đặc, đồng âm, một số vùng hơi tăng âm so với nhu mô tuyến xung quanh. Kích thước nhân 28 phẩy 5 nhân 21 phẩy 4 nhân 17 phẩy 2 mi li mét. Nhân có trục lớn song song với bề mặt da, bờ đều, ranh giới rõ, không thấy vôi hóa hay nốt tăng âm bên trong. Doppler màu thấy tăng sinh mạch nhẹ quanh nhân. Phân loại ACR TI-RADS 3. Thùy phải không thấy nhân khu trú. Hạch cổ hai bên không thấy hạch bệnh lý. Kết luận: nhân đặc thùy trái tuyến giáp TI-RADS 3, kích thước lớn trên 25 mi li mét, đề nghị chọc hút tế bào kim nhỏ FNA.
```

Expected clinical extraction:
- **Gland:** Lobe sizes not dictated (null), isthmus `4.1 mm`, `homogeneous`. Gland vascularity not dictated (null): the Doppler sentence is about flow around the nodule, not the gland.
- **Nodule 1 (left, lower):** `solid`, `isoechoic` (parts slightly hyperechoic, also 1 pt), `28.5 x 21.4 x 17.2 mm`, `wider_than_tall`, `smooth`, `well_defined`, `none` → **TR3 (3 pts)**, FNA (≥ 25 mm).
- **Lymph nodes:** Bilateral `normal`.

### K05 — Medium: Hypoechoic isthmus nodule near capsule (TR4, department FNA rule F02)

- **Target terms:** `eo tuyến giáp`, `sát vỏ bao phía trước`, `giảm âm`, `bờ đa cung`, `giới hạn không rõ`, `TI-RADS 4`.

```text
Tuyến giáp kích thước bình thường, nhu mô hai thùy hơi không đồng nhất. Tại vùng eo tuyến giáp lệch phải, vị trí sát vỏ bao phía trước, có một nhân đặc giảm âm, kích thước 9 phẩy 6 nhân 6 phẩy 4 nhân 8 phẩy 2 mi li mét. Trục lớn song song với bề mặt da, bờ đa cung, giới hạn không rõ, không thấy vi vôi hóa, không thấy xâm lấn ra ngoài tuyến giáp. Phân loại TI-RADS 4. Ngoài ra ở cực trên thùy phải có một nang nhỏ đường kính 4 phẩy 5 mi li mét, trống âm, bờ đều, TI-RADS 1. Hạch cổ hai bên chưa phát hiện hạch bệnh lý. Kết luận: nhân đặc giảm âm eo tuyến giáp sát vỏ bao phía trước, TI-RADS 4, cân nhắc chọc hút tế bào kim nhỏ.
```

Expected clinical extraction:
- **Gland:** `heterogeneous`.
- **Nodule 1 (isthmus, right of midline, subcapsular anterior):** `solid`, `hypoechoic`, `9.6 x 6.4 x 8.2 mm`, `wider_than_tall`, margin `lobulated`, definition `ill_defined`, `none` → **TR4 (6 pts)**, FNA under department rule F02. "Không thấy xâm lấn ra ngoài tuyến giáp" is negated: margin is NOT `extrathyroidal_extension`.
- **Nodule 2 (right, upper pole):** `cystic`, `anechoic`, `4.5 mm`, `smooth` → **TR1 (0 pts)**.
- **Lymph nodes:** Bilateral `normal`.

### K06 — Medium: High-suspicion nodule with ETE and suspicious lymph nodes (TR5)

- **Target terms:** `rất giảm âm`, `kém âm hơn cơ trước giáp`, `trục lớn vuông góc với bề mặt da`, `bờ không đều dạng tua gai`, `xâm lấn phá vỡ vỏ bao`, `nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn`, `vi vôi hóa`, `TI-RADS 5`, `mất cấu trúc rốn hạch`, `nghi hạch di căn`.

```text
Thùy phải kích thước 16 nhân 15 nhân 44 mi li mét, thùy trái 15 nhân 14 nhân 41 mi li mét, bề dày eo 3 phẩy 5 mi li mét. Một phần ba giữa thùy phải, sát bao giáp phía sau, có một nhân tổ chức đặc, rất giảm âm, kém âm hơn cả cơ trước giáp. Kích thước nhân 11 phẩy 2 nhân 13 phẩy 8 nhân 12 phẩy 4 mi li mét. Nhân có trục lớn vuông góc với bề mặt da, bờ không đều dạng tua gai, có dấu hiệu xâm lấn phá vỡ vỏ bao tuyến giáp phía sau. Bên trong nhân có nhiều nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn, nghĩ tới vi vôi hóa. Phân loại TI-RADS 5. Vùng cổ phải nhóm ba và nhóm bốn có hai hạch giảm âm hình tròn, kích thước lớn nhất 10 phẩy 5 nhân 8 phẩy 2 mi li mét, mất cấu trúc rốn hạch, bên trong có chấm vi vôi hóa và tăng sinh mạch hỗn loạn, nghi hạch di căn. Vùng cổ trái không thấy hạch bệnh lý.
```

Expected clinical extraction:
- **Gland:** Right `16 x 15 x 44 mm`, left `15 x 14 x 41 mm`, isthmus `3.5 mm`.
- **Nodule 1 (right, middle, subcapsular posterior):** `solid`, `very_hypoechoic`, `11.2 x 13.8 x 12.4 mm`, `taller_than_wide`, `extrathyroidal_extension`, `punctate_echogenic_foci` → **TR5 (14 pts)**, FNA.
- **Lymph nodes:** Right `suspicious` (groups III–IV, two nodes, max `10.5 x 8.2 mm`, round, loss of hilum, punctate foci, chaotic vascularity); Left `normal`.

### K07 — Long: Chronic thyroiditis, non-mass lesions, and reactive/indeterminate nodes

- **Target terms:** `nhu mô hai thùy giảm âm không đồng nhất`, `tăng tưới máu mạnh`, `dải giảm âm không tạo khối`, `vùng giảm âm không tạo khối`, `hạch viêm phản ứng`, `cần phân biệt hạch viêm và hạch bệnh lý`.

```text
Tuyến giáp hai thùy to lan tỏa. Thùy phải kích thước 22 nhân 19 nhân 52 mi li mét. Thùy trái kích thước 21 nhân 18 nhân 50 mi li mét. Bề dày eo tuyến giáp 6 phẩy 8 mi li mét. Nhu mô hai thùy giảm âm không đồng nhất, có nhiều dải xơ tăng âm đan xen. Trên siêu âm Doppler màu thấy tăng tưới máu mạnh lan tỏa toàn bộ nhu mô tuyến. Tại một phần ba giữa thùy phải có một dải giảm âm không tạo khối, kích thước khoảng 12 nhân 4 mi li mét, bờ không rõ, giới hạn không rõ. Tại một phần ba dưới thùy trái có một vùng giảm âm không tạo khối, kích thước 15 nhân 9 mi li mét, bờ không rõ, không có vi vôi hóa. Không thấy nhân khu trú thực sự nào cần phân loại TI-RADS. Hạch cổ bên trái nhóm hai và nhóm ba có vài hạch hình bầu dục, kích thước lớn nhất 14 nhân 5 mi li mét, còn rõ cấu trúc rốn hạch, nghĩ tới hạch viêm phản ứng. Hạch cổ bên phải nhóm bốn có một hạch kích thước 9 nhân 7 mi li mét, rốn hạch không rõ, cần phân biệt hạch viêm và hạch bệnh lý. Kết luận: hình ảnh theo dõi viêm tuyến giáp mạn tính, kèm các vùng và dải giảm âm không tạo khối.
```

Expected clinical extraction:
- **Gland:** Right `22 x 19 x 52 mm`, left `21 x 18 x 50 mm`, isthmus `6.8 mm`, `hypo_heterogeneous`, `markedly_increased` vascularity.
- **Non-mass lesion 1 (right, middle):** `hypoechoic_band`, `12 x 4 mm`, margin `ill_defined`, definition `ill_defined` — NOT in `nodules`, no TI-RADS.
- **Non-mass lesion 2 (left, lower):** `hypoechoic_area`, `15 x 9 mm`, margin `ill_defined`, no microcalcification — NOT in `nodules`, no TI-RADS.
- **Nodule count = 0.**
- **Lymph nodes:** Left `reactive` (groups II–III, max `14 x 5 mm`, oval, preserved hilum); Right `indeterminate` (group IV, `9 x 7 mm`, hilum not clear).

### K08 — Long: Bilateral multinodular thyroid (4 nodules: TR1, TR3, TR4, TR5)

- **Target terms:** `nhân thứ nhất/hai/ba/tư`, `rải rác hai thùy`, `1/3 trên/giữa/dưới`, `đuôi sao chổi lớn`, `vôi hóa thô`, `vôi hóa viền`, additive `vôi hóa thô` + `vi vôi hóa`.

```text
Tuyến giáp hai thùy kích thước bình thường, bề dày eo tuyến 3 phẩy 6 mi li mét, nhu mô hơi không đồng nhất, tưới máu bình thường, có nhiều nhân rải rác hai thùy.
Nhân thứ nhất ở một phần ba trên thùy phải là nang đơn thuần, trống âm, kích thước 7 phẩy 5 nhân 5 phẩy 2 mi li mét, bờ đều, có xảo ảnh đuôi sao chổi lớn, phân loại TI-RADS 1.
Nhân thứ hai ở một phần ba giữa thùy phải là nhân hỗn hợp nang đặc, chủ yếu tổ chức đặc, phần đặc đồng âm, kích thước 18 phẩy 4 nhân 12 phẩy 6 nhân 15 phẩy 0 mi li mét, trục lớn song song bề mặt da, bờ đều, giới hạn rõ, bên trong có một nốt vôi hóa thô, phân loại TI-RADS 3.
Nhân thứ ba ở một phần ba dưới thùy trái là nhân đặc giảm âm, kích thước 14 phẩy 2 nhân 10 phẩy 8 nhân 12 phẩy 1 mi li mét, trục lớn song song với bề mặt da, bờ đều, giới hạn rõ, có vôi hóa viền không liên tục, phân loại TI-RADS 4.
Nhân thứ tư ở một phần ba trên thùy trái, sát bao tuyến phía trước, là nhân đặc giảm âm, kích thước 8 phẩy 4 nhân 9 phẩy 8 nhân 9 phẩy 0 mi li mét, trục lớn vuông góc với bề mặt da, bờ không đều, bên trong có cả vôi hóa thô và nhiều chấm tăng âm lấm tấm dạng vi vôi hóa, phân loại TI-RADS 5.
Hạch cổ hai bên không thấy hạch bệnh lý.
```

Expected clinical extraction:
- **Gland:** Isthmus `3.6 mm`, `heterogeneous`, `normal` vascularity.
- **Nodule count = 4:**
  - N1 (right, upper): `cystic`, `anechoic`, `7.5 x 5.2 mm`, `smooth`, `large_comet_tail` → **TR1 (0 pts)**.
  - N2 (right, middle): `mixed_cystic_solid`, `predominant: solid`, `isoechoic`, `18.4 x 12.6 x 15.0 mm`, `wider_than_tall`, `smooth`, `well_defined`, `macrocalcifications` → **TR3 (3 pts)**, follow-up (≥ 15 mm).
  - N3 (left, lower): `solid`, `hypoechoic`, `14.2 x 10.8 x 12.1 mm`, `wider_than_tall`, `smooth`, `well_defined`, `peripheral_calcifications` → **TR4 (6 pts)**, follow-up (≥ 10 mm, < 15 mm).
  - N4 (left, upper, subcapsular anterior): `solid`, `hypoechoic`, `8.4 x 9.8 x 9.0 mm`, `taller_than_wide`, `irregular`, `macrocalcifications` + `punctate_echogenic_foci` → **TR5 (13 pts)**, FNA under department rule F01 (ACR alone: follow-up, < 10 mm).
- **Lymph nodes:** Bilateral `normal`.

### K09 — Medium-long: Post-lobectomy follow-up with prior comparison

- **Target terms:** `đã phẫu thuật cắt thùy phải`, `giường tuyến giáp`, `không còn mô giáp tồn dư`, `so với kết quả siêu âm lần trước`, `tăng kích thước`, `nhóm sáu`.

```text
Bệnh nhân tiền sử đã phẫu thuật cắt thùy phải tuyến giáp. Kiểm tra giường tuyến giáp bên phải hiện tại không còn mô giáp tồn dư, không thấy khối tái phát bất thường tại giường tuyến giáp. Thùy trái còn lại kích thước 15 nhân 14 nhân 43 mi li mét, nhu mô đồng nhất, tưới máu bình thường. Tại một phần ba giữa thùy trái có một nhân đặc giảm âm, kích thước 13 phẩy 5 nhân 9 phẩy 4 nhân 11 phẩy 2 mi li mét, trục lớn song song với bề mặt da, bờ đều, giới hạn rõ, không có vi vôi hóa, phân loại TI-RADS 4. So với kết quả siêu âm lần trước cách đây 6 tháng, nhân thùy trái có xu hướng tăng nhẹ kích thước, lần trước đo được 11 nhân 8 mi li mét. Vùng cổ khoang trung tâm nhóm sáu và hạch cổ hai bên hiện chưa thấy hạch bệnh lý. Kết luận: sau cắt thùy phải tuyến giáp không thấy tổn thương tái phát tại giường tuyến giáp; nhân đặc thùy trái TI-RADS 4 tăng kích thước so với lần trước.
```

Expected clinical extraction:
- **Post-op:** `right_lobectomy`, right bed `remnant: none`, no recurrence.
- **Gland (left lobe):** `15 x 14 x 43 mm`, `homogeneous`, `normal` vascularity.
- **Nodule 1 (left, middle):** `solid`, `hypoechoic`, `13.5 x 9.4 x 11.2 mm`, `wider_than_tall`, `smooth`, `well_defined`, `none` → **TR4 (4 pts)**, follow-up (≥ 10 mm, < 15 mm).
- **Comparison:** grown vs prior `11 x 8 mm` six months ago.
- **Lymph nodes:** Bilateral and central group VI `normal`.

### K10 — Long: Spoken stress test (self-corrections, abbreviations, minimal pairs)

- **Target terms:** `không xác định thành phần do vôi hóa`, `không đánh giá được hồi âm`, `Ca tê`/`KT`, `TI-RADS 3, à nhầm, TI-RADS 4`, rapid contrast of `đồng âm`/`giảm âm`/`trống âm`/`vôi hóa viền`/`vi vôi hóa`.

```text
Tuyến giáp hai thùy kích thước bình thường, nhu mô không đồng nhất, bề dày eo 3 phẩy 0 mi li mét.
Thùy phải một phần ba giữa có một nhân không xác định thành phần do vôi hóa viền dày tạo bóng cản âm mạnh phía sau, không đánh giá được hồi âm bên trong. Ca tê 12 phẩy 4, à không, 14 phẩy 2 nhân 11 phẩy 6 nhân 12 phẩy 8 mi li mét. Trục lớn song song bề mặt da, bờ đều, phân loại TI-RADS 3, à nhầm, TI-RADS 4.
Một nhân khác ở cực dưới thùy phải là nhân đặc giảm âm, KT 7 phẩy 8 nhân 6 phẩy 2 mi li mét, trục song song, bờ không đều, có vài nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn, phân loại TI-RADS 5.
Thùy trái rải rác hai đến ba nang keo nhỏ, nang lớn nhất ở một phần ba trên đường kính 5 phẩy 4 mi li mét, trống âm, bờ đều, bên trong có chấm tăng âm kèm đuôi sao chổi lớn, TI-RADS 1.
Ngoài ra một phần ba dưới thùy trái có một nhân đặc đồng âm, kích thước 9 phẩy 5 nhân 7 phẩy 0 mi li mét, trục lớn song song với bề mặt da, bờ đều, ranh giới rõ, không vôi hóa, TI-RADS 3.
Tóm lại: thùy phải có nhân vôi hóa viền TI-RADS 4 và nhân giảm âm vi vôi hóa TI-RADS 5; thùy trái có nhân đồng âm TI-RADS 3 và các nang keo TI-RADS 1. Hạch cổ hai bên không thấy hạch bệnh lý.
```

Expected clinical extraction:
- **Gland:** Isthmus `3.0 mm`, `heterogeneous`.
- **Nodule count = 4** (the "Tóm lại" recap must not create phantom nodules):
  - N1 (right, middle): `indeterminate_calcification`, echogenicity `indeterminate`, `14.2 x 11.6 x 12.8 mm` (corrected from `12.4`), `wider_than_tall`, `smooth`, `peripheral_calcifications` → **TR4 (5 pts)**; dictated TR4 (corrected from TR3); follow-up (≥ 10 mm, < 15 mm).
  - N2 (right, lower pole): `solid`, `hypoechoic`, `7.8 x 6.2 mm`, `wider_than_tall`, `irregular`, `punctate_echogenic_foci` → **TR5 (9 pts)**, FNA under department rule F01 (ACR alone: follow-up, ≥ 5 mm).
  - N3 (left, upper): the largest of 2–3 colloid cysts, `cystic`, `anechoic`, `5.4 mm`, `smooth`, `large_comet_tail` → **TR1 (0 pts)**. The other, unmeasured cysts are not separate nodules.
  - N4 (left, lower): `solid`, `isoechoic`, `9.5 x 7.0 mm`, `wider_than_tall`, `smooth`, `well_defined`, `none` → **TR3 (3 pts)**, no follow-up (< 15 mm).
- **Lymph nodes:** Bilateral `normal`.

---

## Part 2 — Realistic live clinical examination simulations (C01–C03)

### C01 — Routine screening exam (TR1 + TR3, patient dialogue, re-measurement)

```text
[Giọng tự nhiên, nói với bệnh nhân]
Chào em, em nằm lên giường giúp anh nhé. Kéo nhẹ cổ áo xuống một chút... đúng rồi, kê cái gối này dưới vai, hơi ngửa cổ ra sau cho thoải mái nhé.

[Ngừng 2 giây — bôi gel]
Gel hơi lạnh một chút nha em. Đợt này đi khám sức khỏe định kỳ hay thấy cổ có gì bất thường không?

[Vai bệnh nhân, tùy chọn: "Dạ em đi khám tổng quát thôi bác sĩ, thi thoảng hơi nuốt vướng một xíu."]

[Bắt đầu quét đầu dò — giọng trầm xuống, đọc nhanh vừa quét vừa nói]
Ừ rồi, thả lỏng cổ nhé, đừng gồng... Tuyến giáp nằm đúng vị trí. Em nuốt nước bọt một cái nào... ừ, di động tốt theo nhịp nuốt.

[Ngừng 2 giây — đo thùy phải]
Thùy phải kích thước... để xem... 16 nhân 14 nhân 43 mi li mét. Nhu mô đồng nhất. Ở một phần ba dưới thùy phải có một cái nang nhỏ, nang đơn thuần, trống âm hoàn toàn, đường kính 8 phẩy 5 mi li mét, bờ đều, bên trong có chấm tăng âm kèm đuôi sao chổi lớn. Cái này TI-RADS 1, lành tính thôi.

[Di chuyển đầu dò qua eo và thùy trái, ngừng 2 giây]
Bề dày eo tuyến giáp 3 phẩy 2 mi li mét. Thùy trái kích thước 15 nhân 13 nhân 41 mi li mét.

[Dừng lại, tập trung vào nhân thùy trái]
Ồ, ở một phần ba giữa thùy trái có một nhân đây này... Nhân đặc, đồng âm với nhu mô tuyến. Để anh cắt ngang đo lại cho chuẩn nhé... kích thước 17 phẩy 8... à không, kéo hết mép này là 18 phẩy 4, nhân 12 phẩy 6, mặt cắt dọc là 15 phẩy 2 mi li mét. Trục lớn song song với bề mặt da, bờ đều, giới hạn rõ, không thấy vi vôi hóa.

[Bật Doppler màu, ngừng 1 giây]
Doppler màu tưới máu mô tuyến bình thường, nhân này không tăng sinh mạch. Phân loại ACR TI-RADS 3.

[Quét hai bên cổ, ngừng 2 giây]
Kiểm tra hạch cổ hai bên... bên phải sạch, bên trái cũng không thấy hạch bệnh lý.

[Quay lại nói với bệnh nhân, giọng rõ và chậm hơn]
Xong rồi em nhé, em lau cổ rồi ngồi dậy đi. Thùy trái của em có một nhân nhỏ khoảng 18 mi li, hình ảnh hướng tới lành tính, TI-RADS 3, chưa cần chọc tế bào đâu, chỉ cần theo dõi siêu âm lại sau 1 năm là được nhé. Em ra ngoài ngồi chờ nhận phiếu kết quả nha.
```

Expected clinical extraction (ignoring patient dialogue):
- **Gland:** Right `16 x 14 x 43 mm`, left `15 x 13 x 41 mm`, isthmus `3.2 mm`, `homogeneous`, `normal` vascularity, `mobility: true`.
- **Nodule 1 (right, lower):** `cystic`, `anechoic`, `8.5 mm`, `smooth`, `large_comet_tail` → **TR1 (0 pts)**.
- **Nodule 2 (left, middle):** `solid`, `isoechoic`, `18.4 x 12.6 x 15.2 mm` (corrected from `17.8`), `wider_than_tall`, `smooth`, `well_defined`, `none` → **TR3 (3 pts)**.
- **Lymph nodes:** Bilateral `normal`.

### C02 — Complex suspicious exam (TR5 + TR4 + metastatic node, nurse chatter, return to N1)

```text
[Nói với điều dưỡng]
Lan ơi, mở hồ sơ bệnh nhân kế tiếp giúp anh nhé, anh quét luôn đây.

[Nói với bệnh nhân]
Chị nằm ngửa, hơi ưỡn cổ lên một chút nha chị. Trước giờ chị có từng siêu âm tuyến giáp hay gia đình có ai bị ung thư tuyến giáp không?

[Vai bệnh nhân, tùy chọn: "Dạ không bác sĩ, mấy tháng nay em thấy cổ hơi tức nên đi kiểm tra."]

[Bắt đầu quét, giọng tập trung]
Rồi chị nằm yên, hạn chế nuốt một xíu nhé... Tuyến giáp kích thước bình thường, bề dày eo tuyến 3 phẩy 8 mi li mét, nhu mô hai thùy hơi không đồng nhất.

[Phát hiện nhân thùy phải — đọc ngắt quãng theo thao tác đông hình trên máy]
Ở một phần ba giữa thùy phải có một nhân... ừm... nhân tổ chức đặc, rất giảm âm, kém âm hơn cả cơ trước giáp. Để anh đo lại... mặt cắt ngang 10 phẩy 8... khoan, lấy đúng bờ ngoài là 11 phẩy 2 nhân 13 phẩy 6, mặt cắt dọc 12 phẩy 4 mi li mét. Trục lớn vuông góc với bề mặt da, bờ không đều dạng tua gai. Bên trong có khá nhiều nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn, nghĩ tới vi vôi hóa.

[Nói với điều dưỡng]
Em lưu giùm anh hai hình mặt cắt ngang với dọc của nhân thùy phải nhé.

[Di chuyển sang vùng eo tuyến]
Qua vùng eo tuyến giáp lệch trái... chỗ này cũng có một nhân nhỏ sát vỏ bao phía trước. Nhân đặc, giảm âm, KT 8 phẩy 6 nhân 5 phẩy 4 nhân 7 phẩy 2 mi li mét. Trục lớn song song bề mặt da, bờ đa cung, giới hạn không rõ, không có vi vôi hóa. Nhân ở eo này phân loại TI-RADS 4. Thùy trái nhu mô không thấy nhân nào thêm.

[Quay lại kiểm tra nhân thùy phải ban nãy — cập nhật lại nốt cũ]
Khoan đã, để anh quay lại xem kỹ bờ sau của nhân thùy phải lúc nãy xem có phá vỡ vỏ bao không... Ừ, nhân nằm sát vỏ bao phía sau, có tiếp xúc bao giáp nhưng chưa thấy phá vỡ vỏ bao hay xâm lấn ra ngoài tuyến giáp. Nhân thùy phải này phân loại TI-RADS 5 nhé.

[Quét dọc bó mạch cảnh hai bên, ngừng 2 giây]
Giờ quét hạch cổ hai bên... bên trái không thấy hạch bệnh lý. Bên phải... ờ... vùng cổ phải nhóm bốn có một hạch giảm âm, kích thước 11 nhân 8 phẩy 5 mi li mét, hình tròn, mất cấu trúc rốn hạch, bên trong có vài chấm vi vôi hóa. Bật Doppler lên xem... có tăng sinh mạch hỗn loạn trong hạch. Cái này nghi hạch di căn.

[Nói với bệnh nhân, giọng điềm tĩnh]
Rồi xong rồi chị lau cổ đi nhé. Của chị bên thùy phải và eo tuyến có hai nhân cần kiểm tra kỹ hơn, kèm theo một hạch bên cổ phải. Lát nữa bác sĩ lâm sàng sẽ tư vấn làm chọc hút tế bào kim nhỏ FNA cả nhân và hạch để xác định chính xác cho chị nhé.
```

Expected clinical extraction:
- **Gland:** Isthmus `3.8 mm`, `heterogeneous`.
- **Nodule 1 (right, middle, subcapsular posterior):** `solid`, `very_hypoechoic`, `11.2 x 13.6 x 12.4 mm`, `taller_than_wide`, `irregular` (no extrathyroidal extension), `punctate_echogenic_foci` → **TR5 (13 pts)**, FNA.
- **Nodule 2 (isthmus, subcapsular anterior):** `solid`, `hypoechoic`, `8.6 x 5.4 x 7.2 mm`, `wider_than_tall`, margin `lobulated`, definition `ill_defined`, `none` → **TR4 (6 pts)**, FNA under department rule F02.
- **Lymph nodes:** Right `suspicious` (group IV, `11 x 8.5 mm`, round, loss of hilum, punctate foci, hypervascular); Left `normal`.

### C03 — Post-lobectomy and chronic thyroiditis follow-up (patient interruption, non-mass lesion)

```text
[Nói với bệnh nhân]
Chú nằm ngửa lên giúp cháu nhé. Chú mổ cắt thùy trái tuyến giáp được hai năm rồi đúng không chú? Chú đưa cháu mượn tờ siêu âm lần trước để đối chiếu nhé.

[Ngừng 2 giây — đọc giấy cũ rồi bắt đầu quét]
Bệnh nhân tiền sử đã phẫu thuật cắt thùy trái tuyến giáp. Kiểm tra giường tuyến giáp bên trái hiện tại không còn mô giáp tồn dư, không thấy khối tái phát bất thường tại giường tuyến giáp.

[Quét sang thùy phải]
Thùy phải còn lại kích thước 18 nhân 16 nhân 46 mi li mét. Nhu mô thùy phải giảm âm không đồng nhất, có vài dải xơ nhẹ. Trên Doppler màu thấy tăng tưới máu nhẹ mô tuyến.

[Vai bệnh nhân hỏi chen, tùy chọn: "Bác sĩ ơi cái nhân cũ bên phải của tôi có to lên không?"]

[Bác sĩ đáp nhanh rồi đọc tiếp]
Dạ chú đợi cháu một xíu cháu đang đo đây ạ... Ở một phần ba trên thùy phải có một vùng giảm âm không tạo khối, kích thước 10 nhân 6 mi li mét, bờ không rõ, cái này là vùng viêm giáp thôi, không phải nhân.

[Di chuyển xuống cực dưới thùy phải]
Còn đây, tại một phần ba dưới thùy phải có một nhân hỗn hợp nang đặc, chủ yếu là phần nang, phần tổ chức đặc đồng âm. Kích thước 14 phẩy 5 nhân 10 phẩy 2 nhân 12 phẩy 0 mi li mét. Trục lớn song song với bề mặt da, bờ đều, giới hạn rõ, có xảo ảnh đuôi sao chổi lớn, phân loại TI-RADS 2. So với kết quả siêu âm lần trước kích thước 14 nhân 10 mi li mét thì nhân hầu như không thay đổi kích thước.

[Quét hạch cổ hai bên]
Hạch cổ bên phải nhóm hai và nhóm ba có vài hạch hình bầu dục, kích thước lớn nhất 12 nhân 4 phẩy 5 mi li mét, còn rõ cấu trúc rốn hạch, nghĩ tới hạch viêm phản ứng. Hạch cổ bên trái và khoang trung tâm không thấy hạch bệnh lý.

[Nói với bệnh nhân]
Dạ ổn rồi chú ạ, giường mổ bên trái sạch sẽ không có tái phát, còn nhân nang bên phải kích thước vẫn y như lần trước, lành tính thôi chú yên tâm nhé.
```

Expected clinical extraction:
- **Post-op:** `left_lobectomy`, left bed `remnant: none`, no recurrence.
- **Gland (right lobe):** `18 x 16 x 46 mm`, `hypo_heterogeneous`, `increased` vascularity.
- **Non-mass lesion (right, upper):** `hypoechoic_area`, `10 x 6 mm`, `ill_defined` — NOT in `nodules`, no TI-RADS.
- **Nodule 1 (right, lower):** `mixed_cystic_solid`, `predominant: cystic`, `isoechoic`, `14.5 x 10.2 x 12.0 mm`, `wider_than_tall`, `smooth`, `well_defined`, `large_comet_tail` → **TR2 (2 pts)**; stable vs prior `14 x 10 mm`.
- **Lymph nodes:** Right `reactive` (groups II–III, max `12 x 4.5 mm`, oval, preserved hilum); Left and central `normal`.

---

## Part 3 — Post-exam physician / secretary dictations (P01–P03)

### P01 — Structured secretary dictation (3 bilateral nodules: TR4, TR3, TR1 + conclusion recap)

```text
Mô tả siêu âm tuyến giáp. Tuyến giáp nằm đúng vị trí, di động tốt theo nhịp nuốt. Thùy phải kích thước 17 nhân 15 nhân 44 mi li mét. Thùy trái kích thước 16 nhân 14 nhân 42 mi li mét. Bề dày eo tuyến giáp 3 phẩy 5 mi li mét. Nhu mô hai thùy đồng nhất, trên Doppler màu tưới máu mô tuyến bình thường.

Tại một phần ba giữa thùy phải có một nhân đặc giảm âm, kích thước 16 phẩy 2 nhân 11 phẩy 4 nhân 13 phẩy 8 mi li mét, trục lớn song song với bề mặt da, bờ đều, giới hạn rõ, bên trong có vôi hóa thô, phân loại ACR TI-RADS 4.

Tại một phần ba dưới thùy trái có một nhân đặc đồng âm, kích thước 19 phẩy 5 nhân 13 phẩy 0 nhân 15 phẩy 4 mi li mét, trục lớn song song bề mặt da, bờ đều, ranh giới rõ, không có vi vôi hóa, phân loại ACR TI-RADS 3. Ngoài ra một phần ba trên thùy trái có một nang đơn thuần đường kính 6 phẩy 4 mi li mét, trống âm, bờ đều, có xảo ảnh đuôi sao chổi lớn, phân loại TI-RADS 1.

Hạch cổ hai bên không thấy hạch bệnh lý.

Kết luận: Đa nhân hai thùy tuyến giáp. Nhân đặc thùy phải phân loại TI-RADS 4 kích thước trên 15 mi li mét, đề nghị chọc hút tế bào kim nhỏ FNA. Nhân đặc thùy trái TI-RADS 3, đề nghị theo dõi siêu âm định kỳ sau 1, 3 và 5 năm. Nang đơn thuần nhỏ thùy trái TI-RADS 1.
```

Expected clinical extraction:
- **Gland:** Right `17 x 15 x 44 mm`, left `16 x 14 x 42 mm`, isthmus `3.5 mm`, `homogeneous`, `normal` vascularity.
- **Nodule count = 3** (conclusion recap must not create phantom nodules):
  - N1 (right, middle): `solid`, `hypoechoic`, `16.2 x 11.4 x 13.8 mm`, `wider_than_tall`, `smooth`, `well_defined`, `macrocalcifications` → **TR4 (5 pts)**, FNA.
  - N2 (left, lower): `solid`, `isoechoic`, `19.5 x 13.0 x 15.4 mm`, `wider_than_tall`, `smooth`, `well_defined`, `none` → **TR3 (3 pts)**, follow-up.
  - N3 (left, upper): `cystic`, `anechoic`, `6.4 mm`, `smooth`, `large_comet_tail` → **TR1 (0 pts)**.
- **Lymph nodes:** Bilateral `normal`.

### P02 — Brisk physician summary dictation (TR5 with ETE + metastatic nodes)

```text
Đọc kết quả siêu âm tuyến giáp. Tuyến giáp kích thước hai thùy bình thường, bề dày eo 3 phẩy 4 mi li mét, nhu mô đồng nhất, tưới máu bình thường.

Một phần ba giữa thùy trái, vị trí sát vỏ bao phía trước, có một nhân tổ chức đặc, rất giảm âm, KT 13 phẩy 4 nhân 15 phẩy 2 nhân 14 phẩy 0 mi li mét. Nhân có trục lớn vuông góc với bề mặt da, bờ không đều, xâm lấn phá vỡ vỏ bao tuyến giáp phía trước. Bên trong nhân có nhiều nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn dạng vi vôi hóa. Phân loại TI-RADS 5. Thùy phải không thấy tổn thương khu trú.

Vùng cổ trái nhóm ba và nhóm bốn có vài hạch giảm âm, hạch lớn nhất kích thước 12 phẩy 5 nhân 9 phẩy 0 mi li mét, hình tròn, mất cấu trúc rốn hạch, bên trong có chấm vi vôi hóa và vùng hoại tử dạng nang, Doppler màu tăng sinh mạch, nghi hạch di căn. Vùng cổ phải không thấy hạch bệnh lý.

Chẩn đoán kết luận: Nhân đặc thùy trái tuyến giáp phân loại ACR TI-RADS 5, theo dõi ung thư tuyến giáp có dấu hiệu xâm lấn ngoài tuyến giáp, kèm hạch cổ trái nhóm ba nhóm bốn nghi di căn. Đề nghị làm chọc hút tế bào kim nhỏ FNA nhân thùy trái và hạch cổ trái.
```

Expected clinical extraction:
- **Gland:** Isthmus `3.4 mm`, `homogeneous`, `normal` vascularity.
- **Nodule count = 1** (left, middle, subcapsular anterior): `solid`, `very_hypoechoic`, `13.4 x 15.2 x 14.0 mm`, `taller_than_wide`, `extrathyroidal_extension`, `punctate_echogenic_foci` → **TR5 (14 pts)**, FNA.
- **Lymph nodes:** Left `suspicious` (groups III–IV, max `12.5 x 9.0 mm`, round, loss of hilum, punctate foci, cystic necrosis, hypervascular); Right `normal`.

### P03 — Post-exam total thyroidectomy follow-up dictation (remnant + indeterminate node)

```text
Kết quả siêu âm kiểm tra sau phẫu thuật tuyến giáp. Bệnh nhân đã phẫu thuật cắt toàn bộ tuyến giáp.

Giường tuyến giáp bên phải hiện không còn mô giáp tồn dư, không thấy khối tái phát bất thường. Giường tuyến giáp bên trái còn ít mô giáp tồn dư, kích thước 6 phẩy 2 nhân 4 phẩy 5 mi li mét, nhu mô đồng nhất, không thấy nhân khu trú, không tăng sinh mạch bất thường.

Hạch cổ bên phải nhóm ba có một hạch kích thước 10 phẩy 5 nhân 6 phẩy 8 mi li mét, rốn hạch không rõ, tăng sinh mạch nhẹ, cần phân biệt hạch viêm và hạch bệnh lý. Hạch cổ bên trái và khoang trung tâm nhóm sáu không thấy hạch bất thường.

So với kết quả siêu âm cách đây 6 tháng, phần mô giáp tồn dư bên trái không thay đổi kích thước, hạch cổ phải nhóm ba là tổn thương mới ghi nhận.

Kết luận: Hình ảnh sau cắt toàn bộ tuyến giáp, không thấy tổn thương tái phát tại giường tuyến giáp, còn ít mô giáp tồn dư bên trái ổn định. Hạch cổ phải nhóm ba chưa loại trừ hạch bệnh lý, đề nghị chọc hút tế bào kim nhỏ FNA hạch hoặc theo dõi siêu âm lại sau 3 tháng.
```

Expected clinical extraction:
- **Post-op:** `total`, `remnant: present` (left bed `6.2 x 4.5 mm`, right bed none), no bed recurrence.
- **Nodule count = 0.**
- **Lymph nodes:** Right `indeterminate` (group III, `10.5 x 6.8 mm`, indistinct hilum, mild hypervascularity); Left and central group VI `normal`.
- **Comparison:** Stable left remnant vs 6 months ago; new right group III lymph node.
