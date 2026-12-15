"""합성 사진 생성 유틸 — EXIF(촬영일시, 타임존 오프셋, GPS)를 넣은 단색 이미지."""

from __future__ import annotations

import io
from fractions import Fraction

from PIL import Image
from PIL.TiffImagePlugin import IFDRational


def _dms(value: float) -> tuple[IFDRational, IFDRational, IFDRational]:
    v = abs(value)
    d = int(v)
    m = int((v - d) * 60)
    s = Fraction((v - d - m / 60) * 3600).limit_denominator(10000)
    return IFDRational(d, 1), IFDRational(m, 1), IFDRational(s.numerator, s.denominator)


def make_photo(
    when: str | None = "2021:05:01 10:00:00",
    offset: str | None = "+09:00",
    lat: float | None = None,
    lng: float | None = None,
    fmt: str = "JPEG",
    color: tuple[int, int, int] = (200, 180, 160),
    size: tuple[int, int] = (64, 48),
) -> bytes:
    img = Image.new("RGB", size, color)
    # 사진마다 해시가 달라지도록 간단한 패턴
    for x in range(0, size[0], 7):
        img.putpixel((x, (x * 3 + sum(color)) % size[1]), (color[2], color[0], color[1]))
    exif = Image.Exif()
    exif[271] = "TestMake"
    exif[272] = "TestMake Phone 1"
    sub = exif.get_ifd(0x8769)
    if when:
        sub[36867] = when
    if offset:
        sub[36881] = offset
    if lat is not None and lng is not None:
        gps = exif.get_ifd(0x8825)
        gps[1] = "N" if lat >= 0 else "S"
        gps[2] = _dms(lat)
        gps[3] = "E" if lng >= 0 else "W"
        gps[4] = _dms(lng)
    buf = io.BytesIO()
    img.save(buf, format=fmt, exif=exif.tobytes())
    return buf.getvalue()


class FakeImageEncoder:
    """테스트용 사진·문장 인코더 (CLIP 대체). 사진은 평균 색 → 개념, 문장은 개념 낱말 → 같은 벡터 공간.

    파랑=바다, 빨강=꽃, 초록=공원. 개념 낱말이 없는 문장("엄마 뭐해?", "사진")은 어떤 사진과도 0점.
    """

    name = "fake-clip"
    CONCEPTS = ("바다", "꽃", "공원")
    dim = len(CONCEPTS) + 1

    def __init__(self) -> None:
        self.image_calls = 0
        self.text_ready = True

    def _vec(self, hot: list[int], other: bool) -> list[float]:
        v = [0.0] * self.dim
        for i in hot:
            v[i] = 1.0
        if other:
            v[-1] = 1.0
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / n for x in v]

    def embed_images(self, images: list[bytes]) -> list[list[float]]:
        from PIL import Image

        out = []
        for b in images:
            self.image_calls += 1
            r, g, bl = Image.open(io.BytesIO(b)).convert("RGB").resize((1, 1)).getpixel((0, 0))  # type: ignore[misc]
            idx = 0 if bl >= max(r, g) else 1 if r >= g else 2
            out.append(self._vec([idx], other=False))
        return out

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            hot = [i for i, c in enumerate(self.CONCEPTS) if c in t]
            out.append(self._vec(hot, other=not hot))
        return out
