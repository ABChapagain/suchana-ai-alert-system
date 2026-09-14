import 'package:intl/intl.dart';

String displayTime(DateTime time) =>
    DateFormat('d MMM yyyy, h:mm a').format(time.toLocal());
String confidenceText(double value) => '${(value * 100).toStringAsFixed(1)}%';
