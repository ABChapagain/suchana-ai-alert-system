import 'dart:async';
import 'dart:convert';
import 'dart:math';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../config/environment.dart';

class RealtimeService {
  final String token;
  final _events = StreamController<Map<String, dynamic>>.broadcast();
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _retry, _ping;
  bool _closed = false;
  int _attempt = 0;
  DateTime _lastMessage = DateTime.now();
  RealtimeService(this.token);
  Stream<Map<String, dynamic>> get stream => _events.stream;

  Future<void> connect() async {
    if (_closed) return;
    _events.add({'type': 'connecting'});
    try {
      final channel = WebSocketChannel.connect(Uri.parse(Environment.wsUrl));
      _channel = channel;
      _subscription = channel.stream.listen(
        (raw) {
          try {
            final message = jsonDecode(raw as String) as Map<String, dynamic>;
            _lastMessage = DateTime.now();
            if (message['type'] == 'connected') _attempt = 0;
            _events.add(message);
          } catch (_) {
            if (!_closed) _events.add({'type': 'malformed_message'});
          }
        },
        onError: (Object error) => _disconnected(),
        onDone: _disconnected,
      );
      await channel.ready.timeout(const Duration(seconds: 10));
      if (_closed) {
        await channel.sink.close();
        return;
      }
      channel.sink.add(jsonEncode({'type': 'authenticate', 'token': token}));
      _lastMessage = DateTime.now();
      _ping = Timer.periodic(const Duration(seconds: 15), (_) {
        if (DateTime.now().difference(_lastMessage).inSeconds > 45) {
          _disconnected();
          return;
        }
        try {
          channel.sink.add(jsonEncode({'type': 'ping'}));
        } catch (_) {
          _disconnected();
        }
      });
    } catch (_) {
      _disconnected();
    }
  }

  void _disconnected() {
    if (_closed || _retry != null) return;
    _ping?.cancel();
    _subscription?.cancel();
    if (_channel?.closeCode == 4401) {
      _events.add({'type': 'unauthorized'});
      return;
    }
    _channel?.sink.close();
    _events.add({'type': 'disconnected'});
    final seconds = min(30, pow(2, min(_attempt++, 5)).toInt());
    _retry = Timer(Duration(seconds: seconds), () {
      _retry = null;
      unawaited(connect());
    });
  }

  void dispose() {
    _closed = true;
    _retry?.cancel();
    _ping?.cancel();
    _subscription?.cancel();
    _channel?.sink.close();
    _events.close();
  }
}
