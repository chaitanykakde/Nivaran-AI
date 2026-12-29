import 'package:flutter/material.dart';

import '../api/models.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

/// Taluka, address, and landmark fields used after GPS or manual entry.
///
/// A Google Maps suggestion is shown for the citizen to check. Editing it
/// makes the address the citizen's own; confirming it sends only the flag.
class LocationDetailsForm extends StatefulWidget {
  const LocationDetailsForm({super.key, required this.controller});

  final IntakeController controller;

  @override
  State<LocationDetailsForm> createState() => _LocationDetailsFormState();
}

class _LocationDetailsFormState extends State<LocationDetailsForm> {
  late final TextEditingController _taluka;
  late final TextEditingController _address;
  late final TextEditingController _landmark;
  late bool _useSuggestion;
  String? _error;

  IntakeController get _c => widget.controller;

  DraftCard get _card => _c.session?.draftCard ?? const DraftCard();

  String? get _suggestion {
    final value = _c.session?.googleAddressSuggestion?.trim();
    return (value == null || value.isEmpty) ? null : value;
  }

  @override
  void initState() {
    super.initState();
    final card = _card;
    _taluka = TextEditingController(text: card.broadLocationTaluka ?? '');
    final seededAddress = card.address ??
        ((card.nearbyLandmark ?? '').isEmpty
            ? (card.broadLocationLocality ?? '')
            : '');
    _address = TextEditingController(text: seededAddress);
    _landmark = TextEditingController(text: card.nearbyLandmark ?? '');
    _useSuggestion = _suggestion != null;
  }

  @override
  void dispose() {
    _taluka.dispose();
    _address.dispose();
    _landmark.dispose();
    super.dispose();
  }

  void _submit() {
    final taluka = _taluka.text.trim();
    final landmark = _landmark.text.trim();
    final address = _useSuggestion ? '' : _address.text.trim();
    if (taluka.isEmpty) {
      setState(() => _error = _c.t('talukaRequired'));
      return;
    }
    if (!_useSuggestion && address.isEmpty && landmark.isEmpty) {
      setState(() => _error = _c.t('spotRequired'));
      return;
    }
    _c.saveLocationDetails(
      taluka: taluka,
      address: address,
      landmark: landmark,
      confirmSuggestion: _useSuggestion,
    );
  }

  @override
  Widget build(BuildContext context) {
    final busy = _c.busy;
    final talukas = _c.talukas;
    final suggestion = _suggestion;
    final shownAddress =
        _useSuggestion && suggestion != null ? suggestion : _address.text;
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (talukas.isNotEmpty)
            DropdownButtonFormField<String>(
              key: const Key('location-taluka'),
              initialValue: talukas.contains(_taluka.text)
                  ? _taluka.text
                  : (_taluka.text.isEmpty ? null : _taluka.text),
              decoration: InputDecoration(
                labelText: _c.t('talukaLabel'),
                border: const OutlineInputBorder(),
              ),
              items: [
                if (_taluka.text.isNotEmpty && !talukas.contains(_taluka.text))
                  DropdownMenuItem(
                      value: _taluka.text, child: Text(_taluka.text)),
                for (final name in talukas)
                  DropdownMenuItem(value: name, child: Text(name)),
              ],
              onChanged: busy
                  ? null
                  : (value) {
                      setState(() {
                        _taluka.text = value ?? '';
                        if (value != _card.broadLocationTaluka) {
                          _useSuggestion = false;
                        }
                        _error = null;
                      });
                    },
            )
          else
            TextField(
              key: const Key('location-taluka'),
              controller: _taluka,
              enabled: !busy,
              decoration: InputDecoration(
                labelText: _c.t('talukaLabel'),
                hintText: 'Nanded',
                border: const OutlineInputBorder(),
              ),
              onChanged: (_) => setState(() => _error = null),
            ),
          const SizedBox(height: 10),
          TextFormField(
            key: ValueKey('location-address-$shownAddress-$_useSuggestion'),
            initialValue: shownAddress,
            enabled: !busy,
            maxLength: _useSuggestion ? null : 160,
            decoration: InputDecoration(
              labelText: _c.t('exactAddress'),
              hintText: _c.t('exactAddressHint'),
              border: const OutlineInputBorder(),
              counterText: '',
            ),
            onChanged: (value) {
              setState(() {
                _useSuggestion = false;
                _address.text =
                    value.length > 160 ? value.substring(0, 160) : value;
                _error = null;
              });
            },
          ),
          const SizedBox(height: 10),
          TextField(
            key: const Key('location-landmark'),
            controller: _landmark,
            enabled: !busy,
            maxLength: 160,
            decoration: InputDecoration(
              labelText: _c.t('nearbyLandmark'),
              hintText: _c.t('nearbyLandmarkHint'),
              border: const OutlineInputBorder(),
              counterText: '',
            ),
            onChanged: (_) => setState(() => _error = null),
          ),
          if (_useSuggestion && suggestion != null) ...[
            const SizedBox(height: 8),
            Text(
              '${_c.t('checkSuggestedAddress')} Google Maps',
              style: const TextStyle(color: AppColors.muted, fontSize: 12),
            ),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                key: const Key('different-address'),
                onPressed: busy
                    ? null
                    : () => setState(() {
                          _useSuggestion = false;
                          _address.text = '';
                        }),
                child: Text(_c.t('differentAddress')),
              ),
            ),
          ],
          if (_c.talukasUnavailable)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(
                _c.t('talukaDirectoryUnavailable'),
                style: const TextStyle(color: AppColors.muted, fontSize: 12),
              ),
            ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(_error!,
                  style: const TextStyle(color: AppColors.rose, fontSize: 13)),
            ),
          const SizedBox(height: 10),
          FilledButton.icon(
            key: const Key('save-location-details'),
            onPressed: busy ? null : _submit,
            icon: const Icon(Icons.place_outlined, size: 18),
            label: Text(_c.t('saveLocationDetails')),
          ),
          const SizedBox(height: 6),
          Text(
            _c.t('gpsOnlyAtSpot'),
            style: const TextStyle(color: AppColors.muted, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
