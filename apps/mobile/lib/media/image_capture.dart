/// Cross-platform multi-photo and camera selection helper.
library;

import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';

class PickedPhoto {
  const PickedPhoto({
    required this.bytes,
    required this.filename,
    required this.mimeType,
  });

  final Uint8List bytes;
  final String filename;
  final String mimeType;
}

abstract class ImageCapture {
  Future<List<PickedPhoto>> pickGallery({required int maxCount});
  Future<PickedPhoto?> pickCamera();
}

class ImagePickerCapture implements ImageCapture {
  ImagePickerCapture({ImagePicker? picker}) : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  @override
  Future<List<PickedPhoto>> pickGallery({required int maxCount}) async {
    if (maxCount <= 0) return const [];
    List<XFile> files = const [];
    if (maxCount == 1) {
      final one = await _picker.pickImage(
        source: ImageSource.gallery,
        imageQuality: 85,
      );
      if (one != null) files = [one];
    } else {
      try {
        files = await _picker.pickMultiImage(
          imageQuality: 85,
          limit: maxCount,
        );
      } catch (_) {
        // Fallback for platforms where limit or multi-select is unsupported.
        final one = await _picker.pickImage(
          source: ImageSource.gallery,
          imageQuality: 85,
        );
        if (one != null) files = [one];
      }
    }
    final limited = files.take(maxCount).toList();
    final out = <PickedPhoto>[];
    for (final file in limited) {
      out.add(await _toPicked(file));
    }
    return out;
  }

  @override
  Future<PickedPhoto?> pickCamera() async {
    final file = await _picker.pickImage(
      source: ImageSource.camera,
      imageQuality: 85,
    );
    if (file == null) return null;
    return _toPicked(file);
  }

  Future<PickedPhoto> _toPicked(XFile file) async {
    final bytes = Uint8List.fromList(await file.readAsBytes());
    final name = file.name.isEmpty ? 'photo.jpg' : file.name;
    final mime = _detectMime(bytes, name, file.mimeType);
    return PickedPhoto(bytes: bytes, filename: name, mimeType: mime);
  }

  static String _detectMime(Uint8List bytes, String filename, String? declared) {
    if (bytes.length >= 8 &&
        bytes[0] == 0x89 &&
        bytes[1] == 0x50 &&
        bytes[2] == 0x4E &&
        bytes[3] == 0x47) {
      return 'image/png';
    }
    if (bytes.length >= 3 && bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF) {
      return 'image/jpeg';
    }
    if (bytes.length >= 12 &&
        bytes[0] == 0x52 &&
        bytes[1] == 0x49 &&
        bytes[2] == 0x46 &&
        bytes[3] == 0x46 &&
        bytes[8] == 0x57 &&
        bytes[9] == 0x45 &&
        bytes[10] == 0x42 &&
        bytes[11] == 0x50) {
      return 'image/webp';
    }
    final lower = filename.toLowerCase();
    if (lower.endsWith('.png')) return 'image/png';
    if (lower.endsWith('.webp')) return 'image/webp';
    if (declared != null && declared.startsWith('image/')) return declared;
    return 'image/jpeg';
  }
}
