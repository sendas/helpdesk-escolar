import { api } from '../boot/axios'

export interface School { id: number; name: string; short_name: string; address?: string }
export interface Room { id: number; school_id: number; code?: string | null; name: string; kind: string; label: string; active: boolean }
export interface RecentRoomTicket { id: number; title: string; status: string; created_at: string; can_open: boolean }
export interface Category { id: number; name: string; description?: string; email_to?: string; color: string; icon: string; sla_hours: number; warning_enabled?: boolean; warning_text?: string; room_required?: boolean; access_kind?: string | null }
export interface UserBrief { id: number; username: string; email: string; display_name: string; department?: string; role: string; role_label?: string; effective_role_key?: string; is_technician?: boolean }
export interface HelpdeskGroupBrief { id: number; name: string; description?: string; members?: UserBrief[] }

export interface TicketListItem {
  id: number; title: string; status: string; priority: string
  created_at: string; updated_at: string; creator_email_notifications: boolean; is_escalated: boolean; provider_ref?: string | null; closed_via_email?: boolean
  creator: UserBrief; assignee?: UserBrief; assignees?: UserBrief[]; group?: HelpdeskGroupBrief; watchers?: UserBrief[]; category: Category; school?: School; room?: Room | null
}
export interface Comment { id: number; body: string; is_internal: boolean; created_at: string; updated_at?: string; remind_at?: string | null; reminder_sent_at?: string | null; private_to?: UserBrief | null; author: UserBrief }
export interface Attachment { id: number; original_name: string; content_type: string; size: number; created_at: string; comment_id?: number | null }
export interface TicketEvent { id: number; event_type: string; message: string; created_at: string; actor?: UserBrief | null }
export interface TicketDetail extends TicketListItem { description: string; comments: Comment[]; attachments: Attachment[]; events: TicketEvent[] }
export interface PaginatedTickets { items: TicketListItem[]; total: number; page: number; size: number }
export interface KnowledgeArticle { id: number; title: string; body: string; is_published: boolean; category_id?: number | null; category?: Category | null; updated_at: string }

export async function getTickets(params: { page?: number; size?: number; status?: string; status_in?: string[]; overdue?: boolean; expiring?: boolean; category_id?: number; category_ids?: number[]; exclude_category_ids?: number[]; school_id?: number; assignee_id?: number; priority?: string; search?: string; admin?: boolean; is_escalated?: boolean }) {
  const prefix = params.admin ? '/api/v1/admin' : '/api/v1'
  const p = { ...params }
  delete (p as any).admin
  // repeat array keys (?a=1&a=2) — the format FastAPI expects for list query params
  const { data } = await api.get<PaginatedTickets>(`${prefix}/tickets`, { params: p, paramsSerializer: { indexes: null } })
  return data
}

export async function getTicket(id: number) {
  const { data } = await api.get<TicketDetail>(`/api/v1/tickets/${id}`)
  return data
}

export async function createTicket(payload: { title: string; description: string; category_id: number; school_id: number; priority: string; watcher_ids?: number[]; group_ids?: number[]; assignee_ids?: number[]; creator_email_notifications?: boolean; escalate?: boolean; room_id?: number | null; confirm_duplicate?: boolean }) {
  const { data } = await api.post<TicketDetail>('/api/v1/tickets', payload)
  return data
}

// With commentId the file belongs to that reply and is only seen by who can see it (private message, internal note)
export async function uploadTicketAttachment(ticketId: number, file: File, commentId: number | null = null) {
  const payload = new FormData()
  payload.append('file', file)
  if (commentId) payload.append('comment_id', String(commentId))
  const { data } = await api.post<Attachment>(`/api/v1/tickets/${ticketId}/attachments`, payload)
  return data
}

export async function updateTicket(id: number, payload: Partial<{ status: string; assignee_id: number | null; assignee_ids: number[]; group_id: number | null; priority: string; creator_email_notifications: boolean; title: string; description: string }>) {
  const { data } = await api.patch<TicketDetail>(`/api/v1/tickets/${id}`, payload)
  return data
}

