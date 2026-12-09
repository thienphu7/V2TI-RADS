# Lung-RADS v2022: ontology PR #90 là gốc, phần bổ sung từ đặc tả và engine — 2026-12-09

Decision (owner, 2026-12-09): **chấp nhận kết quả PR #90** — `data/forms/lungrads-2022/ontology.yaml` là nguồn của
trường, giá trị **và id luật** (`E0-*`, `N2-*`, `A4A-*`, `C3-*`, `X-4X`…). Từ đặc tả cũ (`L-*`) và engine
(`backend/app/domain/lungrads/`) chỉ giữ những phần ontology **chưa có hoặc làm chưa đúng**; mỗi phần đó là một
**đề xuất** đưa vào YAML (Hoàng sửa YAML, BS CĐHA duyệt). Id `L-*` không dùng nữa; bảng §1 chỉ để đọc lịch sử, comment
và test của engine cho tới khi engine đổi tên ở giai đoạn E.

Nguồn chuẩn: ACR Lung-RADS v2022 (11/2022), bảng phân loại và 16 ghi chú. Kiểm chéo: RAD at Hand Lung-RADS
Calculator v2022 (nguồn thứ cấp, ~40 lần nhập tay số đo giả, 2026-12-08; §5).

---

## 1. Đối chiếu id luật

| Đặc tả cũ | Ontology PR #90 | Ghi chú |
|---|---|---|
| R2 (chờ phim) | `E0-PRIOR` | |
| R2 (không đánh giá được) | `E0-NOT-EVALUABLE` | |
| R2 (nghi viêm nhiễm) | `E0-INFECTION` | Ontology **tốt hơn**: chỉ gợi ý (`suggest_only`, ghi chú 10b/10c) |
| R1 (không nốt) | `E1-NO-NODULES` | |
| R3 (ung thư đã biết) | `not_applicable_when` + `KNOWN_CANCER_CATEGORY` | |
| L-B1 | `N1-CALC` | Ontology dùng từ của khoa (lan tỏa, trung tâm, lá, bỏng ngô) → giải quyết câu D14 cũ |
| L-B2 | `N1-FAT` | |
| L-J1 | `N2-JUXTAPLEURAL` | Ontology tốt hơn: tách cạnh rãnh / màng phổi sườn / màng phổi trung thất |
| L-S1 · L-S2 · L-S3 · L-S4 | `N2-SOLID-BASELINE` · `N3-SOLID-BASELINE` · `N4A-SOLID-BASELINE` · `N4B-SOLID-BASELINE` | |
| L-S5 · L-S6 · L-S7 | `N2-SOLID-NEW` · `N3-SOLID-NEW` · `N4A-SOLID-NEW` | |
| L-S8 · L-S9 | `N4B-SOLID-NEW-GROWING` · `N4A-SOLID-GROWING` | |
| L-P1 · L-P2 · L-P3 · L-P4 | `N2-PART-SOLID-BASELINE` · `N3-PART-SOLID-BASELINE` · `N4A-PART-SOLID-BASELINE` · `N4B-PART-SOLID-BASELINE` | |
| L-P5 · L-P6 · L-P7 | `N3-PART-SOLID-NEW` · `N4A-PART-SOLID-NEW-COMPONENT` · `N4B-PART-SOLID-NEW-COMPONENT` | |
| L-G1 · L-G2 · L-G3 | `N2-GGN-SMALL` · `N2-GGN-LARGE-STABLE` · `N3-GGN-LARGE` | |
| L-G4 | — | **Thiếu** → đề xuất P2 |
| L-A1 · L-A2 · L-A3 | `A2-SUBSEGMENTAL` · `A4A-SEGMENTAL` · `A4B-PERSISTENT` | |
| L-A4 | `A2-AIR-CONTENT` | Ontology tốt hơn: chỉ áp cho đường thở phân thùy trở lên, và loại trừ khỏi 4A/4B (`unless`) |
| L-A5 | — | **Thiếu** → đề xuất P3 |
| L-C0 | (không có dòng nào cho `thin_walled`) | Kết quả giống nhau; đề xuất P5 ghi rõ |
| L-C1 · L-C2 · L-C3 | `C4A-THICK-WALLED` · `C4A-MULTILOCULAR` · `C4A-BECAME-MULTILOCULAR` | `C4A-THICK-WALLED` gồm cả `stable` → **lệch**, đề xuất P4 |
| L-C4 · L-C5 · L-C6 | `C3-GROWING-CYSTIC` · `C4B-GROWING-WALL` · `C4B-GROWING-MULTILOCULAR` | Ontology tốt hơn: `cyst.change` một giá trị nên không cần ngoại lệ R0 |
| L-C8 (nốt tạo hang) | `I02` (suy luận) | |
| L-SG | `N4B-SLOW-GROWING` | |
| L-F1 · L-F2 · L-F3 | `N2-STEP-FROM-3` · `N3-STEP-FROM-4A` · `N2-PROVEN-BENIGN` | `N3-STEP-FROM-4A` chỉ cho nốt → thiếu cho nang, đề xuất P4 |
| L-F4 · L-F5 | — | **Thiếu** → đề xuất P1 |
| L-F6 (lần trước 0, lặp lại sau 1–3 tháng: xếp theo kích thước, không hạ bậc) | — | **Thiếu**; engine gộp vào P1 |
| R0 · R4 · R5 · R6 · R7 | — | Không phải dòng luật: R0 = lấy mức cao nhất (lời dẫn `assessment`), R4 · R5 = `measurement`, R6 = ghi chú 5 (`size_thresholds_note`), R7 = `nodule.physician_category` |
| §4.3 4X | `X-4X` | Ontology tốt hơn: danh sách đặc điểm rõ (thêm xâm lấn màng phổi), `confirm: true` |
| §4.3 S | `incidental.significant` (trường) | Chưa có luật gợi ý → đề xuất P6 |

