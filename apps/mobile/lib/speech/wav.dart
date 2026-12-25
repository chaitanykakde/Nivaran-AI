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
