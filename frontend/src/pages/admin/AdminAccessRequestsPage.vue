<template>
  <div class="hd-page ar-page">
    <p class="ar-intro">
      Pedidos do formulário <strong>"Não consigo entrar"</strong> do ecrã de entrada. Cada pedido é um ticket: abra-o para atribuir,
      responder (a resposta segue por email para a pessoa), escrever em privado à equipa ou encaminhar para a empresa de apoio.
      As <router-link to="/admin/settings">regras de encaminhamento</router-link> das categorias
      <em v-for="(c, i) in summary?.categories ?? []" :key="c.id">{{ i ? ' e ' : '' }}"{{ c.name }}"</em> aplicam-se a estes pedidos.
    </p>

    <div class="ar-toolbar">
      <div class="ar-tabs" role="tablist">
        <button v-for="t in tabs" :key="t.key" type="button" role="tab" :aria-selected="tab === t.key" class="ar-tab" :class="{ active: tab === t.key }" @click="setTab(t.key)">
          {{ t.label }}<span v-if="t.count !== null" class="ar-count">{{ t.count }}</span>
        </button>
      </div>
      <select v-model="kind" class="hd-select ar-kind" @change="load">
        <option value="">Todos os tipos</option>
        <option v-for="c in summary?.categories ?? []" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
      </select>
      <input v-model="search" class="hd-input ar-search" placeholder="Pesquisar nome, n.º de aluno, email…" @input="onSearch" />
      <button class="ar-import" type="button" :disabled="importing" title="Junta os pedidos repetidos da mesma pessoa num só ticket" @click="tidy">
        <span class="material-icons">merge</span> Juntar repetidos
      </button>
      <button class="ar-import" type="button" :disabled="importing"
              title="Lê os emails de aviso: cria os pedidos que faltam, fecha os que já foram respondidos por email e junta os repetidos" @click="importPrevious">
        <span class="material-icons">{{ importing ? 'hourglass_empty' : 'move_to_inbox' }}</span>
        {{ importing ? 'A verificar…' : 'Importar e rever emails de aviso' }}
      </button>
    </div>

    <div v-if="loading" class="ar-empty">A carregar…</div>
    <div v-else-if="!tickets.length" class="ar-empty">
      <span class="material-icons">mark_email_read</span>
      {{ tab === 'open' ? 'Não há pedidos em aberto.' : 'Sem pedidos.' }}
    </div>
    <template v-else>
      <!-- Select several (or all) to change their state at once -->
      <div class="ar-bulk" :class="{ active: selected.length }">
        <label class="ar-check-all">
          <input type="checkbox" :checked="allSelected" :indeterminate.prop="selected.length > 0 && !allSelected" @change="toggleAll" />
          {{ selected.length ? `${selected.length} selecionado${selected.length === 1 ? '' : 's'}` : `Selecionar todos (${tickets.length})` }}
        </label>
        <template v-if="selected.length">
          <select v-model="bulkStatus" class="hd-select ar-bulk-status" aria-label="Novo estado">
            <option value="" disabled>Mudar o estado para…</option>
            <option v-for="(label, key) in STATUS_LABELS" :key="key" :value="key">{{ label }}</option>
          </select>
          <button class="hd-btn hd-btn-primary" type="button" :disabled="!bulkStatus || applying" @click="applyStatus">
            {{ applying ? 'A aplicar…' : 'Aplicar' }}
          </button>
          <button class="ar-clear" type="button" @click="selected = []">Limpar seleção</button>
        </template>
      </div>
      <div class="ar-list">
        <div v-for="t in tickets" :key="t.id" class="ar-row" :class="{ picked: selected.includes(t.id) }">
          <input type="checkbox" class="ar-pick" :checked="selected.includes(t.id)" :aria-label="`Selecionar T-${t.id}`" @change="togglePick(t.id)" />
          <TicketRow :ticket="t" :done="['resolved', 'closed'].includes(t.status)" />
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
// Pedidos sem acesso: the tickets of the "Sem acesso…" categories (requests from the login screen form).
import { computed, onMounted, ref } from 'vue'
import TicketRow from '../../components/TicketRow.vue'
import { getAccessSummary, importPreviousAccessRequests, tidyAccessRequests, type AccessSummary } from '../../api/accessRequests'
import { adminBulkUpdateTickets, getTickets } from '../../api/tickets'
import { STATUS_LABELS, statusLabel } from '../../utils/ticketStatus'
import { confirmDialog, notifyError, notifySuccess } from '../../utils/feedback'

const OPEN = ['open', 'assigned', 'in_progress', 'waiting_user']
const summary = ref<AccessSummary | null>(null)
const tickets = ref<any[]>([])
const loading = ref(true)
const tab = ref<'open' | 'done' | 'all'>('open')
const kind = ref('')
const search = ref('')
const importing = ref(false)
const selected = ref<number[]>([])
const bulkStatus = ref('')
const applying = ref(false)
const allSelected = computed(() => tickets.value.length > 0 && selected.value.length === tickets.value.length)

function toggleAll() {
  selected.value = allSelected.value ? [] : tickets.value.map((t) => t.id)
}
function togglePick(id: number) {
  selected.value = selected.value.includes(id) ? selected.value.filter((x) => x !== id) : [...selected.value, id]
}

