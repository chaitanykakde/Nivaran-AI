import 'dart:math' as math;
import 'dart:typed_data';

/// Wrap little-endian PCM16 mono samples as a WAV blob for `/api/speech/stt`.
Uint8List wrapPcm16Wav(
  Uint8List pcm, {
  int sampleRate = 16000,
  int channels = 1,
}) {
  final byteRate = sampleRate * channels * 2;
  final blockAlign = channels * 2;
  final dataSize = pcm.length;
  final bytes = BytesBuilder(copy: false);
  void writeString(String s) => bytes.add(s.codeUnits);
  void write32(int v) {
    bytes.add([v & 0xff, (v >> 8) & 0xff, (v >> 16) & 0xff, (v >> 24) & 0xff]);
  }

  void write16(int v) {
    bytes.add([v & 0xff, (v >> 8) & 0xff]);
  }

  writeString('RIFF');
  write32(36 + dataSize);
  writeString('WAVE');
  writeString('fmt ');
  write32(16);
  write16(1);
  write16(channels);
  write32(sampleRate);
  write32(byteRate);
  write16(blockAlign);
  write16(16);
  writeString('data');
  write32(dataSize);
  bytes.add(pcm);
  return bytes.toBytes();
}

double pcm16Rms(Uint8List pcm) {
  if (pcm.length < 2) return 0;
  var sum = 0.0;
  final samples = pcm.length ~/ 2;
  final data = ByteData.sublistView(pcm);
  for (var i = 0; i < samples; i++) {
    final s = data.getInt16(i * 2, Endian.little) / 32768.0;
    sum += s * s;
  }
  return (sum / samples).clamp(0.0, 1.0);
}

/// 0–1 loudness for the voice orb. Speech near the old −34 dB gate lands near 0.38.
double pcm16VoiceLevel(Uint8List pcm) {
  final meanSquare = pcm16Rms(pcm);
  if (meanSquare <= 0) return 0;
  final rms = math.sqrt(meanSquare);
  final db = 20 * math.log(rms.clamp(1e-7, 1.0)) / math.ln10;
  return ((db + 50) / 42).clamp(0.0, 1.0);
}