// Rooms of each school (the agrupamento's list of spaces)
export async function getRooms(schoolId?: number | null, all = false) {
  const { data } = await api.get<Room[]>('/api/v1/rooms', { params: { school_id: schoolId ?? undefined, all: all || undefined } })
  return data
}
export async function getRoomRecent(roomId: number) {
  const { data } = await api.get<{ days: number; room: string; tickets: RecentRoomTicket[] }>(`/api/v1/rooms/${roomId}/recent`)
  return data
}
export async function saveRoom(room: { id?: number; school_id: number; code?: string | null; name: string; kind: string; active: boolean }) {
  const { id, ...body } = room
  const { data } = id ? await api.put<Room>(`/api/v1/rooms/${id}`, body) : await api.post<Room>('/api/v1/rooms', body)
  return data
}
export async function deleteRoom(id: number) { await api.delete(`/api/v1/rooms/${id}`) }
export async function getRoomLists() {
  const { data } = await api.get<{ key: string; name: string; count: number }[]>('/api/v1/rooms/lists')
  return data
}
export async function importRooms(schoolId: number, key: string) {
  const { data } = await api.post<{ added: number }>('/api/v1/rooms/import', { school_id: schoolId, key })
  return data
}

export async function setProviderRef(ticketId: number, ref: string | null) {
  const { data } = await api.put<TicketDetail>(`/api/v1/tickets/${ticketId}/provider-ref`, { ref })
  return data
}

export async function fetchAttachmentBlob(ticketId: number, attachmentId: number): Promise<string> {
  const resp = await api.get(`/api/v1/tickets/${ticketId}/attachments/${attachmentId}/download`, { responseType: 'blob' })
  return URL.createObjectURL(resp.data)
}

export async function downloadAttachment(ticketId: number, attachmentId: number, filename: string) {
  const url = await fetchAttachmentBlob(ticketId, attachmentId)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}

export async function adminUpdateTicket(id: number, payload: Partial<{ status: string; room_id: number | null; assignee_id: number | null; assignee_ids: number[]; group_id: number | null; priority: string; creator_email_notifications: boolean; title: string; description: string }>) {
  const { data } = await api.patch<TicketDetail>(`/api/v1/admin/tickets/${id}`, payload)
  return data
}

export async function escalateTicket(id: number) {
  const { data } = await api.post<TicketDetail>(`/api/v1/tickets/${id}/escalate`)
  return data
}

export async function deescalateTicket(id: number) {
  const { data } = await api.post<TicketDetail>(`/api/v1/tickets/${id}/deescalate`)
  return data
}

export async function escalateComment(ticketId: number, commentId: number) {
  await api.post(`/api/v1/tickets/${ticketId}/comments/${commentId}/escalate`)
}

export async function restoreBackup(file: File) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post<{ restored: boolean; counts: Record<string, number> }>('/api/v1/admin/backup/restore/json', form)
  return data
}

export async function restoreFullZip(file: File) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post<{ restored: boolean; counts: Record<string, number> }>('/api/v1/admin/backup/restore/zip', form)
  return data
}

export async function testSmtp() {
  const { data } = await api.post<{ sent_to: string }>('/api/v1/admin/mail/test')
  return data
}

export async function testOneDrive() {
  const { data } = await api.post<{ ok: boolean; user: string; folder: string }>('/api/v1/admin/onedrive/test')
  return data
}

export async function addWatcher(ticketId: number, userId: number) {
  const { data } = await api.post<TicketDetail>(`/api/v1/tickets/${ticketId}/watchers`, { user_id: userId })
  return data
}

export async function removeWatcher(ticketId: number, userId: number) {
  const { data } = await api.delete<TicketDetail>(`/api/v1/tickets/${ticketId}/watchers/${userId}`)
  return data
}

export async function adminBulkUpdateTickets(payload: { ids: number[]; status?: string; assignee_id?: number | null; assignee_ids?: number[]; group_id?: number | null; priority?: string; creator_email_notifications?: boolean }) {
  const { data } = await api.patch<TicketDetail[]>('/api/v1/admin/tickets/bulk', payload)
  return data
}

export async function adminBulkActionTickets(payload: { ids: number[]; action: 'archive' | 'delete' }) {
  const { data } = await api.post<{ affected: number }>('/api/v1/admin/tickets/bulk-action', payload)
  return data
}