## 2. Ưu điểm của ontology PR #90 — engine làm theo (giai đoạn E)

1. Tên trường / giá trị / id luật của ontology (vd `nodule.attenuation: ground_glass` thay `type: non_solid`; nốt
   đường thở và nang là `airway.*`, `cyst.*` riêng; vôi hóa, mỡ là thuộc tính của nốt).
2. Ngưỡng đọc từ khối `thresholds` (`d4 d6 d8 d10_juxtapleural d15 d30 pet_ct_solid growth`).
3. `E0-INFECTION` chỉ **gợi ý** mức 0. Engine hiện **ép** mức 0 khi nghi viêm nhiễm
   (`assess.py`, `ZeroReason.INFECTIOUS_SUSPECTED`) → đổi thành gợi ý.
4. `A2-AIR-CONTENT` giới hạn ở đường thở phân thùy trở lên; engine hiện áp mọi đường thở (`assess.py`, L-A4).
5. `X-4X` theo danh sách `nodule.suspicious_features`; ràng buộc (`constraints`) và suy luận `I01–I03` dùng nguyên.
6. Kết luận dùng `categories[].recommendations` của ontology; câu tiếng Việt theo Q8.

## 3. Ưu điểm của đặc tả / engine — đề xuất thêm vào ontology

Mỗi đề xuất cần BS CĐHA duyệt (luật lâm sàng). Engine đã cài P1–P5; nếu YAML không thêm, test đối chiếu từng dòng
luật sẽ báo engine có luật không có dòng.

