// Pedidos sem acesso (backend app/api/v1/access_requests.py): each request is a ticket in the category
// "Sem acesso ao mail institucional" or "Sem acesso ao Inovar"
import { api } from '../boot/axios'

export interface AccessSummary { categories: { id: number; name: string; kind: 'mail' | 'inovar' }[]; waiting: number; open: number }

export async function getAccessSummary() {
  const { data } = await api.get<AccessSummary>('/api/v1/access-requests/summary')
  return data
}
// The requests that arrived before this section existed, read back from the alert emails
export interface ImportResult { added: number; joined: number; answered_closed: number; answered_skipped: number; merged: number; mailboxes: string[] }
// Also tidies up: requests already answered by email are closed or left out, repeats of one person are joined
export async function importPreviousAccessRequests(days = 120) {
  const { data } = await api.post<ImportResult>('/api/v1/access-requests/import-previous', { days })
  return data
}
// Join the repeated requests of the same person (no mailbox reading)
export async function tidyAccessRequests() {
  const { data } = await api.post<{ merged: number }>('/api/v1/access-requests/tidy')
  return data
}
