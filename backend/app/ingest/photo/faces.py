"""(Opt-in, v1.1) 얼굴 클러스터링 확장 지점 — CLAUDE.md 8.4.

규칙:
- `FACE_CLUSTERING_ENABLED=true` 이고 해당 메모리 공간이 `face_clustering_opt_in=True` 일 때만 실행.
- 얼굴 데이터는 로컬 Worker(InsightFace + onnxruntime)에서만 처리하며 외부 LLM/API로 전송하지 않는다.
- 임베딩은 space_id 범위 밖으로 공유·재사용하지 않는다.

MVP에서는 구현하지 않으며, 호출 시 명시적으로 비활성 상태를 알린다.
"""

from __future__ import annotations


class FaceClusteringDisabledError(RuntimeError):
    pass


def ensure_face_clustering_allowed(global_enabled: bool, space_opt_in: bool) -> None:
    if not global_enabled:
        raise FaceClusteringDisabledError("얼굴 클러스터링이 서버에서 비활성화되어 있습니다.")
    if not space_opt_in:
        raise FaceClusteringDisabledError("이 메모리 공간은 얼굴 인식에 동의하지 않았습니다.")
