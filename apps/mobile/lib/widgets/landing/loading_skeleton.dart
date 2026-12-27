import 'package:flutter/material.dart';
import '../../theme.dart';

/// Reserved image structure, animated only while a visible image is decoding.
class LoadingSkeleton extends StatefulWidget {
  const LoadingSkeleton({super.key, this.animate = false});
  final bool animate;
  @override
  State<LoadingSkeleton> createState() => _LoadingSkeletonState();
}

class _LoadingSkeletonState extends State<LoadingSkeleton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _animation = AnimationController(
      vsync: this, duration: const Duration(milliseconds: 1400));
  bool _started = false;
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _syncAnimation();
  }

  @override
  void didUpdateWidget(LoadingSkeleton oldWidget) {
    super.didUpdateWidget(oldWidget);
    _syncAnimation();
  }

  void _syncAnimation() {
    if (widget.animate && !MediaQuery.disableAnimationsOf(context)) {
      if (!_started) {
        _started = true;
        _animation.repeat(count: 2);
      }
    } else {
      _animation.stop();
    }
  }

  @override
  void dispose() {
    _animation.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
          child: AnimatedBuilder(
        animation: _animation,
        builder: (context, _) => DecoratedBox(
            decoration: BoxDecoration(
                gradient: LinearGradient(
                    begin: Alignment(-2 + _animation.value * 4, -.4),
                    end: Alignment(-.5 + _animation.value * 4, .4),
                    colors: const [
                  AppColors.indigoSoft,
                  Color(0xFFF2F5F0),
                  AppColors.indigoSoft
                ])),
            child: Stack(fit: StackFit.expand, children: [
              const Center(
                  child: Icon(Icons.image_outlined,
                      size: 32, color: AppColors.border)),
              Positioned(
                  left: 16,
                  right: 16,
                  bottom: 12,
                  child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        FractionallySizedBox(
                            widthFactor: .42,
                            child: Container(
                                height: 9,
                                decoration: BoxDecoration(
                                    color: AppColors.border,
                                    borderRadius: BorderRadius.circular(6)))),
                        const SizedBox(height: 8),
                        FractionallySizedBox(
                            widthFactor: .65,
                            child: Container(
                                height: 7,
                                decoration: BoxDecoration(
                                    color:
                                        AppColors.border.withValues(alpha: .65),
                                    borderRadius: BorderRadius.circular(6)))),
                      ])),
            ])),
      ));
}
