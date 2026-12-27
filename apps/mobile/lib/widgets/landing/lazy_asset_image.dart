import 'package:flutter/material.dart';
import '../../theme.dart';
import 'loading_skeleton.dart';

/// Starts the asset request only when its reserved box approaches the viewport.
/// Once requested it remains mounted, preserving the image cache on return scroll.
class LazyAssetImage extends StatefulWidget {
  const LazyAssetImage(this.asset,
      {super.key,
      this.width,
      this.height,
      this.fit = BoxFit.cover,
      this.alignment = Alignment.center,
      this.cacheWidth,
      this.semanticLabel,
      this.excludeFromSemantics = false});
  final String asset;
  final double? width, height;
  final BoxFit fit;
  final Alignment alignment;
  final int? cacheWidth;
  final String? semanticLabel;
  final bool excludeFromSemantics;
  @override
  State<LazyAssetImage> createState() => _LazyAssetImageState();
}

class _LazyAssetImageState extends State<LazyAssetImage> {
  ScrollPosition? _position;
  bool _requested = false;
  bool _scheduled = false;
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final position = Scrollable.maybeOf(context)?.position;
    if (position != _position) {
      _position?.removeListener(_scheduleCheck);
      _position = position;
      _position?.addListener(_scheduleCheck);
    }
    _scheduleCheck();
  }

  void _scheduleCheck() {
    if (_requested || _scheduled) return;
    _scheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _scheduled = false;
      if (!mounted || _requested) return;
      final box = context.findRenderObject();
      if (box is! RenderBox || !box.hasSize || !box.attached) return;
      final rect = box.localToGlobal(Offset.zero) & box.size;
      final viewport = Offset.zero & MediaQuery.sizeOf(context);
      if (rect.overlaps(viewport.inflate(240))) {
        setState(() => _requested = true);
      }
    });
  }

  @override
  void dispose() {
    _position?.removeListener(_scheduleCheck);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    // Also recheck when layout or viewport metrics cause this widget to rebuild.
    MediaQuery.sizeOf(context);
    _scheduleCheck();
    return SizedBox(
      width: widget.width,
      height: widget.height,
      child: _requested
          ? Image.asset(widget.asset,
              fit: widget.fit,
              alignment: widget.alignment,
              cacheWidth: widget.cacheWidth,
              semanticLabel: widget.semanticLabel,
              excludeFromSemantics: widget.excludeFromSemantics,
              frameBuilder: (_, child, frame, synchronous) =>
                  synchronous || frame != null
                      ? child
                      : Stack(fit: StackFit.passthrough, children: [
                          child,
                          const Positioned.fill(
                              child: LoadingSkeleton(animate: true))
                        ]),
              errorBuilder: (_, __, ___) => Semantics(
                  label: widget.semanticLabel,
                  child: const ColoredBox(
                      color: AppColors.indigoSoft,
                      child: Center(
                          child: Icon(Icons.image_not_supported_outlined,
                              color: AppColors.muted)))))
          : Semantics(
              label: widget.semanticLabel,
              image: true,
              excludeSemantics: widget.excludeFromSemantics,
              child: const LoadingSkeleton()),
    );
  }
}
