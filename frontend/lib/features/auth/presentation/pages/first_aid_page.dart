import 'package:flutter/material.dart';

class FirstAidPage extends StatelessWidget {
  const FirstAidPage({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Basic first aid')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: const [
          Text(
            'Call your local emergency service first for serious injuries.',
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
          ),
          SizedBox(height: 16),
          _FirstAidTip(
            title: 'Check the scene',
            detail:
                'Approach only if it is safe. Ask someone nearby to contact emergency services and follow their instructions.',
          ),
          _FirstAidTip(
            title: 'Avoid unnecessary movement',
            detail:
                'Do not move someone with a possible head, neck, or back injury unless there is immediate danger.',
          ),
          _FirstAidTip(
            title: 'Severe bleeding',
            detail:
                'If it is safe, apply firm, steady pressure with clean cloth or gauze while waiting for professional help.',
          ),
          _FirstAidTip(
            title: 'Stay with the person',
            detail:
                'Keep them as comfortable as possible, monitor their breathing and responsiveness, and do not give food or drink.',
          ),
          SizedBox(height: 12),
          Text(
            'This is general information, not a substitute for emergency services or professional medical advice.',
            style: TextStyle(color: Colors.black54),
          ),
        ],
      ),
    );
  }
}

class _FirstAidTip extends StatelessWidget {
  const _FirstAidTip({required this.title, required this.detail});

  final String title;
  final String detail;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(detail),
          ],
        ),
      ),
    );
  }
}
