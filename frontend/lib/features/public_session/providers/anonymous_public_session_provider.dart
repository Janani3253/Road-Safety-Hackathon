import 'package:flutter_riverpod/flutter_riverpod.dart';

class AnonymousPublicSession {
  const AnonymousPublicSession({required this.startedAt});

  final DateTime startedAt;
  bool get isAnonymous => true;
}

final anonymousPublicSessionProvider = Provider<AnonymousPublicSession>(
  (ref) => AnonymousPublicSession(startedAt: DateTime.now()),
);