export async function syncMailReplies() {
  // Pode demorar mais do que o timeout global de 15s (leitura da mailbox + notificações)
  const { data } = await api.post<{ processed: number; skipped: number; provider?: string }>('/api/v1/admin/mail/sync', null, { timeout: 120000 })
  return data
}

export async function forceSyncMailReplies() {
  // Processa até 200 emails (Graph: 1 pedido por email para marcar como lido) — precisa de timeout longo
  const { data } = await api.post<{ processed: number; skipped: number; provider?: string }>('/api/v1/admin/mail/sync/force', null, { timeout: 120000 })
  return data
}

export interface MyReminder { id: string; remind_at: string; note: string | null; source: 'lembrete' | 'resposta' }

export async function getMyReminders(ticketId: number) {
  const { data } = await api.get<MyReminder[]>(`/api/v1/tickets/${ticketId}/reminders`)
  return data
}

export async function createReminder(ticketId: number, remind_at: string, note: string | null = null) {
  const { data } = await api.post<MyReminder[]>(`/api/v1/tickets/${ticketId}/reminders`, { remind_at, note })
  return data
}

export async function setMyReminder(ticketId: number, remind_at: string) {
  const { data } = await api.put<MyReminder[]>(`/api/v1/tickets/${ticketId}/reminders/mine`, { remind_at })
  return data
}

export async function clearMyReminder(ticketId: number) {
  const { data } = await api.delete<MyReminder[]>(`/api/v1/tickets/${ticketId}/reminders/mine`)
  return data
}

export async function deleteReminder(ticketId: number, id: string) {
  const { data } = await api.delete<MyReminder[]>(`/api/v1/tickets/${ticketId}/reminders/${id}`)
  return data
}

export async function markTicketsRead(ids: number[]) {
  if (!ids.length) return
  await api.post('/api/v1/tickets/mark-read', { ids })
}

export async function markTicketUnread(id: number) {
  await api.post(`/api/v1/tickets/${id}/unread`)
}

export async function addComment(ticketId: number, body: string, is_internal = false, remind_at: string | null = null, private_to_ids: number[] = [], new_status: string | null = null, mention_ids: number[] = []) {
  const { data } = await api.post<Comment>(`/api/v1/tickets/${ticketId}/comments`, { body, is_internal, remind_at, private_to_ids, new_status, mention_ids })
  return data
}

export async function updateComment(ticketId: number, commentId: number, body: string) {
  const { data } = await api.patch<Comment>(`/api/v1/tickets/${ticketId}/comments/${commentId}`, { body })
  return data
}

export async function deleteComment(ticketId: number, commentId: number) {
  await api.delete(`/api/v1/tickets/${ticketId}/comments/${commentId}`)
}

export async function getRoutingRules() {
  const { data } = await api.get('/api/v1/admin/routing-rules')
  return data
}

export async function createRoutingRule(payload: { category_id?: number | null; school_id?: number | null; group_id?: number | null; assignee_id?: number | null; priority?: number }) {
  const { data } = await api.post('/api/v1/admin/routing-rules', payload)
  return data
}

export async function deleteRoutingRule(id: number) {
  await api.delete(`/api/v1/admin/routing-rules/${id}`)
}

export async function getCategories() {
  const { data } = await api.get<Category[]>('/api/v1/categories')
  return data
}

export async function createCategory(payload: { name: string; description?: string; email_to?: string; color: string; icon: string; sla_hours: number; warning_enabled?: boolean; warning_text?: string; room_required?: boolean }) {
  const { data } = await api.post<Category>('/api/v1/categories', payload)
  return data
}

export async function updateCategory(id: number, payload: Partial<{ name: string; description?: string; email_to?: string; color: string; icon: string; sla_hours: number; warning_enabled: boolean; warning_text: string; room_required: boolean }>) {
  const { data } = await api.patch<Category>(`/api/v1/categories/${id}`, payload)
  return data
}

export async function deleteCategory(id: number) { await api.delete(`/api/v1/categories/${id}`) }

export async function getSchools() {
  const { data } = await api.get<School[]>('/api/v1/schools')
  return data
}

export async function createSchool(payload: { name: string; short_name: string; address?: string }) {
  const { data } = await api.post<School>('/api/v1/schools', payload)
  return data
}

