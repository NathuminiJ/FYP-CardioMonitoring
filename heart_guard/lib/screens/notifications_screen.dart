import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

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
            'Monitoring updates',
            trailing: data.unreadCount > 0
                ? TextButton.icon(
                    key: const Key('mark-all-read'),
                    onPressed: data.markAllRead,
                    icon: const Icon(Icons.done_all, size: 18),
                    label: const Text('Mark all read'),
                  )
                : null,
          ),
          if (data.notificationsError != null) ...[
            ErrorPanel(data.notificationsError!, onRetry: data.loadNotifications),
            const SizedBox(height: 10),
          ],
          if (items == null && data.notificationsError == null)
            const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
          else if (items != null && items.isEmpty)
            const EmptyPanel('You have no monitoring updates.', icon: Icons.notifications_none)
          else if (items != null)
            for (final n in items)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  color: n.isRead ? Colors.white : const Color(0xFFF4FBFA),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: n.isRead ? null : () => data.markRead(n),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            margin: const EdgeInsets.only(top: 5),
                            width: 9,
                            height: 9,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: n.isRead ? Colors.transparent : HG.teal,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(n.message,
                                    style: TextStyle(
                                        fontSize: 14,
                                        height: 1.4,
                                        fontWeight: n.isRead ? FontWeight.w400 : FontWeight.w600)),
                                const SizedBox(height: 6),
                                Row(children: [
                                  Text(fmtDateTime(n.createdAt),
                                      style: const TextStyle(fontSize: 12, color: HG.navyMuted)),
                                  const Spacer(),
                                  Text(n.isRead ? 'Read' : 'Tap to mark read',
                                      style: TextStyle(
                                          fontSize: 12, color: n.isRead ? HG.navyMuted : HG.teal)),
                                ]),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
          const SizedBox(height: 12),
          const ResearchNotice(compact: true),
        ],
      ),
    );
  }
}
