import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../domain/auth_user.dart';
import '../providers/auth_providers.dart';
import '../../../public_session/providers/anonymous_public_session_provider.dart';

class PublicHomePage extends ConsumerWidget {
  const PublicHomePage({super.key});

  static const _features = <({String id, String title, IconData icon})>[
    (
      id: 'accident-detection',
      title: 'Accident detection',
      icon: Icons.sensors,
    ),
    (
      id: 'emergency-contacts',
      title: 'Emergency contacts',
      icon: Icons.contacts,
    ),
    (
      id: 'first-aid',
      title: 'First aid information',
      icon: Icons.medical_services,
    ),
    (
      id: 'anonymous-report',
      title: 'Anonymous incident report',
      icon: Icons.campaign,
    ),
    (
      id: 'incident-status',
      title: 'Track an incident',
      icon: Icons.track_changes,
    ),
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(anonymousPublicSessionProvider);
    final user = ref.watch(authProvider).user;

    return Scaffold(
      appBar: AppBar(
        title: const Text('LifeLink AI'),
        actions: [
          if (user?.role == UserRole.publicUser)
            IconButton(
              key: const Key('public-account-button'),
              tooltip: 'Account',
              onPressed: () => context.push('/account'),
              icon: const Icon(Icons.account_circle_outlined),
            ),
          TextButton.icon(
            onPressed: () => context.push('/staff/login'),
            icon: const Icon(Icons.badge_outlined),
            label: const Text('Staff access'),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              'Emergency help',
              style: Theme.of(
                context,
              ).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(
              session.isAnonymous && user == null
                  ? 'Your emergency access is ready.'
                  : 'Signed in as ${user?.fullName ?? 'Public user'}.',
              style: Theme.of(context).textTheme.bodyLarge,
            ),
            const SizedBox(height: 20),
            SizedBox(
              height: 84,
              child: FilledButton.icon(
                key: const Key('public-sos-button'),
                style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFFB71C1C),
                  foregroundColor: Colors.white,
                ),
                onPressed: () => context.push('/integration/sos'),
                icon: const Icon(Icons.sos, size: 32),
                label: const Text(
                  'SOS  ·  Emergency help',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                ),
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'SOS service is not connected yet. No emergency request is sent from this preview.',
              style: TextStyle(color: Color(0xFF8B0000)),
            ),
            const SizedBox(height: 20),
            for (final feature in _features)
              Card(
                child: ListTile(
                  leading: Icon(feature.icon, color: const Color(0xFFB71C1C)),
                  title: Text(feature.title),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push(
                    feature.id == 'first-aid'
                        ? '/first-aid'
                        : '/integration/${feature.id}',
                  ),
                ),
              ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
  }
}