async function applyStatus() {
  if (!selected.value.length || !bulkStatus.value) return
  const n = selected.value.length
  const done = ['resolved', 'closed'].includes(bulkStatus.value)
  const ok = await confirmDialog(
    `Mudar ${n} pedido${n === 1 ? '' : 's'} para "${statusLabel(bulkStatus.value)}"?` +
      (done ? ' As pessoas que indicaram email recebem o aviso habitual de que o pedido foi ' + statusLabel(bulkStatus.value).toLowerCase() + '.' : ''),
    { ok: 'Aplicar' },
  )
  if (!ok) return
  applying.value = true
  try {
    await adminBulkUpdateTickets({ ids: selected.value, status: bulkStatus.value })
    notifySuccess(`${n} pedido${n === 1 ? '' : 's'} atualizado${n === 1 ? '' : 's'}.`)
    selected.value = []
    bulkStatus.value = ''
    await load()
  } catch (e) {
    notifyError(e, 'Não foi possível mudar o estado.')
  } finally {
    applying.value = false
  }
}

const tabs = computed(() => [
  { key: 'open' as const, label: 'Em aberto', count: summary.value?.open ?? null },
  { key: 'done' as const, label: 'Resolvidos e fechados', count: null },
  { key: 'all' as const, label: 'Todos', count: null },
])

async function load() {
  loading.value = true
  try {
    summary.value = await getAccessSummary()
    const ids = kind.value ? [Number(kind.value)] : summary.value.categories.map((c) => c.id)
    const status_in = tab.value === 'open' ? OPEN : tab.value === 'done' ? ['resolved', 'closed'] : undefined
    const d = await getTickets({ admin: true, size: 100, category_ids: ids, status_in, search: search.value.trim() || undefined })
    tickets.value = d.items
    selected.value = selected.value.filter((id) => d.items.some((t: any) => t.id === id))
  } catch (e) {
    notifyError(e, 'Não foi possível carregar os pedidos.')
  } finally {
    loading.value = false
  }
}

let timer: number | undefined
function onSearch() { window.clearTimeout(timer); timer = window.setTimeout(load, 250) }
function setTab(t: 'open' | 'done' | 'all') { tab.value = t; load() }

async function importPrevious() {
  const ok = await confirmDialog('Ler os emails de aviso "Sem acesso ao mail institucional" dos últimos 4 meses? Os pedidos que faltam são criados; os que já foram respondidos por email (no Outlook) ficam de fora ou são fechados; os repetidos da mesma pessoa são juntados num só ticket.', { ok: 'Verificar' })
  if (!ok) return
  importing.value = true
  try {
    const r = await importPreviousAccessRequests(120)
    const parts = [
      r.added && `${r.added} novo${r.added === 1 ? '' : 's'}`,
      r.joined + r.merged && `${r.joined + r.merged} repetido${r.joined + r.merged === 1 ? '' : 's'} juntado${r.joined + r.merged === 1 ? '' : 's'}`,
      r.answered_closed && `${r.answered_closed} já respondido${r.answered_closed === 1 ? '' : 's'} fechado${r.answered_closed === 1 ? '' : 's'}`,
      r.answered_skipped && `${r.answered_skipped} já respondido${r.answered_skipped === 1 ? '' : 's'} deixado${r.answered_skipped === 1 ? '' : 's'} de fora`,
    ].filter(Boolean)
    notifySuccess(parts.length ? parts.join(' · ') + '.' : 'Estava tudo em ordem.')
    await load()
  } catch (e) {
    notifyError(e, 'Não foi possível importar.')
  } finally {
    importing.value = false
  }
}

async function tidy() {
  importing.value = true
  try {
    const r = await tidyAccessRequests()
    notifySuccess(r.merged ? `${r.merged} pedido${r.merged === 1 ? '' : 's'} repetido${r.merged === 1 ? '' : 's'} juntado${r.merged === 1 ? '' : 's'}.` : 'Não havia pedidos repetidos.')
    await load()
  } catch (e) {
    notifyError(e, 'Não foi possível juntar os repetidos.')
  } finally {
    importing.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.ar-page { max-width: 1100px; }
.ar-intro { color: var(--c-muted); font-size: 13.5px; line-height: 1.5; margin: 0 0 14px; max-width: 860px; }
.ar-intro em { font-style: normal; font-weight: 700; color: var(--c-text); }
.ar-toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
.ar-tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.ar-tab { border: 1px solid var(--c-border); background: var(--c-surface); color: var(--c-muted); border-radius: 999px; padding: 5px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer; display: inline-flex; gap: 6px; align-items: center; }
.ar-tab.active { background: var(--c-primary); border-color: var(--c-primary); color: #fff; }
.ar-count { font-size: 11px; opacity: .85; }
.ar-kind { max-width: 260px; }
.ar-search { flex: 1; min-width: 200px; }
.ar-import { display: inline-flex; align-items: center; gap: 5px; background: none; border: 0; color: var(--c-primary); font-size: 12.5px; font-weight: 700; cursor: pointer; }
.ar-import .material-icons { font-size: 16px; }
.ar-import:disabled { opacity: .6; cursor: wait; }
.ar-empty { color: var(--c-muted); font-size: 13.5px; padding: 40px 10px; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 6px; }
.ar-empty .material-icons { font-size: 34px; }
.ar-list { display: flex; flex-direction: column; gap: 8px; }
.ar-bulk { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 8px 12px; margin-bottom: 8px; border: 1px solid var(--c-border); border-radius: 10px; background: var(--c-surface); }
.ar-bulk.active { border-color: var(--c-primary); box-shadow: inset 0 0 0 1px var(--c-primary); }
.ar-check-all { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 700; cursor: pointer; }
.ar-bulk-status { max-width: 240px; }
.ar-clear { background: none; border: 0; color: var(--c-muted); font-size: 12.5px; cursor: pointer; text-decoration: underline; }
.ar-row { display: flex; align-items: center; gap: 10px; }
.ar-row > :last-child { flex: 1; min-width: 0; }
.ar-pick, .ar-check-all input { width: 18px; height: 18px; accent-color: var(--c-primary); cursor: pointer; flex-shrink: 0; }
</style>
