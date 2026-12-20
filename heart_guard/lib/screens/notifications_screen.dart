import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/patient_data.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';

class NotificationsScreen extends StatelessWidget {
  const NotificationsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    final items = data.notifications;
    return RefreshIndicator(
      onRefresh: data.loadNotifications,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
        children: [
          SectionTitle(
            data.unreadCount > 0
                ? '${data.unreadCount} new ${data.unreadCount == 1 ? 'update' : 'updates'}'
                : 'Monitoring updates',
            trailing: data.unreadCount > 0
                ? TextButton.icon(
                    key: const Key('mark-all-read'),
                    onPressed: data.markAllRead,
                    icon: const Icon(Icons.done_all, size: 20),
                    label: const Text('Mark all read'),
                  )
                : null,
          ),
          const Text(
            'These updates tell you what the monitoring system has shared with your care team. '
            'They are not medical advice.',
            style: TextStyle(fontSize: 14.5, color: HG.navyMuted, height: 1.4),
          ),
          const SizedBox(height: 12),
          if (data.notificationsError != null) ...[
            ErrorPanel('Updates could not be loaded: ${data.notificationsError}', onRetry: data.loadNotifications),
            const SizedBox(height: 10),
          ],
          if (items == null && data.notificationsError == null)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (items != null && items.isEmpty)
            const EmptyPanel('You have no monitoring updates.', icon: Icons.notifications_none)
          else if (items != null)
            for (final n in items) _UpdateCard(n: n, onRead: () => data.markRead(n)),
          const SizedBox(height: 12),
          const ResearchNotice(compact: true),
        ],
      ),
    );
  }
}

class _UpdateCard extends StatelessWidget {
  const _UpdateCard({required this.n, required this.onRead});

  final PatientNotification n;
  final VoidCallback onRead;

  @override
  Widget build(BuildContext context) {
    final headline = patientHeadline(n.message);
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Semantics(
        button: !n.isRead,
        label: n.isRead ? 'Read update' : 'New update. Double tap to mark as read',
        child: Card(
          color: n.isRead ? Colors.white : const Color(0xFFF1FAF8),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: BorderSide(color: n.isRead ? HG.border : const Color(0xFF99D5CC)),
          ),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: n.isRead ? null : onRead,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    n.isRead ? Icons.mark_email_read_outlined : Icons.mark_email_unread_outlined,
                    color: n.isRead ? HG.navyMuted : HG.teal,
                    size: 26,
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          headline,
                          style: TextStyle(
                            fontSize: 16,
                            height: 1.4,
                            fontWeight: n.isRead ? FontWeight.w500 : FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 12,
                          runSpacing: 4,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Text(fmtFriendly(n.createdAt), style: const TextStyle(fontSize: 14, color: HG.navyMuted)),
                            Text(
                              n.isRead ? 'Read' : 'Tap to mark read',
                              style: TextStyle(
                                fontSize: 14,
                                color: n.isRead ? HG.navyMuted : HG.teal,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
