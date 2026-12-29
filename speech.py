"""음성인식 자막 생성 (선택 기능: faster-whisper)"""
from core import stamp

_model = None


def transcribe(path, size="small"):
    global _model
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise RuntimeError("음성인식 구성요소가 없습니다. install_whisper.bat 을 먼저 실행하세요.")
    if _model is None:
        # 첫 실행 때 모델을 내려받음
        _model = WhisperModel(size, device="cpu", compute_type="int8")
    segments, _ = _model.transcribe(path, condition_on_previous_text=False)
    lines = [f"{stamp(s.start * 1000)}{s.text.strip()}" for s in segments if s.text.strip()]
    if not lines:
        raise RuntimeError("인식된 음성이 없습니다.")
    return "\n".join(lines)
