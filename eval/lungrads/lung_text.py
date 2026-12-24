"""Write a Vietnamese lung dictation from chosen values (values first, text second).

``render`` turns the values of a case into lines as a radiologist would say them, and returns the
exact gold beside them. The wording rotates with the case number between several phrasings, some of
them not among the ``say`` phrases of the form pack, and between three ways of writing numbers and
dates. Nothing here is random and nothing comes from a patient.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

Values = dict[str, Any]

LOBES = {
    "RU": ("right_upper", "thùy trên phổi phải"),
    "RM": ("right_middle", "thùy giữa phổi phải"),
    "RL": ("right_lower", "thùy dưới phổi phải"),
    "LU": ("left_upper", "thùy trên phổi trái"),
    "LI": ("lingula", "thùy lưỡi"),
    "LL": ("left_lower", "thùy dưới phổi trái"),
}
PHRASES: dict[str, dict[Any, tuple[str, ...]]] = {
    "attenuation": {
        "solid": ("nốt đặc", "nốt tỷ trọng mô mềm", "nốt đặc"),
        "part_solid": ("nốt bán đặc", "nốt kính mờ hỗn hợp", "nốt bán đặc"),
        "ground_glass": ("nốt kính mờ", "nốt kính mờ đơn thuần", "nốt dạng kính mờ"),
        None: ("nốt có hang",) * 3,
    },
    "margin": {
        "smooth": ("bờ đều", "bờ nhẵn", "bờ trơn láng"),
        "irregular": ("bờ không đều",) * 3,
        "spiculated": ("bờ tua gai", "bờ có tua gai", "bờ tua gai rõ"),
        "ill_defined": ("bờ mờ", "bờ không rõ", "ranh giới không rõ"),
    },
    "shape_2d": {
        "round": ("hình tròn",) * 3,
        "oval": ("hình bầu dục",) * 3,
        "lentiform": ("hình thấu kính",) * 3,
        "triangular": ("hình tam giác",) * 3,
        "lobular": ("dạng đa thùy", "bờ chia thùy", "dạng đa thùy"),
    },
    "juxtapleural": {
        "perifissural": (
            "nằm cạnh rãnh liên thùy",
            "sát rãnh liên thùy",
            "tiếp xúc rãnh liên thùy",
        ),
        "costal_pleura": ("sát màng phổi thành", "nằm sát màng phổi sườn", "sát màng phổi thành"),
        "mediastinal_pleura": ("sát màng phổi trung thất",) * 3,
    },
    "calcification": {
        "none": ("không vôi hóa", "không có vôi hóa bên trong", "không vôi hóa"),
        "benign": ("vôi hóa dạng lành tính", "vôi hóa lành tính", "vôi hóa dạng lành tính"),
    },
    "calcification_pattern": {
        "diffuse": ("vôi hóa toàn bộ", "vôi hóa lan tỏa", "vôi hóa toàn bộ"),
        "central": ("vôi hóa trung tâm", "vôi hóa ở trung tâm", "vôi hóa trung tâm"),
        "laminar": ("vôi hóa đồng tâm",) * 3,
        "popcorn": ("vôi hóa dạng bỏng ngô", "vôi hóa kiểu bỏng ngô", "vôi hóa bỏng ngô"),
        "eccentric": ("vôi hóa lệch tâm", "vôi hóa nằm lệch tâm", "vôi hóa lệch tâm"),
    },
    "fat": {
        "absent": ("không chứa mỡ", "không có mỡ", "không chứa mỡ"),
        "present": ("có chứa mỡ", "có tỷ trọng mỡ bên trong", "có mỡ bên trong"),
    },
    "evolution": {
        "stable": ("ổn định so với phim trước", "không thay đổi kích thước", "kích thước như cũ"),
        "growing": ("tăng kích thước so với phim trước", "to lên so với phim cũ", "lớn hơn trước"),
        "decreasing": (
            "giảm kích thước so với phim trước",
            "nhỏ đi so với phim cũ",
            "nhỏ hơn trước",
        ),
        "new": ("mới xuất hiện so với phim trước", "không thấy trên phim cũ", "là nốt mới"),
        "slow_growing": (
            "tăng chậm qua nhiều lần chụp",
            "lớn chậm dần qua ba lần chụp",
            "tăng kích thước chậm qua nhiều lần chụp",
        ),
    },
    "solid_component_evolution": {
        "growing": ("phần đặc tăng kích thước", "thành phần đặc to lên", "phần đặc lớn hơn trước"),
        "new": ("phần đặc mới xuất hiện", "thành phần đặc này là mới", "phần đặc mới xuất hiện"),
    },
}
DIGIT = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")
COUNT = {1: "một", 2: "hai", 3: "ba", 4: "bốn"}


def spell(value: float) -> str:
    """A number below 100 as it is read out: 16.2 -> "mười sáu phẩy hai"."""
    whole, tenth = int(value), round(value * 10) % 10
    tens, unit = divmod(whole, 10)
    if tens == 0:
        text = DIGIT[unit]
    else:
        text = "mười" if tens == 1 else f"{DIGIT[tens]} mươi"
        if unit:
            last = "lăm" if unit == 5 else "mốt" if unit == 1 and tens > 1 else DIGIT[unit]
            text += f" {last}"
    return f"{text} phẩy {DIGIT[tenth]}" if tenth else text


def number(value: float, style: int) -> str:
    if style == 2:
        return spell(value)
    text = f"{value:g}"
    return text.replace(".", ",") if style == 1 else text


def size(axes: tuple[float, ...], style: int) -> str:
    times = " x " if style == 0 else " nhân "
    unit = "mm" if style == 0 else "mi li mét"
    return times.join(number(a, style) for a in axes) + f" {unit}"


def day(d: date, style: int) -> str:
    if style == 0:
        return f"ngày {d.day}/{d.month}/{d.year}"
    return f"ngày {d.day} tháng {d.month} năm {d.year}"


@dataclass(frozen=True)
class N:
    """One nodule: ``values`` by pack key, and how the text departs from the usual wording.

    ``fix``: a value first said wrong and then corrected. ``say``: the exact words for a part.
    """

    attenuation: str | None
    lobe: str
    axes: tuple[float, ...] = ()
    prior: tuple[float, ...] = ()
    fix: Values = field(default_factory=dict)
    say: dict[str, str] = field(default_factory=dict)
    values: Values = field(default_factory=dict)


def n(attenuation: str | None, lobe: str, axes: tuple[float, ...] = (), **kw: Any) -> N:
    """Short form of ``N``: every other keyword is a value of the nodule."""
    own = {k: kw.pop(k) for k in ("prior", "fix", "say") if k in kw}
    return N(attenuation, lobe, axes, values=kw, **own)


def dims(axes: tuple[float, ...]) -> dict[str, float]:
    return dict(zip(("long_mm", "short_mm"), axes, strict=False))


def _corrected(wrong: str, right: str, style: int) -> str:
    return f"{wrong}{(', à nhầm, ', ' à không, ', ', xin sửa lại, ')[style]}{right}"


def nodule_gold(x: N, baseline: bool) -> Values:
    gold: Values = {"lobe": LOBES[x.lobe][0], **x.values}
    if x.attenuation:
        gold["attenuation"] = x.attenuation
    if x.axes:
        gold["size"] = dims(x.axes)
    if x.prior:
        gold["prior_size"] = dims(x.prior)
    # the inferences I01-I03 the prompt states
    if baseline and "evolution" not in gold:
        gold["evolution"] = "baseline"
    if gold.get("cavitary") and not x.attenuation:
        gold["attenuation"] = "solid"
    if set(gold.get("calcification_pattern", ())) & {"diffuse", "central", "laminar", "popcorn"}:
        gold["calcification"] = "benign"
    return gold


def nodule_text(x: N, style: int, label: str) -> list[str]:
    """The nodule as one long sentence, as short sentences, or in telegram style."""

    def said(key: str) -> str | None:
        if key in x.say:
            return x.say[key]
        value = x.values.get(key)
        if isinstance(value, list):
            return ", ".join(PHRASES[key][v][style] for v in value) or None
        return PHRASES[key][value][style] if value in PHRASES.get(key, {}) else None

    what = x.say.get("attenuation") or PHRASES["attenuation"][x.attenuation][style]
    if "attenuation" in x.fix:
        what = _corrected(PHRASES["attenuation"][x.fix["attenuation"]][style], what, style)
    where = LOBES[x.lobe][1]
    if "lobe" in x.fix:
        where = _corrected(LOBES[x.fix["lobe"]][1], where, style)
    measure = None
    if x.axes:
        measure = size(x.axes, style)
        if "axes" in x.fix:
            measure = _corrected(size(x.fix["axes"], style), measure, style)
        measure = f"kích thước {measure}"
    elif "mean_diameter_mm" in x.values:
        measure = f"đường kính trung bình {size((x.values['mean_diameter_mm'],), style)}"
    component = None
    if "solid_component_mm" in x.values:
        lead = ("thành phần đặc", "phần đặc bên trong đo", "phần đặc")[style]
        component = f"{lead} {size((x.values['solid_component_mm'],), style)}"
    change = said("evolution")
    if "evolution" in x.fix and change:
        change = _corrected(PHRASES["evolution"][x.fix["evolution"]][style], change, style)
    before = None
    if x.prior:
        before = f"{('trước đây', 'phim cũ đo', 'lần trước')[style]} {size(x.prior, style)}"
    category = None
    if "prior_category" in x.values:
        code = x.values["prior_category"]
        category = (f"lần trước xếp Lung-RADS {code}", f"phim trước phân loại {code}",
                    f"lần trước là Lung-RADS {code}")[style]  # fmt: skip
    looks = [said(k) for k in ("shape_2d", "margin", "juxtapleural")]
    inside = [said(k) for k in ("calcification", "calcification_pattern", "fat")]
    course = [change, before, said("solid_component_evolution"), category, x.say.get("more")]
    if style == 0:
        first = f"{where} có một {what}" if not label else f"{label} là {what} ở {where}"
        parts = [first, *looks, measure, component, *inside, *course]
        return [_sentence(parts)]
    if style == 1:
        first = f"{label or 'ghi nhận'} {what} {where}"
        return [
            _sentence([first, measure, component]),
            *([_sentence([*looks, *inside])] if any([*looks, *inside]) else []),
            *([_sentence(course)] if any(course) else []),
        ]
    first = f"{label + ': ' if label else ''}{what} {where}"
    return [_sentence([first, measure, *looks, component]), *_tail([*inside, *course])]


def _tail(parts: list[str | None]) -> list[str]:
    return [_sentence(parts)] if any(parts) else []


def _sentence(parts: list[str | None]) -> str:
    text = ", ".join(p for p in parts if p)
    return text[:1].upper() + text[1:] + "."
