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
      <button class="ar-import" type="button" :disabled="importing" title="Cria tickets para os pedidos que chegaram antes desta secção existir, a partir dos emails de aviso" @click="importPrevious">
        <span class="material-icons">{{ importing ? 'hourglass_empty' : 'move_to_inbox' }}</span>
        {{ importing ? 'A importar…' : 'Importar pedidos anteriores' }}
      </button>
    </div>

    <div v-if="loading" class="ar-empty">A carregar…</div>
    <div v-else-if="!tickets.length" class="ar-empty">
      <span class="material-icons">mark_email_read</span>
      {{ tab === 'open' ? 'Não há pedidos em aberto.' : 'Sem pedidos.' }}
    </div>
    <div v-else class="ar-list">
      <TicketRow v-for="t in tickets" :key="t.id" :ticket="t" :done="['resolved', 'closed'].includes(t.status)" />
    </div>
  </div>
</template>

<script setup lang="ts">
// Pedidos sem acesso: the tickets of the "Sem acesso…" categories (requests from the login screen form).
import { computed, onMounted, ref } from 'vue'
import TicketRow from '../../components/TicketRow.vue'
import { getAccessSummary, importPreviousAccessRequests, type AccessSummary } from '../../api/accessRequests'
import { getTickets } from '../../api/tickets'
import { confirmDialog, notifyError, notifySuccess } from '../../utils/feedback'

const OPEN = ['open', 'assigned', 'in_progress', 'waiting_user']
const summary = ref<AccessSummary | null>(null)
const tickets = ref<any[]>([])
const loading = ref(true)
const tab = ref<'open' | 'done' | 'all'>('open')
const kind = ref('')
const search = ref('')
const importing = ref(false)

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
  const ok = await confirmDialog('Procurar os emails de aviso "Sem acesso ao mail institucional" dos últimos 4 meses e criar um ticket para cada pedido que ainda não exista? Feche os que já tratou por email.', { ok: 'Importar' })
  if (!ok) return
  importing.value = true
  try {
    const r = await importPreviousAccessRequests(120)
    notifySuccess(r.added ? `${r.added} pedido${r.added === 1 ? '' : 's'} importado${r.added === 1 ? '' : 's'}.` : 'Não havia pedidos novos para importar.')
    await load()
  } catch (e) {
    notifyError(e, 'Não foi possível importar.')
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
</style>
