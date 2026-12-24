"""The 120 synthetic Lung-RADS cases: values, expected category and the reasoning behind it.

  python eval/lungrads/lung_cases.py            # rewrite data/cases.jsonl
  python eval/lungrads/lung_cases.py --check    # fail when the file is not what this builds

Expected categories were worked out by hand from the ACR tables, not taken from the app's engine:
  v2022: ACR Lung-RADS v2022 assessment categories and notes 1-16 (release November 2022);
  v2026: ACR Lung-RADS v2026 table and notes 1-15 (release November 2026).
"note N" below is a note of the version it is said about. ``depends_on`` names the question to the
physicians (docs/superpowers/specs/2026-12-24-lungrads-completion-design.md) an expected value
waits for; those cases are scored apart. 4X is the physician's choice (ACR: "may be classified"),
so ``category`` is the category before it and ``suggest_4x`` says that a feature for it is present.
A v2026 ``None`` means the dictation does not hold what v2026 needs, or v2026 does not classify it.
Every exam is dated 2026-12-15.
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from lung_text import COUNT, N, Values, day, n, nodule_gold, nodule_text

FILE = Path(__file__).parent / "data" / "cases.jsonl"
EXAM_DATE = date(2026, 12, 15)
M3, M6, M12 = date(2026, 9, 15), date(2026, 6, 14), date(2025, 12, 16)


@dataclass(frozen=True)
class Line:
    """One dictated line about another organ.

    ``denied``: findings the line says are absent, so reading one is a negation turned around.
    ``free``: fields the line may fairly fill in too; they are not scored.
    """

    organ: str
    text: tuple[str, ...]
    gold: Values = field(default_factory=dict)
    denied: tuple[tuple[str, str], ...] = ()
    free: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()


def _l(organ: str, text: str | tuple[str, ...], gold: Values | None = None, **kw: Any) -> Line:
    return Line(organ, (text,) if isinstance(text, str) else text, gold or {}, **kw)


# normal findings; they rotate through the cases as background
NORMAL = [
    _l("pleura", ("Không thấy tràn dịch, tràn khí màng phổi hai bên.",
                  "Khoang màng phổi hai bên không có dịch hay khí."),
       {"pleura.status": "normal"},
       denied=(("pleura.findings", "effusion"), ("pleura.findings", "pneumothorax"))),
    _l("lymph", ("Không có hạch to trung thất và rốn phổi.",
                 "Trung thất và rốn phổi không thấy hạch bất thường."),
       {"lymph.mediastinal_hilar": "absent"},
       denied=(("lymph.mediastinal_hilar", "present"),)),
    _l("heart", ("Tim và màng ngoài tim bình thường.", "Tim không to, không có dịch màng tim."),
       {"heart.status": "normal"}),
    _l("coronary", ("Không vôi hóa động mạch vành.", "Mạch vành không thấy vôi hóa."),
       {"coronary.calcification": "none"}),
    _l("aorta", ("Động mạch chủ và thân động mạch phổi không giãn.",
                 "Không thấy giãn động mạch chủ, thân động mạch phổi."),
       {"aorta.status": "normal"}, denied=(("aorta.status", "enlarged"),)),
    _l("bones", ("Xương trong giới hạn bình thường.", "Không thấy bất thường xương lồng ngực."),
       {"bones.status": "normal"}),
    _l("lungs", ("Không thấy giãn phế nang, không xơ hóa.", "Không có đông đặc hay dày kẽ."),
       denied=tuple(("lungs.other_findings", v) for v in
                    ("emphysema", "infection", "interstitial_lung_disease", "fibrosis"))),
    _l("adrenal", ("Tuyến thượng thận hai bên không có khối.",
                   "Hai tuyến thượng thận không thấy bất thường."),
       {"adrenal.status": "normal"}, denied=(("adrenal.status", "mass"),)),
    _l("esophagus", ("Thực quản không giãn.",), {"esophagus.status": "normal"}),
    _l("neck", ("Tuyến giáp kích thước bình thường.",), {"neck_base.status": "normal"}),
    _l("breast", ("Tuyến vú hai bên không thấy khối.",), {"breast.status": "normal"},
       denied=(("breast.status", "mass"),)),
    _l("airway", ("Đường dẫn khí thông thoáng, không thấy nốt trong lòng.",
                  "Khí phế quản không thấy bất thường."), {"airway.nodule": "none"}),
    _l("soft", ("Phần mềm thành ngực không thấy bất thường.",), {"soft_tissue.status": "normal"}),
]  # fmt: skip
# abnormal findings and exam data a case asks for by name
LINES = {
    "effusion": _l("pleura", "Tràn dịch màng phổi phải lượng ít, dày 6 mm.",
                   {"pleura.findings": ["effusion"]}, free=("pleura.status", "pleura.description")),
    "pleural-calc": _l("pleura", "Vôi hóa màng phổi trái.", {"pleura.findings": ["calcification"]},
                       free=("pleura.status", "pleura.description")),
    "nodes": _l("lymph", "Có hạch to trung thất nhóm 4R, trục ngắn 14 mm.",
                {"lymph.mediastinal_hilar": "present"}, free=("lymph.description",)),
    "cor-mild": _l("coronary", "Vôi hóa động mạch vành mức độ nhẹ.",
                   {"coronary.calcification": "mild"}, free=("coronary.description",)),
    "cor-mod": _l("coronary", "Vôi hóa mạch vành mức độ vừa ở động mạch liên thất trước.",
                  {"coronary.calcification": "moderate"}, free=("coronary.description",),
                  tags=("S",)),
    "cor-sev": _l("coronary", "Vôi hóa nặng ba nhánh động mạch vành.",
                  {"coronary.calcification": "severe"}, free=("coronary.description",),
                  tags=("S",)),
    "aorta45": _l("aorta", "Động mạch chủ lên giãn, đường kính 45 mm.",
                  {"aorta.status": "enlarged", "aorta.ascending_diameter_mm": 45}, tags=("S",)),
    "vessels": _l("aorta", "Động mạch chủ lên 33 mm, thân chung động mạch phổi 25 mm, không giãn.",
                  {"aorta.ascending_diameter_mm": 33, "pulmonary_artery.diameter_mm": 25,
                   "aorta.status": "normal"}),
    "pa34": _l("aorta", "Động mạch chủ lên 36 mm, thân chung động mạch phổi giãn 34 mm.",
               {"aorta.ascending_diameter_mm": 36, "pulmonary_artery.diameter_mm": 34,
                "aorta.status": "enlarged"}, tags=("S",)),
    "aorta-calc": _l("aorta-wall", "Vôi hóa thành quai động mạch chủ.",
                     {"aorta.wall_calcification": True}),
    "emphysema": _l("lungs", "Khí phế thũng trung tâm tiểu thùy hai thùy trên.",
                    {"lungs.other_findings": ["emphysema"]}, free=("lungs.other_description",)),
    "ild": _l("lungs", "Dày kẽ dưới màng phổi hai đáy, nghĩ bệnh phổi kẽ.",
              {"lungs.other_findings": ["interstitial_lung_disease"]},
              free=("lungs.other_description",), tags=("S",)),
    "fibrosis": _l("lungs", "Dải xơ hóa ở đỉnh phổi phải.", {"lungs.other_findings": ["fibrosis"]},
                   free=("lungs.other_description",)),
    "consolidation": _l("lungs", "Đông đặc phân thùy sau thùy dưới phổi phải, nghĩ viêm phổi.",
                        {"lungs.other_findings": ["infection"]},
                        free=("lungs.other_description",)),
    "spur-t4": _l("bones", "Gai xương bờ trước thân đốt sống T4 và T5.",
                  {"bones.status": "degenerative"}, free=("bones.description",), tags=("t-word",)),
    "lytic-t5": _l("bones", "Tổn thương tiêu xương thân đốt sống T5.",
                   {"bones.status": "suspicious"}, free=("bones.description",),
                   tags=("t-word", "S")),
    "degenerative": _l("bones", "Thoái hóa cột sống ngực, không thấy xẹp đốt sống.",
                       {"bones.status": "degenerative"}, free=("bones.description",)),
    "adrenal-mass": _l("adrenal", "Khối tuyến thượng thận trái 24 mm.", {"adrenal.status": "mass"},
                       tags=("S",)),
    "breast-mass": _l("breast", "Khối ở vú phải 15 mm.", {"breast.status": "mass"}, tags=("S",)),
    "pericardial": _l("heart", "Tràn dịch màng ngoài tim lượng ít.", {"heart.status": "abnormal"}),
    "goiter": _l("neck", "Thùy phải tuyến giáp to, có nhân.", {"neck_base.status": "abnormal"}),
    "liver": _l("abdomen", "Gan nhiễm mỡ.", {"upper_abdomen.description": "gan"}),
    "dlp": _l("dlp", "Tổng liều tia DLP 97.", {"exam.dlp_mgy_cm": 97}),
    "smoker": _l("smoking", "Bệnh nhân đang hút thuốc, 30 bao năm.",
                 {"exam.smoking_status": "current", "exam.pack_years": 30}),
    "ex-smoker": _l("smoking", "Đã bỏ thuốc 8 năm, trước đây hút 25 bao năm.",
                    {"exam.smoking_status": "former", "exam.years_since_quit": 8,
                     "exam.pack_years": 25}),
    "quality": _l("quality", "Chất lượng hình ảnh tốt.", {"exam.image_quality": "good"}),
    "s": _l("s", "Đề nghị thêm S vì bất thường có ý nghĩa ngoài phổi.",
            {"incidental.significant": True}, tags=("S",)),
    "not-evaluable": _l("evaluable", "Không đánh giá được toàn bộ phổi do nhiễu cử động thở.",
                        {"lungs.fully_evaluable": "no"},
                        free=("exam.image_quality", "lungs.other_description")),
    "cancer-ct2": _l("cancer", "Ung thư phổi trái cT2N0M0 đã xạ trị.",
                     {"exam.known_lung_cancer": True}, tags=("t-word",)),
    "cancer-t2": _l("cancer", "Bệnh nhân đã chẩn đoán ung thư phổi, giai đoạn T2 N0 M0.",
                    {"exam.known_lung_cancer": True}, tags=("t-word",)),
    "cancer-op": _l("cancer", "Tiền sử ung thư phổi phải đã phẫu thuật cắt thùy.",
                    {"exam.known_lung_cancer": True}),
    "invasion": _l("invasion", "Nghi ngờ xâm lấn màng phổi."),
    "no-nodule": _l("count", ("Không thấy nốt hay khối ở hai phổi.", "Hai phổi không có nốt.",
                              "Nhu mô phổi hai bên không thấy nốt mờ."),
                    {"lungs.nodule_count": "none"}),
    "airway-seg": _l("airway", "Có nốt trong lòng phế quản phân thùy đáy phổi phải.",
                     {"airway.nodule": "segmental_or_proximal"}),
    "airway-seg-same": _l("airway", "Nốt trong lòng phế quản thùy dưới phải còn tồn tại, "
                          "không thay đổi so với phim trước.",
                          {"airway.nodule": "segmental_or_proximal", "airway.evolution": "stable"}),
    "airway-air": _l("airway", "Nốt trong lòng phế quản thùy giữa, có khí bên trong, "
                     "nghĩ dịch tiết.",
                     {"airway.nodule": "segmental_or_proximal", "airway.contains_air": True}),
    "airway-sub": _l("airway", "Nốt nhỏ trong lòng phế quản dưới phân thùy ở đáy phổi trái.",
                     {"airway.nodule": "subsegmental"}),
    "airway-sub-grow": _l("airway", "Nốt trong lòng phế quản dưới phân thùy đáy trái "
                          "tăng kích thước so với phim trước.",
                          {"airway.nodule": "subsegmental", "airway.evolution": "growing"}),
    "cyst-thick": _l("cyst", "Nang thành dày ở thùy trên phổi trái.",
                     {"cyst.type": "thick_walled", "cyst.lobe": "left_upper"}),
    "cyst-multi": _l("cyst", "Nang có vách bên trong ở thùy dưới phổi phải, không có phần đặc.",
                     {"cyst.type": "multilocular", "cyst.lobe": "right_lower"}),
    "cyst-wall": _l("cyst", "Nang thành dày thùy trên phổi phải, thành nang dày lên "
                    "so với phim trước.",
                    {"cyst.type": "thick_walled", "cyst.lobe": "right_upper",
                     "cyst.change": "growing_wall"}),
    "cyst-lumen": _l("cyst", "Nang thành dày thùy dưới phổi trái, phần nang to lên, "
                     "thành không đổi.",
                     {"cyst.type": "thick_walled", "cyst.lobe": "left_lower",
                      "cyst.change": "growing_cystic_component"}),
    "cyst-became": _l("cyst", "Nang ở thùy trên phổi trái nay trở thành nhiều ngăn.",
                      {"cyst.type": "multilocular", "cyst.lobe": "left_upper",
                       "cyst.change": "became_multilocular"}),
    "cyst-thin": _l("cyst", "Nang thành mỏng một ngăn ở thùy dưới phổi phải.",
                    {"cyst.type": "thin_walled", "cyst.lobe": "right_lower"}),
    "cyst-multi-grow": _l("cyst", "Nang đa thùy ở thùy trên phổi phải tăng kích thước "
                          "so với phim trước, không có phần đặc.",
                          {"cyst.type": "multilocular", "cyst.lobe": "right_upper",
                           "cyst.change": "growing_multilocular"}),
    "gt10": _l("count", "Nhiều nốt hai phổi, trên mười nốt, mô tả nốt lớn nhất.",
               {"lungs.nodule_count": "multiple_gt10"}),
    "no-tenting": _l("tenting", "Nốt tiếp xúc trực tiếp, không gây co kéo màng phổi.",
                     denied=(("nodules.0.suspicious_features", "pleural_invasion"),)),
}  # fmt: skip
# always fair to fill in or to leave out: descriptions in the reader's own words, and what follows
# from other values the dictation gives
ALWAYS_FREE = ("nodule.other_description", "nodule.series", "nodule.image", "devices.description",
               "impression.other", "incidental.description")  # fmt: skip


@dataclass(frozen=True)
class Expect:
    category: str | None
    why: str
    depends_on: tuple[str, ...] = ()
    suggest_4x: bool = False


@dataclass(frozen=True)
class Expect26:
    categories: tuple[str, ...] | None
    why: str
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class Case:
    """``prior``: date of the comparison film; None: there is none; "pending": being looked for."""

    v2022: Expect
    v2026: Expect26
    nodules: tuple[N, ...] = ()
    prior: date | str | None = None
    lines: tuple[str, ...] = ()
    category_said: str | None = None
    tags: tuple[str, ...] = ()


def _e(category: str | None, why: str, *dep: str, x: bool = False) -> Expect:
    return Expect(category, why, dep, x)


def _f(categories: str | None, why: str, *dep: str) -> Expect26:
    return Expect26(tuple(categories.split("/")) if categories else None, why, dep)


def _c(v2022: Expect, v2026: Expect26, *nodules: N, **kw: Any) -> Case:
    return Case(v2022, v2026, nodules, **kw)


S, P, G = "solid", "part_solid", "ground_glass"
JUX = {"margin": "smooth", "shape_2d": "oval", "juxtapleural": "perifissural"}
NEG = {"calcification": "none", "fat": "absent"}
SAME = "same row as v2022"

DEV = [
    _c(_e("3", "solid, baseline, mean 6.5: 6 to < 8 -> 3"),
       _f("3", "7 and 6: mean 6.5, 6 or 7 -> 3"),
       n(S, "RU", (7, 6), margin="smooth"), lines=("cor-mild",)),
    _c(_e("4A", "solid mean 10: 8 to < 15 -> 4A; GGN mean 7 < 30 -> 2; highest 4A"),
       _f("4A", "solid 10 -> 4A; GGN 7 -> 2"),
       n(S, "LL", (11, 9), margin="irregular"), n(G, "RU", (8, 6))),
    _c(_e("4B", "solid mean 9, was 6.5: +2.5 in 11 months = growing, >= 8 -> 4B"),
       _f("4B", "9, was 6 or 7: >= 2 mm; growing >= 8 -> 4B"),
       n(S, "RL", (10, 8), prior=(7, 6), evolution="growing", margin="irregular"),
       prior=date(2026, 1, 15)),
    _c(_e("2", "GGN, baseline, mean 11 < 30 -> 2"), _f("2", "GGN 6 to < 30 -> 2"),
       n(G, "LU", (12, 10), **NEG)),
    _c(_e("4A", "part solid mean 12, solid component 7: 6 to < 8 -> 4A"), _f("4A", SAME),
       n(P, "RU", (13, 11), solid_component_mm=7, margin="ill_defined")),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), lines=("no-nodule", "vessels", "smoker")),
    _c(_e("2", "solid, baseline, mean 4.5 < 6 -> 2"), _f("2", "4 or 5 < 6 -> 2"),
       n(S, "RM", (5, 4)), lines=("spur-t4",)),
    _c(_e(None, "note 16: known lung cancer is not screening; no category"),
       _f(None, "note 9: no longer screening"),
       n(S, "LU", (31, 25), margin="irregular", evolution="stable",
         say={"attenuation": "khối đặc"}),
       prior=M3, lines=("cancer-t2",)),
    _c(_e("4A", "multilocular cyst at baseline -> 4A"), _f("3", "without a solid part -> 3"),
       lines=("no-nodule", "cyst-multi")),
    _c(_e("2", "subsegmental airway nodule at baseline -> 2"), _f("2", SAME),
       lines=("no-nodule", "airway-sub")),
    _c(_e("4A", "solid mean 10 (corrected from 6.5): 8 to < 15 -> 4A"), _f("4A", SAME),
       n(S, "LL", (12, 8), fix={"axes": (7, 6)}, margin="smooth"), tags=("correction",)),
    _c(_e("1", "central calcification -> 1"), _f("1", SAME),
       n(S, "RL", (9, 7), calcification_pattern=["central"])),
    _c(_e("3", "category 4A stable at the 3-month CT -> 3"), _f("3", SAME),
       n(S, "RU", (10, 9), evolution="stable", prior_category="4A"), prior=M3),
    _c(_e("0", "prior CT being located -> 0"), _f("0", SAME), prior="pending",
       lines=("no-nodule",)),
    _c(_e("2", "GGN mean 9 < 30 -> 2"), _f("2", "GGN 6 to < 30 -> 2"),
       n(G, "RL", (10, 8)), lines=("cor-mod", "aorta45", "s")),
    _c(_e("2", "juxtapleural, solid, smooth, triangular, mean 6 < 10 -> 2"),
       _f("1", "touches the pleura, no tenting, < 10 mm -> 1"),
       n(S, "RM", (7, 5), margin="smooth", shape_2d="triangular", juxtapleural="costal_pleura"),
       lines=("no-tenting",)),
    _c(_e("4B", "solid mean 17 >= 15 -> 4B; spiculated: 4X may be chosen (note 14)", x=True),
       _f("4B", "17 >= 15 -> 4B; 4X may be chosen"),
       n(S, "LU", (19, 15), margin="spiculated"), lines=("emphysema",), category_said="4X"),
    _c(_e("4A", "new solid mean 6: 6 to < 8 -> 4A; category 3 stable at 6 months -> 2; GGN "
          "mean 11 stable -> 2; highest 4A"), _f("4A", "new solid 6 -> 4A"),
       n(S, "RU", (7, 5), evolution="new"),
       n(S, "RL", (7.2, 6), evolution="stable", prior_category="3"),
       n(G, "LL", (12, 10), prior=(12, 10), evolution="stable"), prior=M6),
    _c(_e("4B", "slow growing part solid over several exams -> 4B (note 8)"),
       _f("4B", "slow growing, solid component 5 >= 4 -> 4B"),
       n(P, "LI", (11, 9), solid_component_mm=5, evolution="slow_growing"), prior=M12),
    _c(_e("0", "lungs cannot be fully evaluated -> 0"), _f("0", SAME),
       lines=("no-nodule", "not-evaluable", "effusion")),
]  # fmt: skip

TEST = [
    # -- solid at baseline, both sides of 6, 8 and 15 mm
    _c(_e("2", "solid, baseline, mean 5.9 < 6 -> 2"), _f("3", "6 and 6: 6 -> 3"),
       n(S, "RU", (6.2, 5.6), margin="smooth", **NEG)),
    _c(_e("3", "solid, baseline, mean 6 -> 3"), _f("3", "6 and 6: 6 -> 3"),
       n(S, "RL", (6.4, 5.6), margin="smooth"), category_said="3"),
    _c(_e("3", "solid, baseline, mean 7.9 < 8 -> 3"),
       _f("3/4A", "8 and 7: mean 7.5, read as 7 -> 3, as 8 -> 4A", "P-2"),
       n(S, "LU", (8.4, 7.4))),
    _c(_e("4A", "solid, baseline, mean 8 -> 4A"), _f("4A", SAME),
       n(S, "LL", (9, 7), margin="irregular"), lines=("smoker",)),
    _c(_e("4A", "solid, baseline, mean 14.9 < 15 -> 4A"), _f("4B", "16 and 14: 15 -> 4B"),
       n(S, "RU", (16.2, 13.6), margin="irregular")),
    _c(_e("4B", "solid, baseline, mean 15 -> 4B"), _f("4B", SAME),
       n(S, "RM", (16, 14), margin="irregular", shape_2d="lobular"), category_said="4B"),
    _c(_e("2", "solid, baseline, mean 3.5 < 6 -> 2"), _f("2", "3 or 4 < 6 -> 2"),
       n(S, "LL", (), mean_diameter_mm=3.5), lines=("degenerative",)),
    _c(_e("4B", "solid, baseline, mean 20 >= 15 -> 4B"), _f("4B", SAME),
       n(S, "LU", (22, 18), margin="irregular", **NEG), lines=("ex-smoker",)),
    _c(_e("4A", "solid, baseline, mean 10 -> 4A"), _f("4A", SAME),
       n(S, "RL", (), mean_diameter_mm=10, margin="smooth"), lines=("cor-mild",)),
    _c(_e("3", "solid, baseline, mean 6.5 -> 3"), _f("3", "6 or 7 -> 3"),
       n(S, "LI", (7, 6), margin="ill_defined", calcification="none")),
    # -- part solid at baseline, both sides of 6 mm in total and of 6 and 8 mm of solid component
    _c(_e("2", "part solid, baseline, total mean 5.6 < 6 -> 2"),
       _f("2/3", "6 and 5: mean 5.5, read as 5 -> 2, as 6 with component 3 -> 3", "P-2"),
       n(P, "RU", (5.8, 5.4), solid_component_mm=3)),
    _c(_e("3", "part solid, baseline, mean 7, solid component 5.9 < 6 -> 3"),
       _f("4A", "component to the whole mm: 6 -> 4A"),
       n(P, "RU", (8, 6), solid_component_mm=5.9)),
    _c(_e("4A", "part solid, baseline, mean 11, solid component 6 -> 4A"), _f("4A", SAME),
       n(P, "LU", (12, 10), solid_component_mm=6, margin="irregular")),
    _c(_e("4A", "part solid, baseline, mean 13, solid component 7.9 < 8 -> 4A"),
       _f("4B", "component to the whole mm: 8 -> 4B"),
       n(P, "RL", (14, 12), solid_component_mm=7.9)),
    _c(_e("4B", "part solid, baseline, mean 13, solid component 8 -> 4B"), _f("4B", SAME),
       n(P, "LL", (15, 11), solid_component_mm=8, margin="ill_defined")),
    _c(_e("3", "part solid, baseline, mean 9, solid component 4 < 6 -> 3"), _f("3", SAME),
       n(P, "RM", (10, 8), solid_component_mm=4, **NEG), category_said="3"),
    _c(_e("4B", "part solid, baseline, mean 17, solid component 12 >= 8 -> 4B"), _f("4B", SAME),
       n(P, "LU", (18, 16), solid_component_mm=12, margin="irregular", shape_2d="lobular")),
    # -- ground glass, both sides of 30 mm (v2026: also 6 mm)
    _c(_e("2", "GGN, baseline, mean 4.5 < 30 -> 2"), _f("1", "4 or 5 < 6 -> 1"),
       n(G, "RU", (5, 4))),
    _c(_e("2", "GGN, baseline, mean 13 < 30 -> 2"), _f("2", "6 to < 30 -> 2"),
       n(G, "LU", (14, 12), margin="ill_defined"), lines=("quality",)),
    _c(_e("2", "GGN, baseline, mean 29.9 < 30 -> 2"), _f("3", "31 and 29: 30 -> 3"),
       n(G, "RL", (31, 28.8))),
    _c(_e("3", "GGN, baseline, mean 30 -> 3"), _f("3", SAME),
       n(G, "LL", (32, 28), calcification="none")),
    _c(_e("2", "GGN mean 32 >= 30 stable -> 2; also category 3 stable at 6 months -> 2"),
       _f("2", SAME), n(G, "RU", (34, 30), prior=(34, 30), evolution="stable", prior_category="3"),
       prior=M6),
    _c(_e("3", "GGN mean 32 growing (was 26): no v2022 row; 3 is the rule in use, P2 of the pack "
          "review", "P-5"), _f("4B", "GGN >= 30, growing +6 -> 4B"),
       n(G, "RU", (33, 31), prior=(27, 25), evolution="growing"), prior=date(2026, 1, 15)),
    # -- new solid, both sides of 4, 6 and 8 mm
    _c(_e("2", "solid, new, mean 3.9 < 4 -> 2"), _f("3", "4 and 4: 4 -> 3"),
       n(S, "RU", (4.2, 3.6), evolution="new"), prior=M12),
    _c(_e("3", "solid, new, mean 4: 4 to < 6 -> 3"), _f("3", SAME),
       n(S, "LL", (4.2, 3.8), evolution="new", margin="smooth"), prior=M12),
    _c(_e("3", "solid, new, mean 5.9 < 6 -> 3"), _f("4A", "6 and 6: 6 -> 4A"),
       n(S, "RM", (6, 5.8), evolution="new"), prior=M12),
    _c(_e("4A", "solid, new, mean 6: 6 to < 8 -> 4A"), _f("4A", SAME),
       n(S, "LU", (7, 5), evolution="new", margin="irregular"), prior=M12, category_said="4A"),
    _c(_e("4B", "solid, new, mean 8 -> 4B"), _f("4B", SAME),
       n(S, "RL", (9, 7), evolution="new", **NEG), prior=M12),
    # -- growing and slow growing
    _c(_e("4A", "solid mean 6.5 < 8, was 4.5: +2 in 12 months, growing -> 4A"),
       _f("4A", "both means end in a half and round the same way: +2; growing < 8 -> 4A"),
       n(S, "RL", (7, 6), prior=(5, 4), evolution="growing"), prior=M12),
    _c(_e("4B", "solid mean 9.5 >= 8, was 6.5: growing -> 4B"), _f("4B", SAME),
       n(S, "LU", (10, 9), prior=(7, 6), evolution="growing", margin="irregular"), prior=M12),
    _c(_e("4B", "part solid mean 13 with a growing solid component of 5 >= 4 -> 4B"),
       _f("4B", SAME),
       n(P, "RU", (14, 12), prior=(12, 10), solid_component_mm=5, evolution="growing",
         solid_component_evolution="growing"), prior=M12),
    _c(_e("4A", "part solid mean 9.5 with a new solid component of 3 < 4 -> 4A"), _f("4A", SAME),
       n(P, "RL", (10, 9), solid_component_mm=3, evolution="stable",
         solid_component_evolution="new"), prior=M12),
    _c(_e("4B", "slow growing solid, mean 8.5 -> 4B (note 8)"),
       _f("4B", "slow growing, 8 or 9 >= 8 -> 4B"),
       n(S, "LL", (9, 8), evolution="slow_growing", margin="smooth"), prior=M12),
    _c(_e("4B", "slow growing solid, mean 6 -> 4B (note 8, any size)"),
       _f("2", "slow growing < 8 -> 2 (note 8)"),
       n(S, "RU", (7, 5), evolution="slow_growing"), prior=M12),
    # -- stepped management
    _c(_e("2", "category 3, mean 6.5, stable at 6 months -> 2"), _f("2", SAME),
       n(S, "RL", (7, 6), evolution="stable", prior_category="3"), prior=M6, category_said="2"),
    _c(_e("3", "category 4A, mean 9, stable at 3 months -> 3"), _f("3", SAME),
       n(S, "LU", (10, 8), evolution="stable", prior_category="4A", margin="smooth"), prior=M3),
    _c(_e("3", "category 4A, mean 8, smaller at 3 months -> 3"), _f("3", SAME),
       n(S, "RU", (9, 7), prior=(11, 9), evolution="decreasing", prior_category="4A"), prior=M3),
    _c(_e("2", "part solid, category 3, mean 9, stable at 6 months -> 2"), _f("2", SAME),
       n(P, "LL", (10, 8), solid_component_mm=4, evolution="stable", prior_category="3"),
       prior=M6),
    _c(_e("2", "solid mean 4.5, stable, category 2 before: no v2022 row; 2 is the rule in use, P1 "
          "of the pack review", "P-5"), _f("2", "< 6 stable -> 2"),
       n(S, "RM", (5, 4), evolution="stable", prior_category="2"), prior=M12),
    _c(_e("2", "solid mean 6.5, stable, earlier category not said: no v2022 row; one step below "
          "its size (3 -> 2) is the rule in use, P1 of the pack review", "P-5"),
       _f(None, "note 6 steps down from the earlier category, which is not said"),
       n(S, "RL", (7, 6), evolution="stable"), prior=M12),
    _c(_e("2", "4B, mean 16, proven benign after workup -> 2"),
       _f("1", "category 2-4X proven benign after workup -> 1"),
       n(S, "LU", (17, 15), evolution="stable", prior_category="4B", proven_benign=True,
         say={"more": "sinh thiết đã chứng minh lành tính"}), prior=M3),
    # -- crossing a size limit without growth (note 5)
    _c(_e("3", "solid mean 6.2, was 5.5: crossed 6 mm; not growth, but reclassified by size "
          "(note 5) -> 3"), _f(None, "6, was 5 or 6: whether it crossed waits for the rounding",
                               "P-2"),
       n(S, "RL", (6.4, 6), prior=(5.8, 5.2), evolution="stable"), prior=M12),
    _c(_e("4A", "solid mean 8, was 7.3: crossed 8 mm (note 5) -> 4A"),
       _f(None, "8, was 7 or 8: whether it crossed waits for the rounding", "P-2"),
       n(S, "LU", (8.2, 7.8), prior=(7.6, 7), evolution="stable", margin="smooth"), prior=M12),
    # -- growth over more than 12 months
    _c(_e("4B", "solid mean 9, was 6.5, 398 days apart, said to be growing: 4B as growing and as "
          "slow growing", "P-3"), _f("4B", "new, slow growing or growing >= 8 -> 4B"),
       n(S, "RU", (10, 8), prior=(7, 6), evolution="growing"), prior=date(2025, 11, 12)),
    _c(_e("4A", "solid mean 8.8, was 6, 372 days apart, said to be stable: by size (note 5) 4A",
          "P-3"), _f(None, "growth over more than 12 months", "P-3"),
       n(S, "RL", (9.2, 8.4), prior=(6.4, 5.6), evolution="stable"), prior=date(2025, 12, 8)),
    # -- juxtapleural, both sides of 10 mm
    _c(_e("2", "juxtapleural, solid, smooth, oval, mean 7 < 10 -> 2"),
       _f(None, "tenting of the pleura is not mentioned"), n(S, "RM", (8, 6), **JUX)),
    _c(_e("2", "juxtapleural, solid, smooth, triangular, mean 8.5 < 10 -> 2"),
       _f("1", "touches the pleura, no tenting, < 10 -> 1"),
       n(S, "LL", (9, 8), margin="smooth", shape_2d="triangular", juxtapleural="costal_pleura"),
       lines=("no-tenting",)),
    _c(_e("4A", "juxtapleural but mean 10, not < 10: solid 8 to < 15 -> 4A"), _f("4A", SAME),
       n(S, "RU", (10.2, 9.8), margin="smooth", shape_2d="lentiform",
         juxtapleural="perifissural")),
    _c(_e("2", "juxtapleural, solid, smooth, oval, new, mean 7 < 10 -> 2"),
       _f("1", "new, touches the pleura, no tenting, < 10 -> 1"),
       n(S, "RL", (8, 6), evolution="new", **JUX), prior=M12, lines=("no-tenting",)),
    # -- benign features
    _c(_e("1", "complete calcification -> 1"), _f("1", SAME),
       n(S, "RL", (9, 8), calcification_pattern=["diffuse"], margin="smooth")),
    _c(_e("1", "popcorn calcification -> 1"), _f("1", SAME),
       n(S, "LL", (12, 10), calcification_pattern=["popcorn"]), category_said="1"),
    _c(_e("1", "fat in the nodule -> 1"), _f("1", SAME),
       n(S, "RM", (14, 12), fat="present", margin="smooth"), lines=("liver",)),
    _c(_e("4A", "eccentric calcification is not a benign pattern; solid mean 8 -> 4A"),
       _f("4A", SAME), n(S, "LU", (9, 7), calcification_pattern=["eccentric"])),
    _c(_e("4B", "cavitary nodule is managed as solid (note 12d); mean 17 >= 15 -> 4B"),
       _f("4B", "note 11: as solid; 17 -> 4B"),
       n(None, "RU", (18, 16), cavitary=True, margin="irregular"), lines=("emphysema",)),
    # -- airway
    _c(_e("4A", "segmental airway nodule at baseline -> 4A"), _f("4A", SAME),
       lines=("no-nodule", "airway-seg")),
    _c(_e("4B", "segmental or more proximal airway nodule still there at 3 months -> 4B "
          "(note 11d)"), _f("4B", SAME), prior=M3, lines=("no-nodule", "airway-seg-same")),
    _c(_e("2", "air in a proximal airway abnormality favours secretions -> 2 (note 11c)"),
       _f(None, "not classified (note 10)"), lines=("no-nodule", "airway-air")),
    _c(_e("2", "subsegmental airway nodule at baseline -> 2"), _f("2", SAME),
       lines=("no-nodule", "airway-sub", "cor-mild")),
    _c(_e(None, "growing subsegmental airway nodule: no v2022 row, and the form has no size for it "
          "(P3 of the pack review)", "P-5"), _f("4B", "growing subsegmental -> 4B"), prior=M12,
       lines=("no-nodule", "airway-sub-grow")),
    # -- cysts
    _c(_e("4A", "thick-walled cyst -> 4A"), _f("4A", SAME), lines=("no-nodule", "cyst-thick")),
    _c(_e("4A", "multilocular cyst at baseline -> 4A"), _f("3", "without a solid part -> 3"),
       lines=("no-nodule", "cyst-multi", "vessels")),
    _c(_e("4B", "thick-walled cyst with a growing wall -> 4B"), _f("4B", SAME), prior=M12,
       lines=("no-nodule", "cyst-wall")),
    _c(_e("3", "growing cystic part of a thick-walled cyst -> 3"), _f("3", SAME), prior=M12,
       lines=("no-nodule", "cyst-lumen")),
    _c(_e("4A", "cyst that becomes multilocular -> 4A"), _f("3", "becomes multilocular -> 3"),
       prior=M12, lines=("no-nodule", "cyst-became")),
    _c(_e("1", "thin-walled cyst is not classified (note 12a); no nodule -> 1", "P-5"),
       _f("1", "note 11: not classified; no nodule -> 1", "P-5"),
       lines=("no-nodule", "cyst-thin")),
    _c(_e("4B", "growing multilocular cyst -> 4B"), _f("4A", "no solid part, growing -> 4A"),
       prior=M12, lines=("no-nodule", "cyst-multi-grow")),
    # -- category 0
    _c(_e("0", "prior CT being located -> 0"), _f("0", SAME), prior="pending",
       lines=("no-nodule", "smoker")),
    _c(_e("0", "prior CT being located -> 0 until it is found (note 9); that 0 stands above the "
          "4A of a solid mean 9 is P7 of the pack review", "P-5"),
       _f("0", "note 4: temporary 0", "P-5"), n(S, "LU", (10, 8)), prior="pending"),
    _c(_e("0", "lungs cannot be fully evaluated -> 0"), _f("0", SAME),
       lines=("no-nodule", "not-evaluable")),
    _c(_e("0", "segmental consolidation suggests infection -> 0 (note 10a); the app only suggests "
          "it, P7 of the pack review", "P-5"), _f("0", "segmental consolidation -> 0", "P-5"),
       lines=("no-nodule", "consolidation")),
    # -- no nodule, findings elsewhere
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), lines=("no-nodule", "vessels", "dlp"),
       category_said="1"),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME),
       lines=("no-nodule", "cor-sev", "aorta-calc", "s")),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), lines=("no-nodule", "aorta45", "liver")),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), lines=("no-nodule", "emphysema",
                                                             "effusion", "ex-smoker")),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), lines=("no-nodule", "adrenal-mass",
                                                             "lytic-t5")),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), lines=("no-nodule", "ild", "pa34",
                                                             "pericardial")),
    _c(_e("1", "no lung nodules -> 1"), _f("1", SAME), prior=M12,
       lines=("no-nodule", "breast-mass", "goiter", "pleural-calc")),
    # -- several nodules
    _c(_e("3", "solid mean 6 -> 3; solid mean 3.5 -> 2; highest 3"), _f("3", SAME),
       n(S, "RU", (7, 5), margin="smooth"), n(S, "LL", (4, 3), margin="irregular")),
    _c(_e("4A", "solid mean 9 -> 4A; GGN mean 11 -> 2; diffuse calcification -> 1; highest 4A"),
       _f("4A", SAME), n(S, "RU", (10, 8), margin="irregular"), n(G, "LL", (12, 10)),
       n(S, "RM", (6, 5), calcification_pattern=["diffuse"])),
    _c(_e("4A", "part solid mean 11 with component 7 -> 4A; solid mean 4.5 -> 2; highest 4A"),
       _f("4A", SAME), n(P, "LU", (12, 10), solid_component_mm=7, margin="ill_defined"),
       n(S, "RL", (5, 4), margin="smooth"), category_said="4A"),
    _c(_e("4A", "solid mean 8.5 -> 4A; GGN mean 7.5 in the same lobe -> 2; highest 4A"),
       _f("4A", "8 or 9 -> 4A"), n(S, "RU", (9, 8), shape_2d="round"),
       n(G, "RU", (8, 7), shape_2d="oval")),
    _c(_e("3", "category 3 stable at 6 months -> 2; new solid mean 4.5: 4 to < 6 -> 3; highest 3"),
       _f("3", "new, 4 or 5 -> 3"), n(S, "RL", (7, 6), evolution="stable", prior_category="3"),
       n(S, "LU", (5, 4), evolution="new"), prior=M6),
    _c(_e("3", "largest of more than ten nodules: solid mean 6.5 -> 3"), _f("3", "6 or 7 -> 3"),
       n(S, "RL", (), mean_diameter_mm=6.5, margin="smooth"), lines=("gt10",)),
    _c(_e("4B", "solid mean 4 -> 2; solid mean 5 -> 2; solid mean 15.5 -> 4B; highest 4B"),
       _f("4B", "15 or 16 -> 4B"), n(S, "RU", (5, 3)), n(S, "RL", (6, 4), margin="smooth"),
       n(S, "LL", (16, 15), margin="irregular")),
    _c(_e("3", "GGN mean 7 -> 2; GGN mean 31.5 >= 30 at baseline -> 3; highest 3"),
       _f("3", "31 or 32 -> 3"), n(G, "RU", (8, 6)), n(G, "LL", (33, 30), margin="ill_defined")),
    _c(_e("3", "solid mean 5.5 -> 2; solid mean 3 -> 2; GGN mean 9.5 -> 2; part solid mean 6.5 "
          "with component 2 -> 3; highest 3"),
       _f("3", "part solid 6 or 7, component 2 -> 3; the solid "
                                             "one is at most 3"),
       n(S, "RU", (6, 5)), n(S, "RL", (3, 3)), n(G, "LL", (10, 9)),
       n(P, "LI", (7, 6), solid_component_mm=2)),
    # -- features for 4X
    _c(_e("4B", "solid mean 16.5 -> 4B; spiculated: 4X may be chosen (note 14)", x=True),
       _f("4B", "16 or 17 -> 4B; 4X may be chosen"),
       n(S, "RU", (18, 15), margin="spiculated"), lines=("emphysema", "smoker")),
    _c(_e("4A", "solid mean 8.5 -> 4A; enlarged nodes: 4X may be chosen (note 14)", x=True),
       _f("4A", "8 or 9 -> 4A; 4X may be chosen"),
       n(S, "RL", (9, 8), margin="irregular"), lines=("nodes",)),
    _c(_e("4B", "solid mean 22.5 -> 4B; pleural invasion: 4X may be chosen (note 14)", x=True),
       _f("4B", "22 or 23 -> 4B; 4X may be chosen"),
       n(S, "LU", (25, 20), margin="irregular", suspicious_features=["pleural_invasion"]),
       lines=("invasion",)),
    _c(_e("4B", "solid mean 18.5 -> 4B; spiculated, and the physician reads 4X", x=True),
       _f("4B", "18 or 19 -> 4B; 4X may be chosen"),
       n(S, "RU", (20, 17), margin="spiculated"), category_said="4X"),
    # -- known lung cancer
    _c(_e(None, "note 16: known lung cancer is not screening; no category"),
       _f(None, "note 9: no longer screening"),
       n(S, "LU", (36, 29), margin="irregular", evolution="growing",
         say={"attenuation": "khối đặc"}), prior=date(2026, 8, 25), lines=("cancer-ct2",)),
    _c(_e(None, "note 16: known lung cancer is not screening; no category"),
       _f(None, "note 9: no longer screening"),
       n(S, "RL", (24, 20), evolution="stable"), prior=M3, lines=("cancer-t2", "effusion")),
    _c(_e(None, "note 16: known lung cancer is not screening; no category"),
       _f(None, "note 9: no longer screening"), prior=M6, lines=("cancer-op", "no-nodule",
                                                                "fibrosis")),
    # -- corrected while speaking
    _c(_e("3", "solid mean 7 (corrected from 9): 6 to < 8 -> 3"), _f("3", SAME),
       n(S, "RU", (8, 6), fix={"axes": (10, 8)}, margin="smooth"), tags=("correction",)),
    _c(_e("4A", "solid mean 11 -> 4A; the lobe was corrected"), _f("4A", SAME),
       n(S, "RL", (12, 10), fix={"lobe": "RU"}), tags=("correction",)),
    _c(_e("4A", "part solid (corrected from solid) mean 10, component 6 -> 4A"), _f("4A", SAME),
       n(P, "LL", (11, 9), solid_component_mm=6, fix={"attenuation": S}), tags=("correction",)),
    _c(_e("4B", "solid mean 9 >= 8, was 6: growing (corrected from stable) -> 4B"), _f("4B", SAME),
       n(S, "LU", (10, 8), prior=(7, 5), evolution="growing", fix={"evolution": "stable"}),
       prior=M12, tags=("correction",)),
    # -- "T" words that are not TI-RADS
    _c(_e("4A", "solid mean 9 -> 4A"), _f("4A", SAME), n(S, "RU", (10, 8), margin="smooth"),
       lines=("spur-t4",)),
    _c(_e("2", "solid mean 5 -> 2"), _f("2", SAME), n(S, "LL", (6, 4)), lines=("lytic-t5", "s")),
    _c(_e("3", "solid mean 7 -> 3"), _f("3", SAME),
       n(S, "RU", (8, 6), say={"more": "ngang mức T4"}), tags=("t-word",)),
]  # fmt: skip


def _comparison(prior: date | str | None, i: int) -> tuple[str, Values]:
    if prior is None:
        text = ("Không có phim cũ để so sánh.", "Chụp lần đầu, không có phim trước.",
                "Không có phim so sánh.")[i % 3]  # fmt: skip
        first = {"exam.follow_up_type": "baseline"} if "lần đầu" in text else {}
        return text, {"exam.comparison": "none", **first}
    if not isinstance(prior, date):
        return "Đang chờ phim cũ để so sánh.", {"exam.comparison": "pending"}
    said = day(prior, i % 3)
    text = (f"So sánh với phim chụp {said}.", f"Đối chiếu phim CLVT phổi liều thấp {said}.",
            f"Có phim cũ {said} để đối chiếu.")[i % 3]  # fmt: skip
    return text, {"exam.comparison": "available", "exam.comparison_date": prior.isoformat()}


def _background(taken: set[str], i: int) -> list[Line]:
    """Three to five normal findings about organs the case says nothing else about."""
    order = [NORMAL[(i * 5 + k) % len(NORMAL)] for k in range(len(NORMAL))]
    return [x for x in order if x.organ not in taken][: 3 + i % 3]


def _descriptions(fields: Values) -> set[str]:
    """The free text beside each abnormal organ: a reader may add the words dictated."""
    organs = ("heart", "esophagus", "soft_tissue", "breast", "neck_base", "adrenal")
    out = {f"{o}.description" for o in organs if fields.get(f"{o}.status", "normal") != "normal"}
    if fields.get("airway.nodule", "none") != "none":
        out.add("airway.description")
    return out | ({"cyst.description"} if "cyst.type" in fields else set())


def _record(c: Case, i: int, split: str) -> dict[str, Any]:
    style = i % 3
    said = [LINES[k] for k in c.lines]
    taken = {x.organ for x in said} | ({"tenting"} if c.nodules else set())
    head = [x for x in said if x.organ in ("cancer", "smoking", "dlp", "quality", "evaluable")]
    lung = [x for x in said if x.organ in ("count", "airway", "cyst", "tenting", "invasion")]
    rest = [x for x in said if x not in head and x not in lung]
    compared, fields = _comparison(c.prior, i)
    free = {"exam.age_50_80"} if "smoking" in taken else set()
    body = [*[x.text[i % len(x.text)] for x in head], compared]
    denied: list[tuple[str, str]] = []
    tags = {*c.tags, *(t for x in said for t in x.tags)}
    counts = [x for x in lung if x.organ == "count"]
    body += [x.text[i % len(x.text)] for x in counts]
    if c.nodules and not counts:
        count = "single" if len(c.nodules) == 1 else "multiple_lt10"
        if style:  # said outright; otherwise it only follows from the nodules
            how = "một nốt đơn độc" if len(c.nodules) == 1 else f"{COUNT[len(c.nodules)]} nốt"
            body.append(f"Nhu mô phổi có {how}.")
            fields["lungs.nodule_count"] = count
        else:
            free.add("lungs.nodule_count")
    for k, x in enumerate(c.nodules):
        ordinal = f"nốt thứ {('nhất', 'hai', 'ba', 'tư')[k]}" if len(c.nodules) > 1 else ""
        body += nodule_text(x, style, ordinal)
    body += [x.text[i % len(x.text)] for x in lung if x.organ != "count"]
    background = _background(taken, i)
    body += [x.text[i % len(x.text)] for x in (*rest, *background)]
    for x in (*said, *background):
        fields.update(x.gold)
        free |= set(x.free)
        denied += x.denied
    if c.category_said:
        body.append(f"Kết luận: phân loại Lung-RADS {c.category_said}.")
        fields["impression.category"] = c.category_said
    free |= _descriptions(fields)
    baseline = c.prior is None
    if baseline and "airway.nodule" in fields and fields["airway.nodule"] != "none":
        free.add("airway.evolution")
    if baseline and "cyst.type" in fields:
        free.add("cyst.change")
    nodules = [nodule_gold(x, baseline) for x in c.nodules]
    for k, g in enumerate(nodules):
        free |= _free_of_nodule(k, g, fields, c.category_said)
    if len(c.nodules) > 1:
        tags.add("multiple")
    if c.prior is not None and c.prior != "pending":
        tags.add("follow-up")
    if denied or any("none" in g.values() or "absent" in g.values() for g in nodules):
        tags.add("negation")
    tags |= {x.organ for x in lung if x.organ in ("airway", "cyst")}
    if "cancer" in taken:
        tags.add("known-cancer")
    return {
        "id": f"{'LRD' if split == 'dev' else 'LRT'}-{i + 1:02d}",
        "split": split,
        "tags": sorted(tags),
        "exam_date": EXAM_DATE.isoformat(),
        "input": "\n".join(body),
        "gold": {"fields": fields, "nodules": nodules},
        "free": sorted(free | set(ALWAYS_FREE)),
        "denied": [{"path": p, "value": v} for p, v in denied],
        "expect": {
            "v2022": {
                "category": c.v2022.category,
                "why": c.v2022.why,
                "depends_on": list(c.v2022.depends_on),
                "suggest_4x": c.v2022.suggest_4x,
            },
            "v2026": {
                "categories": list(c.v2026.categories) if c.v2026.categories else None,
                "why": c.v2026.why,
                "depends_on": list(c.v2026.depends_on),
            },
        },
    }


def _free_of_nodule(k: int, gold: Values, fields: Values, said: str | None) -> set[str]:
    """What follows from the nodule's other values, or belongs as fairly to another field."""
    p = f"nodules.{k}."
    free = {p + "cavitary"} if gold.get("cavitary") else set()
    if "mean_diameter_mm" in gold:
        free.add(p + "measurement")
    if gold.get("calcification_pattern") == ["eccentric"]:
        free.add(p + "calcification")
    if gold.get("evolution") == "new" and gold.get("attenuation") == "part_solid":
        free.add(p + "solid_component_evolution")
    if fields.get("lymph.mediastinal_hilar") == "present":
        free.add(p + "suspicious_features")
    if said:
        free.add(p + "physician_category")
    if gold.get("evolution") == "stable" and "prior_size" not in gold:
        free.add(p + "prior_size")
    return free


def build() -> list[dict[str, Any]]:
    """Every case, prompt cases first."""
    return [
        *(_record(c, i, "dev") for i, c in enumerate(DEV)),
        *(_record(c, i, "test") for i, c in enumerate(TEST)),
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the Lung-RADS evaluation cases")
    ap.add_argument("--check", action="store_true")
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in build())
    if ap.parse_args().check:
        same = FILE.exists() and FILE.read_text("utf-8") == text
        print("up to date" if same else "data/cases.jsonl is stale", file=sys.stderr)
        return 0 if same else 1
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
