import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';

/// Lays cards out in rows and stretches every card in a row to the same height.
///
/// Height is measured after each card is laid out at its real column width, so
/// wrapped text cannot overflow the way an intrinsic-height row can.
class EqualHeightGrid extends StatelessWidget {
  const EqualHeightGrid({
    super.key,
    required this.columns,
    required this.children,
    this.spacing = 12,
    this.runSpacing = 12,
  });

  final int columns;
  final List<Widget> children;
  final double spacing;
  final double runSpacing;

  @override
  Widget build(BuildContext context) {
    final cols = columns < 1 ? 1 : columns;
    final rows = <Widget>[];
    for (var start = 0; start < children.length; start += cols) {
      final end =
          start + cols > children.length ? children.length : start + cols;
      rows.add(_EqualHeightRow(
        columns: cols,
        spacing: spacing,
        children: children.sublist(start, end),
      ));
      if (end < children.length) {
        rows.add(SizedBox(height: runSpacing));
      }
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: rows,
    );
  }
}

class _EqualHeightRow extends MultiChildRenderObjectWidget {
  const _EqualHeightRow({
    required this.columns,
    required this.spacing,
    required super.children,
  });

  final int columns;
  final double spacing;

  @override
  RenderObject createRenderObject(BuildContext context) {
    return _RenderEqualHeightRow(columns: columns, spacing: spacing);
  }

  @override
  void updateRenderObject(
      BuildContext context, covariant _RenderEqualHeightRow renderObject) {
    renderObject
      ..columns = columns
      ..spacing = spacing;
  }
}

class _EqualHeightParentData extends ContainerBoxParentData<RenderBox> {}

class _RenderEqualHeightRow extends RenderBox
    with
        ContainerRenderObjectMixin<RenderBox, _EqualHeightParentData>,
        RenderBoxContainerDefaultsMixin<RenderBox, _EqualHeightParentData> {
  _RenderEqualHeightRow({required int columns, required double spacing})
      : _columns = columns,
        _spacing = spacing;

  int _columns;
  int get columns => _columns;
  set columns(int value) {
    if (_columns == value) return;
    _columns = value;
    markNeedsLayout();
  }

  double _spacing;
  double get spacing => _spacing;
  set spacing(double value) {
    if (_spacing == value) return;
    _spacing = value;
    markNeedsLayout();
  }

  @override
  void setupParentData(RenderBox child) {
    if (child.parentData is! _EqualHeightParentData) {
      child.parentData = _EqualHeightParentData();
    }
  }

  double _childWidth(double maxWidth) {
    final cols = _columns < 1 ? 1 : _columns;
    final gaps = _spacing * (cols - 1);
    final width = (maxWidth - gaps) / cols;
    return width < 0 ? 0 : width;
  }

  @override
  double computeMinIntrinsicHeight(double width) =>
      _maxChildIntrinsicHeight(width);

  @override
  double computeMaxIntrinsicHeight(double width) =>
      _maxChildIntrinsicHeight(width);

  double _maxChildIntrinsicHeight(double width) {
    if (!width.isFinite) return 0;
    final childWidth = _childWidth(width);
    var maxHeight = 0.0;
    var child = firstChild;
    while (child != null) {
      final height = child.getMaxIntrinsicHeight(childWidth);
      if (height > maxHeight) maxHeight = height;
      child = childAfter(child);
    }
    return maxHeight;
  }

  @override
  void performLayout() {
    final maxWidth = constraints.maxWidth;
    final childWidth = _childWidth(maxWidth);
    // Always measure unconstrained in height so the tallest card sets the row
    // height rather than a parent's (possibly finite) max-height hint.
    final loose = BoxConstraints(
      minWidth: childWidth,
      maxWidth: childWidth,
      maxHeight: double.infinity,
    );

    var maxHeight = 0.0;
    var child = firstChild;
    while (child != null) {
      child.layout(loose, parentUsesSize: true);
      if (child.size.height > maxHeight) maxHeight = child.size.height;
      child = childAfter(child);
    }

    final tight = BoxConstraints.tightFor(width: childWidth, height: maxHeight);
    var index = 0;
    child = firstChild;
    while (child != null) {
      child.layout(tight, parentUsesSize: true);
      final parentData = child.parentData! as _EqualHeightParentData;
      parentData.offset = Offset(index * (childWidth + _spacing), 0);
      index += 1;
      child = childAfter(child);
    }

    size = constraints.constrain(Size(maxWidth, maxHeight));
  }

  @override
  void paint(PaintingContext context, Offset offset) {
    defaultPaint(context, offset);
  }

  @override
  bool hitTestChildren(BoxHitTestResult result, {required Offset position}) {
    return defaultHitTestChildren(result, position: position);
  }
}