| # | Thiếu trong ontology | Đề xuất (id gợi ý) | Căn cứ |
|---|---|---|---|
| P1 | Nốt đặc / bán đặc **ổn định hoặc nhỏ đi** mà không phải lần trước 3 / 4A: không dòng nào khớp → nốt không có mức | `N-STABLE-PRIOR-UNKNOWN`: **hạ một bậc từ mức theo kích thước** (3 → 2, 4A → 3; 4B theo kích thước giữ 4B), nhắc BS kiểm mức lần trước. `N2-STABLE-FROM-2`: lần trước 2, ổn định → 2 | Calculator: đặc 7 / 10 / 16 mm ổn định → 2 / 3 / 4B; bán đặc 12 mm, đặc 4 mm ổn định → 2 |
| P2 | Kính mờ ≥ 30 mm **lớn lên** | `N3-GGN-LARGE-GROWING` → 3, nhắc BS xét 4X nếu to gấp đôi trong 1 năm | ACR không ghi; calculator → 3 |
| P3 | Nốt đường thở dưới phân thùy **lớn lên** | `A-SUBSEGMENTAL-GROWING`: xét như nốt đặc theo kích thước (vd 6 mm → 4A) | Calculator → 4A |
| P4 | Nang thành dày / nhiều ngăn **ổn định ở lần 3 tháng**: `C4A-THICK-WALLED` (`change: stable`) cho 4A, nhưng ACR mức 3 gồm "lesion 4A ổn định hoặc nhỏ đi ở lần 3 tháng (trừ nốt đường thở)" | Bỏ `stable` khỏi `C4A-THICK-WALLED`; mở `N3-STEP-FROM-4A` cho `lesion: cyst` (hoặc thêm `C3-STEP-FROM-4A`) | ACR v2022 mức 3; calculator: nang thành dày ổn định → 3, nang nhiều ngăn ổn định → 3 |
| P5 | Nang thành mỏng một ngăn, nang chứa dịch, nhiều nang (LCH/LAM): ngầm hiểu "không phân loại" | Ghi rõ trong `assessment` (vd `not_categorized`) để engine và bản in xử lý giống nhau | ACR ghi chú 12a, 12g, 12h |
| P6 | Luật gợi ý **S** | Gợi ý S khi ĐMC lên ≥ 42 mm, ĐM phổi ≥ 31 mm (đã có trong `measurements`), vôi hóa vành vừa / nặng, khối ở cổ / trung thất / gan / thận, xương nghi ngờ, xơ phổi / bệnh phổi kẽ; không gợi ý cho phát hiện đã biết đang xử lý (ghi chú 15b) | Danh sách "Potentially significant findings" của ACR Assist; nối với Q11 |
| P7 | Thứ tự khi vừa mức 0 vừa có nốt 4B | Giữ cách ontology (`E0-INFECTION` chỉ gợi ý); thêm câu vào Q-list: mức 0 vì chờ phim cũ có thắng 4B không | ACR không nói thứ tự (ghi chú 9, 10b) |

Câu hỏi của đặc tả cũ chưa có trong `open_questions` Q1–Q14 (Hoàng gộp vào một danh sách):
- Lớn lên khi khoảng cách giữa hai lần chụp > 12 tháng: tính thế nào, hay hỏi BS (có thể là `slow_growing`).
- Mức BS đọc khác mức app tính: có chặn ký như TI-RADS không (quy tắc owner 2026-12-02).
- 4X: gợi ý theo tua gai / hạch là đủ hay thêm tiêu chí.
- Đo thể tích (mm³), series / ảnh, phân thùy: khoa có dùng không.
- Câu mặc định khi không đọc số ĐMC / ĐM phổi; câu mặc định gan, xương.
- Chất lượng ảnh có in không; "hút nhiều" có cần không.

## 4. Ca kiểm tra (dùng làm test ở giai đoạn E)

Số đo giả, không có dữ liệu bệnh nhân. Cột "Luật" theo id ontology; "P*" = cần đề xuất ở §3.

