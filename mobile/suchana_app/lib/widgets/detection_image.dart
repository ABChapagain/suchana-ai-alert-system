import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../providers/data_providers.dart';

class DetectionImage extends ConsumerWidget {
  final String path;
  final double height;
  final double? width;
  const DetectionImage({
    super.key,
    required this.path,
    this.height = 210,
    this.width,
  });
  @override
  Widget build(BuildContext context, WidgetRef ref) => ClipRRect(
    borderRadius: BorderRadius.circular(12),
    child: SizedBox(
      height: height,
      width: width,
      child: ref
          .watch(imageProvider(path))
          .when(
            data: (bytes) => Image.memory(
              bytes,
              fit: BoxFit.cover,
              gaplessPlayback: true,
              errorBuilder: (_, error, stack) =>
                  const Center(child: Icon(Icons.broken_image_outlined)),
            ),
            loading: () =>
                const Center(child: CircularProgressIndicator(strokeWidth: 2)),
            error: (_, stack) => InkWell(
              onTap: () => ref.invalidate(imageProvider(path)),
              child: const Center(
                child: Tooltip(
                  message: 'Image unavailable. Tap to retry',
                  child: Icon(Icons.broken_image_outlined),
                ),
              ),
            ),
          ),
    ),
  );
}
