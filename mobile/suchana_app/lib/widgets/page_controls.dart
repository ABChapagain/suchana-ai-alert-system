import 'package:flutter/material.dart';

class PageControls extends StatelessWidget {
  final int page, total;
  final ValueChanged<int> onChanged;
  const PageControls({
    super.key,
    required this.page,
    required this.total,
    required this.onChanged,
  });
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.all(12),
    child: Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        TextButton(
          onPressed: page > 1 ? () => onChanged(page - 1) : null,
          child: const Text('Previous'),
        ),
        Text('Page $page · $total records'),
        TextButton(
          onPressed: page * 20 < total ? () => onChanged(page + 1) : null,
          child: const Text('Next'),
        ),
      ],
    ),
  );
}
