"""Bounded WAV checks without NumPy, models, file upload handlers or disk writes."""
import io
import struct
import wave

from .errors import GatewayError

MAX_INPUT = 512 * 1024
MAX_OUTPUT = 8 * 1024 * 1024


def input_duration(data, mime):
    if mime.split(";", 1)[0].strip().lower() not in ("audio/wav", "audio/x-wav"):
        raise GatewayError("unsupported_format", 415)
    if len(data) > MAX_INPUT:
        raise GatewayError("payload_too_large", 413)
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:16] != b"WAVEfmt " or data[36:40] != b"data":
        raise GatewayError("invalid_audio")
    if struct.unpack_from("<IHHIIHH", data, 16) != (16, 1, 1, 16000, 32000, 2, 16):
        raise GatewayError("invalid_audio")
    frames = struct.unpack_from("<I", data, 40)[0]
    if struct.unpack_from("<I", data, 4)[0] + 8 != len(data) or frames + 44 != len(data) or frames % 2 or not 32000 <= frames <= 480000:
        raise GatewayError("invalid_audio")
    return frames / 32000


def output_metadata(data):
    try:
        if not isinstance(data, bytes) or len(data) > MAX_OUTPUT:
            raise ValueError()
        with wave.open(io.BytesIO(data), "rb") as wav:
            if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != "NONE":
                raise ValueError()
            rate, count = wav.getframerate(), wav.getnframes()
            if not 8000 <= rate <= 192000 or not 0 < count <= rate * 120 or len(wav.readframes(count)) != count * 2:
                raise ValueError()
            return rate, count / rate
    except (ValueError, wave.Error, EOFError):
        raise GatewayError("upstream_invalid", 502) from None
