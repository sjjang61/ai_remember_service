"""사진 내용 인코더 — API 서버 시작이 무거운 import(torch)로 멈추지 않아야 한다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def test_get_image_encoder_does_not_import_torch_on_the_caller_thread() -> None:
    # API 시작 경로(lifespan)에서 호출된다 — 여기서 sentence_transformers/torch 를 import 하면
    # 그동안 이벤트 루프가 멈춰 포트가 열리지 않는다. 새 프로세스에서 sys.modules 로 확인한다.
    code = (
        "import sys\n"
        "from app.vision.encoder import get_image_encoder\n"
        "enc = get_image_encoder()\n"
        "assert enc is not None, 'encoder should be configured'\n"
        "assert not enc.text_ready\n"
        "heavy = [m for m in ('torch', 'sentence_transformers', 'transformers') if m in sys.modules]\n"
        "assert not heavy, heavy\n"
        "import app.main\n"
        "heavy = [m for m in ('torch', 'sentence_transformers', 'transformers') if m in sys.modules]\n"
        "assert not heavy, heavy\n"
    )
    env = {**os.environ, "PHOTO_CONTENT_ENABLED": "true", "APP_ENV": "test"}
    r = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=300
    )
    assert r.returncode == 0, r.stderr[-2000:]