| # | Đầu vào | Mức | Luật |
|---|---|---|---|
| T01 | Không nốt | 1 | `E1-NO-NODULES` |
| T02 | Nốt vôi hóa lành tính 2 mm | 1 | `N1-CALC` |
| T03 | Nốt chứa mỡ 9 mm | 1 | `N1-FAT` |
| T04 | Nốt đặc cạnh rãnh 7,5 mm, bờ nhẵn, tam giác, lần đầu | 2 | `N2-JUXTAPLEURAL` |
| T05 | Như T04, bờ tua gai | 3 | `N3-SOLID-BASELINE` (không còn `N2-JUXTAPLEURAL`) |
| T06 | Đặc 5,9 mm lần đầu | 2 | `N2-SOLID-BASELINE` |
| T07 | Đặc 7 × 5 → trung bình 6,0, lần đầu | 3 | `N3-SOLID-BASELINE` |
| T08 · T09 | Đặc 10 / 16 mm lần đầu | 4A / 4B | `N4A-SOLID-BASELINE` / `N4B-SOLID-BASELINE` |
| T10–T13 | Đặc mới 3,5 / 5 / 7 / 9 mm | 2 / 3 / 4A / 4B | `N2-SOLID-NEW` / `N3-SOLID-NEW` / `N4A-SOLID-NEW` / `N4B-SOLID-NEW-GROWING` |
| T14 | Đặc 6,0 → 7,8 mm sau 12 tháng | 4A | `N4A-SOLID-GROWING` |
| T15 | Đặc 7,2 → 8,8 mm sau 12 tháng | 4B | `N4B-SOLID-NEW-GROWING` |
| T16 | Đặc 5,5 → 6,4 mm sau 12 tháng (chưa đủ "lớn lên", vượt ngưỡng 6) | 3 | ghi chú 5: xếp lại theo bảng lần đầu |
| T17 | Đặc 6 → 7 → 8 → 9 mm qua 3 năm, mỗi năm ≤ 1,5 mm | 4B | `N4B-SLOW-GROWING` |
| T18–T21 | Bán đặc lần đầu: 5 mm / 12 mm đặc 4 / 12 mm đặc 7 / 15 mm đặc 9 | 2 / 3 / 4A / 4B | `N2-` / `N3-` / `N4A-` / `N4B-PART-SOLID-BASELINE` |
| T22 | Bán đặc mới 5 mm | 3 | `N3-PART-SOLID-NEW` |
| T23 · T24 | Bán đặc 10 mm, phần đặc mới 3 mm / lớn từ 3 lên 5 mm | 4A / 4B | `N4A-` / `N4B-PART-SOLID-NEW-COMPONENT` |
| T25 | Kính mờ 18 mm lớn lên | 2 | `N2-GGN-SMALL` |
| T26 · T27 | Kính mờ 32 mm lần đầu / ổn định | 3 / 2 | `N3-GGN-LARGE` / `N2-GGN-LARGE-STABLE` |
| T28 · T29 · T30 | Đường thở dưới phân thùy / phân thùy lần đầu / phân thùy còn ở lần 3 tháng | 2 / 4A / 4B | `A2-SUBSEGMENTAL` / `A4A-SEGMENTAL` / `A4B-PERSISTENT` |
| T31 | Nang thành mỏng 1,5 mm một ngăn | không phân loại → ca 1 | P5 |
| T32 | Nang thành dày 3 mm lần đầu | 4A | `C4A-THICK-WALLED` |
| T33 | Nang thành dày, phần nang lớn lên | 3 | `C3-GROWING-CYSTIC` |
| T34 | Nang nhiều ngăn thêm mờ kính | 4B | `C4B-GROWING-MULTILOCULAR` |
| T35 · T36 | Lần trước 3, ổn định / lần trước 4A (nốt đặc), nhỏ đi | 2 / 3 | `N2-STEP-FROM-3` / `N3-STEP-FROM-4A` |
| T37 | Lần trước 4A (nốt đường thở), ổn định | 4B | `A4B-PERSISTENT` (không áp `N3-STEP-FROM-4A`) |
| T38 | Đang tìm phim cũ + đặc 7 mm | 0 | `E0-PRIOR` |
| T39 | Nghi viêm nhiễm | gợi ý 0 | `E0-INFECTION` (chỉ gợi ý) |
| T40 | Đặc 10 mm bờ tua gai + hạch trung thất | gợi ý 4X | `X-4X` |
| T41 | Đặc 4 mm + ĐMC lên 45 mm | gợi ý 2S | P6 |
| T42 | Ung thư phổi đã biết | không áp dụng | `not_applicable_when` |
| T43 | Đặc 5 mm (2) + bán đặc 12 mm đặc 7 mm (4A) | 4A | mức ca = mức cao nhất |
| T44 | Đặc 7 / 10 / 16 mm ổn định, không biết mức trước | 2 / 3 / 4B | P1 |
| T45 | Kính mờ 32 mm lớn lên | 3 | P2 |
| T46 | Đường thở dưới phân thùy 6 mm lớn lên | 4A | P3 |
| T47 | Nang thành dày / nhiều ngăn ổn định ở lần 3 tháng | 3 / 3 | P4 |

## 5. Kiểm chéo trên web (2026-12-08)

- **ACR Assist** (`assistweb.acr.org`, trợ lý "Lung RADS" 2.0, ảnh bảng v1.1): không tự tính mức, không dùng để kiểm
  được. Câu chữ trùng mẫu cấu trúc của khoa → mẫu khoa dựng từ công cụ này (giải thích "Version 2.0" trong mẫu).
- **RAD at Hand Calculator v2022**: 0 ca lệch với bảng ACR v2022 ở các ca T02–T39 nhập được. Các ca P1–P4 ở trên
  là chỗ calculator cho kết quả mà ontology chưa có dòng.
- Chưa kiểm được trên web: S, 4X, nhiều nốt (T43), lớn lên tính từ số đo cũ + ngày (T14–T16), 4B đã chứng minh
  lành tính, đường thở có khí, nốt tạo hang, nang có nốt, ung thư đã biết.
