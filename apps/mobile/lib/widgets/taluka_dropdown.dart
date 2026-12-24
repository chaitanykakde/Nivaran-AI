import 'package:flutter/material.dart';

/// Inline dropdown shown when `broad_location_taluka` is a missing required
/// field. Populated from `GET /api/reference/talukas`. Selecting a value
/// triggers [onSelected], which the parent sends as a `/reply`.
class TalukaDropdown extends StatefulWidget {
  const TalukaDropdown({
    super.key,
    required this.talukas,
    required this.label,
    required this.hint,
    required this.onSelected,
    this.enabled = true,
  });

  final List<String> talukas;
  final String label;
  final String hint;
  final ValueChanged<String> onSelected;
  final bool enabled;

  @override
  State<TalukaDropdown> createState() => _TalukaDropdownState();
}

class _TalukaDropdownState extends State<TalukaDropdown> {
  String? _value;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.map_outlined, size: 20, color: scheme.primary),
                const SizedBox(width: 8),
                Text(
                  widget.label,
                  style: Theme.of(context)
                      .textTheme
                      .titleSmall
                      ?.copyWith(fontWeight: FontWeight.w600),
                ),
              ],
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              value: _value,
              isExpanded: true,
              hint: Text(widget.hint),
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.place_outlined),
              ),
              items: [
                for (final t in widget.talukas)
                  DropdownMenuItem(value: t, child: Text(t)),
              ],
              onChanged: widget.enabled
                  ? (v) {
                      if (v == null) return;
                      setState(() => _value = v);
                      widget.onSelected(v);
                    }
                  : null,
            ),
          ],
        ),
      ),
    );
  }
}
