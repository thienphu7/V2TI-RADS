# Manual test: one script per template

Three dictation scripts, one each for the **Có nốt tuyến giáp**, **Sau phẫu thuật** and
**Tuyến giáp bình thường** templates. Numbers are written as digits to keep them easy to read;
read them aloud as usual ("15 nhân 16 nhân 45" = "mười lăm nhân mười sáu nhân bốn mươi lăm",
"8.5" = "tám chấm năm", "1 phần 3" = "một phần ba").

Every script was run through the API (typed lines) on `develop` plus the fixes in
`fix/negated-nodule-phrases` and `feat/auto-switch-nodule-template` (PR #24); the expected
results below come from that run. With the microphone, ASR slips can change a word: type the
line in the box under the transcript to get the reference result.

## Setup (all three)

1. Case list (`#/cases`) → **+ Tạo ca mới** → patient **Vũ Đức Anh** (no earlier study).
2. Pick the template named in the script and fill **Chẩn đoán lâm sàng** (otherwise a grey
   "Chưa có nội dung mục CHẨN ĐOÁN" stays).
3. Read each line with a short pause (≥ 1 s) after it.

## 1. Có nốt tuyến giáp (ACR TI-RADS)

```text
thùy phải kích thước 15 nhân 16 nhân 45
thùy trái kích thước 14 nhân 15 nhân 42
di động theo nhịp nuốt
nhu mô đồng nhất
tưới máu bình thường
bề dày eo bình thường 3 mm
thùy phải 1 phần 3 giữa có nhân đặc giảm âm kích thước 12 nhân 10 nhân 9
trục song song
bờ đều
giới hạn rõ
không có vi vôi hóa
tirads 4
thùy trái 1 phần 3 dưới có nhân hỗn hợp chủ yếu nang kích thước 8.5 nhân 6 nhân 5
đồng âm trục song song bờ đều giới hạn rõ không vôi hóa
tirads 2
hai bên không thấy hạch bệnh lý
kết luận nhân đặc giảm âm thùy phải tirads 4 nhân hỗn hợp thùy trái tirads 2
```

Expected:
- **Gland findings**:
  + Thùy phải 15 × 16 × 45 mm (~ 5.7 ml), thùy trái 14 × 15 × 42 mm (~ 4.6 ml).
  + Nhu mô đồng nhất, tưới máu bình thường.
  + Bề dày eo bình thường (3 mm).
- **Nốt 1** (thùy phải, 1/3 giữa): đặc, giảm âm, rộng hơn cao, bờ đều, không vôi hóa, 12 × 10 × 9 mm. 4 points → **TR4**, matching the stated level. Recommendation: follow-up (12 mm ≥ 10 mm), ACR schedule 1, 2, 3 and 5 years.
- **Nốt 2** (thùy trái, 1/3 dưới): hỗn hợp, chủ yếu nang, đồng âm, 8.5 × 6 × 5 mm. 2 points → **TR2**, no FNA.
- **Hạch**: both sides "Không thấy hạch bệnh lý".
- **Đề xuất bổ sung**: no red or yellow item. Grey only: the unconfirmed voice values (and the
  diagnosis note if setup step 2 was skipped).

## 2. Sau phẫu thuật tuyến giáp

```text
đã cắt toàn bộ tuyến giáp
không còn mô giáp
giường tuyến giáp hai bên không thấy khối bất thường
hạch cổ phải nhóm 3 có 1 hạch kích thước 8 nhân 4 mm còn rốn hạch nghĩ tới hạch viêm phản ứng
hạch cổ trái không thấy hạch bệnh lý
kết luận tình trạng sau cắt toàn bộ tuyến giáp hiện không thấy mô giáp còn lại
```

Expected:
- **Phẫu thuật**: Cắt toàn bộ. **Mô giáp còn lại**: không còn. **Giường tuyến giáp**: "Hai bên không thấy khối bất thường". Thùy phải and thùy trái print "Đã phẫu thuật cắt bỏ".
- **Hạch cổ phải**: Nghĩ tới hạch viêm phản ứng. Description: "Nhóm III có 1 hạch kích thước 8 x 4 mm còn rốn hạch …". The report prints "Nghĩ tới hạch viêm phản ứng" once in MÔ TẢ and once in the conclusion.
- **Hạch cổ trái**: Không thấy hạch bệnh lý.
- **No nodule.** On `develop` without `fix/negated-nodule-phrases`, "không thấy khối" opened an empty Nốt 1 with seven yellow reminders.
- **Đề xuất bổ sung**: grey only.

## 3. Tuyến giáp bình thường

```text
thùy phải kích thước 15 nhân 14 nhân 44
thùy trái kích thước 14 nhân 13 nhân 42
di động theo nhịp nuốt
nhu mô đồng nhất
tưới máu bình thường
bề dày eo bình thường 3 mm
không thấy nhân
hai bên không thấy hạch bệnh lý
kết luận hiện không thấy bất thường tuyến giáp
```

Expected:
- **The template stays "Tuyến giáp bình thường"**: no nodule, no switch toast.
- Thùy phải 15 × 14 × 44 mm (~ 4.8 ml), thùy trái 14 × 13 × 42 mm (~ 4.0 ml). Bề dày eo bình thường, **3 mm**.
- **Hạch**: both sides "Không thấy hạch bệnh lý".
- **Đề xuất bổ sung**: grey only, including "Đang dùng mô tả mặc định chưa xác nhận: kết luận bình thường" until **Xác nhận mặc định** is pressed.
- On `develop` without the fixes:
  + "không thấy nhân" opened an empty nodule, and with PR #24 it switched the case to the nodule template;
  + "nhân | hai bên" was joined as "nhân 2", so the isthmus read 2 mm.

### 3b. Normal case that turns out to have a nodule (PR #24)

Same template, same first 6 lines, then:

```text
thùy phải 1 phần 3 dưới có nhân đặc giảm âm kích thước 7 nhân 6 nhân 5
```

Expected:
- A toast: "Đã tự đổi sang mẫu “Có nốt tuyến giáp (ACR TI-RADS)” vì phát hiện nhân." with **Hoàn tác**. The lobe sizes stay filled.
- **Hoàn tác** returns the case to the normal template. A later nodule line does not switch it again.
