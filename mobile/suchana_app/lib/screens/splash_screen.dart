import 'package:flutter/material.dart';

class SplashScreen extends StatelessWidget {
  const SplashScreen({super.key});
  @override
  Widget build(BuildContext context) => const Scaffold(
    body: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.forest_outlined, size: 64),
          SizedBox(height: 16),
          Text(
            'Suchana',
            style: TextStyle(fontSize: 34, fontWeight: FontWeight.bold),
          ),
          SizedBox(height: 8),
          Text('Elephant Detection and Alert System'),
          SizedBox(height: 32),
          CircularProgressIndicator(),
        ],
      ),
    ),
  );
}
