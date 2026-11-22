// Pedidos sem acesso (backend app/api/v1/access_requests.py): each request is a ticket in the category
// "Sem acesso ao mail institucional" or "Sem acesso ao Inovar"
import { api } from '../boot/axios'

export interface AccessSummary { categories: { id: number; name: string; kind: 'mail' | 'inovar' }[]; waiting: number; open: number }

export async function getAccessSummary() {
  const { data } = await api.get<AccessSummary>('/api/v1/access-requests/summary')
  return data
}
// The requests that arrived before this section existed, read back from the alert emails
export async function importPreviousAccessRequests(days = 120) {
  const { data } = await api.post<{ added: number; mailboxes: string[] }>('/api/v1/access-requests/import-previous', { days })
  return data
}