export async function deleteSchool(id: number) { await api.delete(`/api/v1/schools/${id}`) }

export async function getAdminStats() {
  const { data } = await api.get('/api/v1/admin/stats')
  return data
}

export async function downloadBackup() {
  const resp = await api.get('/api/v1/admin/backup', { responseType: 'blob' })
  const url = URL.createObjectURL(resp.data)
  const a = document.createElement('a')
  a.href = url
  a.download = `helpdesk-backup-${new Date().toISOString().slice(0, 10)}.json`
  a.click()
  URL.revokeObjectURL(url)
}

export async function getBackupConfig() {
  const { data } = await api.get('/api/v1/admin/backup/config')
  return data
}

export async function updateBackupConfig(payload: { enabled: boolean; interval_hours: number; directory: string; retention: number; secondary_directory?: string; full_zip_enabled?: boolean; full_zip_retention?: number }) {
  const { data } = await api.patch('/api/v1/admin/backup/config', payload)
  return data
}

export async function runServerBackup() {
  const { data } = await api.post('/api/v1/admin/backup/run')
  return data as { filename: string; path: string; locations: string[]; secondary_error?: string }
}

export async function downloadFullBackup() {
  const resp = await api.get('/api/v1/admin/backup/full', { responseType: 'blob' })
  const url = URL.createObjectURL(resp.data)
  const a = document.createElement('a')
  a.href = url
  const today = new Date().toISOString().slice(0, 10)
  a.download = `helpdesk-full-${today}.zip`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}

export async function saveFullBackupToDisk() {
  const { data } = await api.post<{ filename: string; path: string }>('/api/v1/admin/backup/full/save')
  return data
}

export interface BackupHistoryEntry {
  id: number
  filename: string
  path: string
  locations: string[]
  date: string
  ok: boolean
  source: 'manual' | 'auto'
  backup_type?: 'json' | 'zip'
  secondary_error?: string
  onedrive_error?: string
  error?: string
}

export async function getBackupHistory() {
  const { data } = await api.get<BackupHistoryEntry[]>('/api/v1/admin/backup/history')
  return data
}

export async function getKnowledgeArticles(admin = false) {
  const { data } = await api.get<KnowledgeArticle[]>(admin ? '/api/v1/knowledge/admin' : '/api/v1/knowledge')
  return data
}

export async function createKnowledgeArticle(payload: { title: string; body: string; category_id?: number | null; is_published?: boolean }) {
  const { data } = await api.post<KnowledgeArticle>('/api/v1/knowledge/admin', payload)
  return data
}

export async function updateKnowledgeArticle(id: number, payload: Partial<{ title: string; body: string; category_id: number | null; is_published: boolean }>) {
  const { data } = await api.patch<KnowledgeArticle>(`/api/v1/knowledge/admin/${id}`, payload)
  return data
}

export async function deleteKnowledgeArticle(id: number) {
  await api.delete(`/api/v1/knowledge/admin/${id}`)
}

export async function getVapidPublicKey(): Promise<string> {
  const { data } = await api.get<{ public_key: string }>('/api/v1/notifications/vapid-public-key')
  return data.public_key
}

export async function subscribePush(subscription: PushSubscriptionJSON) {
  await api.post('/api/v1/notifications/subscribe', {
    endpoint: subscription.endpoint,
    keys: { p256dh: subscription.keys?.p256dh ?? '', auth: subscription.keys?.auth ?? '' },
  })
}

export async function unsubscribePush(endpoint: string) {
  await api.delete('/api/v1/notifications/subscribe', { data: { endpoint } })
}

export async function testPush() {
  await api.post('/api/v1/notifications/test')
}

export interface MailLogEntry {
  id: number; event_type: string; message: string; created_at: string
  ticket_id: number; ticket_title?: string; actor_email?: string; actor_name?: string
}

export async function getMailLog(limit = 200) {
  const { data } = await api.get<MailLogEntry[]>('/api/v1/admin/mail/log', { params: { limit } })
  return data
}

export async function runInactivityCheck() {
  const { data } = await api.post<{ warned: number; closed: number }>('/api/v1/admin/inactivity/run')
  return data
}
