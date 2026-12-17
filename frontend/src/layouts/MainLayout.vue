<template>
  <div class="app-shell">
    <header class="mobile-topbar">
      <div class="mobile-brand">
        <img class="mobile-logo-img" src="/marca/eca-ajuda-icone.svg" alt="" />
        <div>
          <div class="mobile-title">Eça Ajuda</div>
          <div class="mobile-subtitle">{{ pageTitle }}</div>
        </div>
      </div>
      <button class="hd-icon-btn" type="button" @click="mobileMenuOpen = !mobileMenuOpen" title="Menu">
        <span class="material-icons">{{ mobileMenuOpen ? 'close' : 'menu' }}</span>
      </button>
    </header>

    <!-- Sidebar -->
    <aside class="hd-sidebar app-sidebar" :class="{ open: mobileMenuOpen }">
      <!-- Marca Eça Ajuda (da família Eça TIC, Apps, Joga e Aprende, Avalia) -->
      <router-link class="hd-sidebar-logo brand-eca" to="/dashboard" @click="mobileMenuOpen = false" :title="settings.org_name">
        <img class="brand-eca-nome" src="/marca/eca-ajuda-nome.svg" alt="Eça Ajuda" />
        <div class="hd-sidebar-logo-sub"><img :src="settings.logo_url || '/marca/agrupamento.svg'" alt="" class="brand-org-logo" />{{ settings.org_name }}<template v-if="roleLabel"> · {{ roleLabel }}</template></div>
      </router-link>

      <nav class="hd-nav">
        <div class="hd-nav-section">Principal</div>
        <router-link class="hd-nav-item" :class="{ active: $route.path === '/dashboard' }" to="/dashboard" @click="mobileMenuOpen = false">
          <span class="material-icons">home</span> Painel inicial
        </router-link>
        <router-link class="hd-nav-item" :class="{ active: $route.path.startsWith('/tickets') && !$route.path.startsWith('/admin') }" to="/tickets" @click="mobileMenuOpen = false">
          <span class="material-icons">inbox</span> Os meus tickets
          <span v-if="openCount" class="hd-nav-badge">{{ openCount }}</span>
        </router-link>
        <router-link class="hd-nav-item" :class="{ active: $route.path === '/tickets/new' }" to="/tickets/new" @click="mobileMenuOpen = false">
          <span class="material-icons" style="font-size:16px">add_circle</span> Novo ticket
        </router-link>
        <router-link v-if="settings.knowledge_enabled" class="hd-nav-item" :class="{ active: $route.path === '/knowledge' }" to="/knowledge" @click="mobileMenuOpen = false">
          <span class="material-icons" style="font-size:16px">menu_book</span> Base de conhecimento
        </router-link>
        <router-link class="hd-nav-item" :class="{ active: $route.path === '/version' }" to="/version" @click="mobileMenuOpen = false">
          <span class="material-icons" style="font-size:16px">new_releases</span> Versão / Atualizações
        </router-link>
        <a v-if="showSupportWidget && supportStatus?.enabled" class="hd-nav-item" href="#" @click.prevent="openSupportChat(); mobileMenuOpen = false">
          <span class="material-icons">support_agent</span> Apoio ao vivo
          <span class="support-pill" :class="{ on: supportStatus?.open_now }">{{ supportStatus?.open_now ? 'Online' : 'Fechado' }}</span>
        </a>
        <router-link v-if="auth.can('chat.team') || auth.can('chat.support')" class="hd-nav-item" :class="{ active: $route.path === '/chat' }" :to="auth.can('chat.team') ? '/chat' : '/chat?tab=apoio'" @click="mobileMenuOpen = false">
          <span class="material-icons">forum</span> Chat
          <span v-if="chatUnread" class="hd-nav-badge">{{ chatUnread }}</span>
          <span v-if="supportWaiting" class="hd-nav-badge warn" title="Pedidos de apoio ao vivo à espera">{{ supportWaiting }}</span>
        </router-link>
        <router-link class="hd-nav-item" :class="{ active: $route.path === '/about' }" to="/about" @click="mobileMenuOpen = false">
          <span class="material-icons" style="font-size:16px">info</span> Sobre
        </router-link>
        <router-link class="hd-nav-item" :class="{ active: $route.path === '/suggestions' }" to="/suggestions" @click="mobileMenuOpen = false">
          <span class="material-icons" style="font-size:16px">lightbulb</span> Sugestões
        </router-link>

        <template v-if="auth.hasAdminArea">
          <div class="hd-nav-section" style="margin-top:8px">Administração</div>
          <router-link v-if="auth.can('tickets.view_all') || auth.isStaff" class="hd-nav-item" :class="{ active: $route.path === '/admin/tickets' }" to="/admin/tickets" @click="mobileMenuOpen = false">
            <span class="material-icons">manage_search</span> Gestão de tickets
            <span v-if="adminOpenCount" class="hd-nav-badge">{{ adminOpenCount }}</span>
          </router-link>
          <router-link v-if="auth.can('tickets.view_all') || auth.isStaff" class="hd-nav-item" :class="{ active: $route.path === '/admin/quadro' }" to="/admin/quadro" @click="mobileMenuOpen = false">
            <span class="material-icons">view_kanban</span> Quadro
          </router-link>
          <router-link v-if="auth.can('mailbox.read')" class="hd-nav-item" :class="{ active: $route.path === '/admin/caixa-entrada' }" to="/admin/caixa-entrada" @click="mobileMenuOpen = false">
            <span class="material-icons">inbox</span> Caixa de entrada
          </router-link>
          <router-link v-if="auth.can('access_requests.manage')" class="hd-nav-item" :class="{ active: $route.path === '/admin/sem-acesso' }" to="/admin/sem-acesso" @click="mobileMenuOpen = false">
            <span class="material-icons">contact_mail</span> Pedidos sem acesso
            <span v-if="accessWaiting" class="hd-nav-badge warn" title="Pedidos ainda sem ninguém a tratar">{{ accessWaiting }}</span>
          </router-link>
          <router-link v-if="auth.isStaff" class="hd-nav-item" :class="{ active: $route.path === '/admin/manutencao' }" to="/admin/manutencao" @click="mobileMenuOpen = false">
            <span class="material-icons">event_repeat</span> Manutenção planeada
          </router-link>
          <router-link v-if="auth.isStaff || auth.can('users.manage')" class="hd-nav-item" :class="{ active: $route.path === '/admin/users' }" to="/admin/users" @click="mobileMenuOpen = false">
            <span class="material-icons">group</span> Utilizadores
          </router-link>
          <router-link v-if="auth.can('stats.view')" class="hd-nav-item" :class="{ active: $route.path === '/admin/stats' }" to="/admin/stats" @click="mobileMenuOpen = false">
            <span class="material-icons">bar_chart</span> Estatísticas
          </router-link>
          <template v-if="auth.can('settings.manage')">
            <router-link class="hd-nav-item" :class="{ active: $route.path === '/admin/suggestions' }" to="/admin/suggestions" @click="mobileMenuOpen = false">
              <span class="material-icons">lightbulb</span> Sugestões
            </router-link>
            <router-link class="hd-nav-item" :class="{ active: $route.path === '/admin/categories' }" to="/admin/categories" @click="mobileMenuOpen = false">
              <span class="material-icons">category</span> Categorias
            </router-link>
            <router-link class="hd-nav-item" :class="{ active: $route.path === '/admin/settings' }" to="/admin/settings" @click="mobileMenuOpen = false">
              <span class="material-icons">settings</span> Configurações
            </router-link>
            <router-link class="hd-nav-item" :class="{ active: $route.path === '/admin/backup' }" to="/admin/backup" @click="mobileMenuOpen = false">
              <span class="material-icons">database</span> Backup &amp; Restauro
            </router-link>
            <router-link class="hd-nav-item" :class="{ active: $route.path === '/admin/mail-log' }" to="/admin/mail-log" @click="mobileMenuOpen = false">
              <span class="material-icons">mail</span> Log de emails
            </router-link>
          </template>
        </template>
      </nav>

      <div class="hd-sidebar-user">
        <router-link class="hd-sidebar-user-link" to="/notificacoes" title="As minhas notificações" @click="mobileMenuOpen = false">
          <AvatarCircle :name="shortName(auth.user?.display_name) || '?'" size="32" />
          <div class="hd-sidebar-user-text">
            <div class="hd-sidebar-user-name"><PersonName :name="auth.user?.display_name" :user="auth.user" /></div>
            <div class="hd-sidebar-user-role">{{ roleLabel }}</div>
          </div>
        </router-link>
        <button type="button" class="hd-logout-btn" title="Terminar sessão" aria-label="Terminar sessão" @click="askLogout">
          <span class="material-icons">logout</span>
        </button>
      </div>
      <router-link class="app-version-link" to="/version" @click="mobileMenuOpen = false">
        {{ versionLabelText }}
      </router-link>
    </aside>

    <!-- Main -->
    <div class="app-main">
      <!-- Header -->
      <header class="hd-header">
        <!-- Mobile: hamburger + brand (replaces hidden fixed topbar) -->
        <button class="hd-icon-btn mobile-nav-btn" type="button" @click="mobileMenuOpen = !mobileMenuOpen" title="Menu">
          <span class="material-icons">{{ mobileMenuOpen ? 'close' : 'menu' }}</span>
        </button>
        <div class="mobile-header-brand" @click="mobileMenuOpen = false">
          <img class="mobile-header-logo" src="/marca/eca-ajuda-icone.svg" alt="Eça Ajuda" />
          <span class="mobile-header-name">{{ pageTitle }}</span>
        </div>
        <div class="hd-header-title">{{ pageTitle }}</div>
        <div class="hd-search">
          <span class="material-icons" style="font-size:16px">search</span>
          <input placeholder="Pesquisar tickets (n.º, assunto, pessoa, escola…)" v-model="search" @keydown.enter="doSearch" />
        </div>
        <div class="hd-header-actions">
          <button
            v-if="auth.canPreviewAsUser"
            class="preview-switch"
            :class="{ on: auth.inPreview }"
            type="button"
            :title="auth.inPreview ? 'Voltar à sua vista normal' : 'Ver a aplicação como um docente a vê'"
            @click="togglePreview"
          >
            <span class="material-icons">{{ auth.inPreview ? 'visibility' : 'visibility_off' }}</span>
            <span class="preview-switch-label">Ver como docente</span>
            <span class="hd-toggle-track" :class="{ on: auth.inPreview }"><span class="hd-toggle-thumb"></span></span>
          </button>
          <button class="hd-icon-btn" @click="auth.toggleDark()" :title="auth.isDark ? 'Modo claro' : 'Modo escuro'">
            <span class="material-icons">{{ auth.isDark ? 'light_mode' : 'dark_mode' }}</span>
          </button>
          <div class="notif-wrap" @click.stop>
            <button class="hd-icon-btn" @click="showNotifications = !showNotifications" title="Notificações" type="button">
              <span class="material-icons">notifications</span>
              <span v-if="notificationCount" class="hd-notif-dot"></span>
            </button>
            <div v-if="showNotifications" class="notif-panel">
              <div class="notif-title">Notificações</div>
              <router-link class="notif-item" to="/tickets" @click="showNotifications = false">
                <span class="material-icons">inbox</span>
                <div>
                  <strong>{{ openCount }}</strong> ticket{{ openCount !== 1 ? 's' : '' }} aberto{{ openCount !== 1 ? 's' : '' }} nos meus pedidos
                </div>
              </router-link>
              <router-link v-if="auth.can('tickets.view_all') || auth.isStaff" class="notif-item" to="/admin/tickets" @click="showNotifications = false">
                <span class="material-icons">manage_search</span>
                <div>
                  <strong>{{ adminOpenCount }}</strong> ticket{{ adminOpenCount !== 1 ? 's' : '' }} aberto{{ adminOpenCount !== 1 ? 's' : '' }} na gestão
                </div>
              </router-link>
              <div v-if="!notificationCount" class="notif-empty">Sem notificações novas.</div>
              <router-link class="notif-item notif-settings-link" to="/notificacoes" @click="showNotifications = false">
                <span class="material-icons" style="font-size:16px">tune</span> O que recebo por email e notificação
              </router-link>
              <div class="notif-push">
                <template v-if="push.needsHttps">
                  <span class="notif-push-label notif-push-blocked">
                    <span class="material-icons" style="font-size:15px">lock_open</span>
                    <span>Push não funciona em <strong>HTTP</strong>.<br>
                    O site tem de ser acedido por <strong>HTTPS</strong> para ativar notificações.</span>
                  </span>
                </template>
                <template v-else-if="push.needsInstall">
                  <span class="notif-push-label notif-push-ios">
                    <span class="material-icons" style="font-size:16px">ios_share</span>
                    <span>No iPhone/iPad, as notificações push só funcionam na app instalada.<br>
                    Toque em <strong>Partilhar</strong> <span class="material-icons" style="font-size:13px;vertical-align:middle">ios_share</span> → <strong>"Adicionar ao ecrã de início"</strong> e abra a partir daí.</span>
                  </span>
                </template>
                <template v-else-if="!push.isSupported">
                  <span class="notif-push-label">Notificações push não suportadas neste browser.</span>
                </template>
                <template v-else-if="push.permission === 'denied'">
                  <span class="notif-push-label notif-push-blocked">
                    <span class="material-icons" style="font-size:14px">notifications_off</span>
                    Notificações bloqueadas — ative nas definições do browser.
                  </span>
                </template>
                <template v-else-if="push.isSubscribed">
                  <div style="display:flex;flex-direction:column;gap:6px;width:100%">
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
                      <span class="notif-push-label">
                        <span class="material-icons" style="font-size:14px;color:var(--c-primary)">notifications_active</span>
                        Alertas ativos neste dispositivo
                      </span>
                      <button class="notif-push-btn" :disabled="push.loading" @click.stop="push.unsubscribe()">
                        {{ push.loading ? '...' : 'Desativar' }}
                      </button>
                    </div>
                    <span v-if="push.error" style="font-size:11px;color:#EF4444;line-height:1.4">{{ push.error }}</span>
                  </div>
                </template>
                <template v-else>
                  <div style="display:flex;flex-direction:column;gap:6px;width:100%">
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
                      <span class="notif-push-label">Receber alertas neste dispositivo</span>
                      <button class="notif-push-btn notif-push-btn-primary" :disabled="push.loading" @click.stop="push.requestAndSubscribe()">
                        <span class="material-icons" style="font-size:14px">add_alert</span>
                        {{ push.loading ? '...' : 'Ativar' }}
                      </button>
                    </div>
                    <span v-if="push.error" style="font-size:11px;color:#EF4444;line-height:1.4">{{ push.error }}</span>
                  </div>
                </template>

                <!-- Reset button — always visible when push is supported -->
                <div v-if="push.isSupported && !push.needsInstall && !push.needsHttps" style="margin-top:8px;padding-top:8px;border-top:1px solid var(--c-border)">
                  <button class="notif-push-btn" style="font-size:11px;width:100%;justify-content:center" :disabled="push.loading" @click.stop="push.hardReset()">
                    <span class="material-icons" style="font-size:13px">restart_alt</span>
                    {{ push.loading ? 'A reiniciar...' : 'Reiniciar subscrição' }}
                  </button>
                </div>
              </div>
            </div>
          </div>
          <div class="me-wrap" @click.stop>
            <button type="button" class="me-btn" title="O meu perfil" aria-label="O meu perfil" :aria-expanded="showMe" @click="showMe = !showMe; showNotifications = false">
              <AvatarCircle :name="shortName(auth.user?.display_name) || '?'" size="36" />
            </button>
            <div v-if="showMe" class="me-panel">
              <div class="me-head">
                <AvatarCircle :name="shortName(auth.user?.display_name) || '?'" size="44" />
                <div class="me-id">
                  <div class="me-name" :title="auth.user?.display_name">{{ shortName(auth.user?.display_name) }}</div>
                  <div class="me-mail">{{ auth.user?.email }}</div>
                  <div class="me-role">{{ roleLabel }}</div>
                </div>
              </div>
              <router-link class="me-item" to="/perfil" @click="showMe = false"><span class="material-icons">badge</span> O meu perfil e o meu nome</router-link>
              <router-link class="me-item" to="/notificacoes" @click="showMe = false"><span class="material-icons">tune</span> As minhas notificações</router-link>
              <button type="button" class="me-item" @click="auth.toggleDark()"><span class="material-icons">{{ auth.isDark ? 'light_mode' : 'dark_mode' }}</span> {{ auth.isDark ? 'Modo claro' : 'Modo escuro' }}</button>
              <button type="button" class="me-item danger" @click="showMe = false; askLogout()"><span class="material-icons">logout</span> Terminar sessão</button>
            </div>
          </div>
        </div>
      </header>

      <div v-if="auth.inPreview" class="demo-banner preview-banner">
        <span class="material-icons" style="font-size:16px;flex-shrink:0">visibility</span>
        <span>
          Está a <strong>ver a aplicação como um docente</strong>: menus, páginas e tickets aparecem como para quem não tem permissões especiais.
          As ações continuam a ser feitas com a sua conta.
        </span>
        <button type="button" class="demo-banner-btn" @click="togglePreview">Voltar à minha vista</button>
      </div>

      <div v-if="auth.isDemo" class="demo-banner">
        <span class="material-icons" style="font-size:16px;flex-shrink:0">visibility</span>
        <span>
          Está em <strong>modo de demonstração</strong>. Para utilizar o sistema,
          entre com a sua <strong>conta da escola</strong> (as mesmas credenciais do correio institucional).
        </span>
        <button type="button" class="demo-banner-btn" @click="auth.logout()">Sair do modo demo</button>
      </div>

      <!-- Page content -->
      <main class="app-content">
        <router-view v-slot="{ Component, route: current }">
          <component :is="Component" :key="current.meta.remount ? current.path : undefined" />
        </router-view>
        <footer v-if="!fullHeightPage" class="app-credit">{{ APP_CREDIT }}</footer>
        <SupportWidget v-if="showSupportWidget" />
        <NewsPopup v-if="showNews" :title="settings.news_title || 'Novidades'" :items="settings.news_items || []" @close="closeNews" />
        <div style="height:env(safe-area-inset-bottom,0px)"></div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { getAccessSummary } from '../api/accessRequests'
import { ref, reactive, computed, onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { getTickets } from '../api/tickets'
import { getPublicSettings } from '../api/settings'
import { applyFavicon } from '../utils/branding'
import { APP_CREDIT, versionLabel } from '../utils/version'
import AvatarCircle from '../components/AvatarCircle.vue'
import { usePushNotifications } from '../composables/usePushNotifications'
import SupportWidget from '../components/SupportWidget.vue'
import PersonName from '../components/PersonName.vue'
import { shortName } from '../utils/names'
import { confirmDialog } from '../utils/feedback'
import { applyDarkStyle } from '../utils/darkStyle'
import NewsPopup from '../components/NewsPopup.vue'
import { api } from '../boot/axios'
import { onRealtime, startRealtime } from '../services/realtime'
import { getChatUnread, getSupportQueue } from '../api/chat'
import { loadSupportStatus, openSupportChat, supportStatus } from '../utils/supportChat'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
// reactive(): the template reads push.loading / push.permission as values (they are refs inside a plain object)
const push = reactive(usePushNotifications())
const search = ref('')
const openCount = ref(0)
const adminOpenCount = ref(0)
// "Não tenho acesso ao mail institucional" requests waiting for an answer
const accessWaiting = ref(0)
const showNotifications = ref(false)
const mobileMenuOpen = ref(false)
const settings = ref<{ org_name: string; logo_url: string; favicon_url: string; knowledge_enabled: boolean; dark_style?: string
  news_enabled?: boolean; news_id?: number; news_audience?: string; news_title?: string; news_items?: { icon: string; title: string; text: string }[] }>({ org_name: 'Agrupamento de Escolas Eça de Queirós', logo_url: '', favicon_url: '', knowledge_enabled: true })
const versionLabelText = versionLabel()
// Pages that fill the screen (chat, board, mailbox) have no room for the credit line at the end
const fullHeightPage = computed(() => ['/chat', '/admin/quadro', '/admin/caixa-entrada'].includes(route.path))
const chatUnread = ref(0)
const supportWaiting = ref(0)
// Docentes and other staff get the live-support bubble; those who answer it use the Chat page instead
const showSupportWidget = computed(() => (settings.value as any).support_chat_enabled === true && !auth.can('chat.support') && !auth.isDemo)

const roleLabel = computed(() => {
  const map: Record<string, string> = {
    teacher: 'Docente',
    non_teaching: 'Não docente',
    secretary: 'Secretaria',
    technician: 'Técnico',
    admin: 'Administrador',
  }
  if (auth.inPreview) return 'Docente (pré-visualização)'
  return auth.user?.role_label || map[auth.user?.role ?? ''] || ''
})

const notificationCount = computed(() => openCount.value + (auth.isStaff || auth.can('tickets.view_all') ? adminOpenCount.value : 0))

const titleMap: Record<string, string> = {
  '/dashboard': 'Painel inicial',
  '/tickets': 'Os meus tickets',
  '/tickets/new': 'Novo pedido',
  '/knowledge': 'Base de conhecimento',
  '/notificacoes': 'As minhas notificações',
  '/perfil': 'O meu perfil',
  '/version': 'Versão / Atualizações',
  '/about': 'Sobre',
  '/suggestions': 'Sugestões',
  '/admin/tickets': 'Gestão de tickets',
  '/admin/quadro': 'Quadro de tickets',
  '/admin/caixa-entrada': 'Caixa de entrada do helpdesk',
  '/admin/sem-acesso': 'Pedidos sem acesso (mail institucional e Inovar)',
  '/admin/manutencao': 'Manutenção planeada',
  '/admin/users': 'Utilizadores e permissões',
  '/admin/stats': 'Estatísticas',
  '/admin/suggestions': 'Sugestões recebidas',
  '/admin/categories': 'Categorias',
  '/admin/settings': 'Configurações',
  '/admin/backup': 'Backup & Restauro',
  '/chat': 'Chat',
}

const pageTitle = computed(() => {
  const p = route.path
  if (p.match(/^\/tickets\/\d+$/)) return 'Tickets'
  return titleMap[p] ?? 'Helpdesk'
})

function doSearch() {
  const q = search.value.trim()
  if (!q) return
  // The list has its own search box, filled in with this text
  router.push({ path: '/tickets', query: { q } })
  search.value = ''
}

function togglePreview() {
  auth.setPreviewAsUser(!auth.inPreview)
  router.push('/dashboard')
  refreshCounts()
  refreshChatBadges()
}

function closeNotifications() {
  showNotifications.value = false
  showMe.value = false
}
const showMe = ref(false)

async function refreshCounts() {
  try {
    const d = await getTickets({ page: 1, size: 1, status: 'open' })
    openCount.value = d.total
    if (auth.isStaff || auth.can('tickets.view_all')) {
      const d2 = await getTickets({ page: 1, size: 1, admin: true, status: 'open' })
      adminOpenCount.value = d2.total
    }
    if (auth.can('access_requests.manage')) accessWaiting.value = (await getAccessSummary()).waiting
  } catch { /* ignore */ }
}

async function refreshChatBadges() {
  try {
    if (auth.can('chat.team')) chatUnread.value = route.path === '/chat' ? 0 : await getChatUnread()
    if (auth.can('chat.support')) supportWaiting.value = (await getSupportQueue()).filter((c) => c.support_status === 'waiting').length
  } catch { /* ignore */ }
}

// Many events can arrive together: refresh at most once per second
function debounced(fn: () => void, ms = 1000) {
  let t: ReturnType<typeof setTimeout> | null = null
  return () => { if (t) clearTimeout(t); t = setTimeout(fn, ms) }
}
const refreshCountsSoon = debounced(refreshCounts)

// "Novidades": shown once per edition to each person (not in "Ver como docente")
const newsClosed = ref(false)
const showNews = computed(() => {
  const s = settings.value
  const u = auth.user
  if (newsClosed.value || !s.news_enabled || !s.news_items?.length || !u || auth.inPreview || auth.isDemo) return false
  if (s.news_audience === 'users' && auth.isStaff) return false
  return (u.news_seen ?? 0) < (s.news_id ?? 1)
})
function closeNews() {
  newsClosed.value = true
  const id = settings.value.news_id ?? 1
  if (auth.user) auth.user.news_seen = id
  api.put('/api/v1/users/me/news-seen', { news_id: id }).catch(() => {})
}

async function askLogout() {
  if (await confirmDialog('Terminar a sessão neste dispositivo?', { ok: 'Terminar sessão' })) auth.logout()
}
const refreshChatSoon = debounced(refreshChatBadges, 600)
const realtimeOffs: Array<() => void> = []
let supportTimer: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  document.addEventListener('click', closeNotifications)
  if (auth.token) startRealtime(auth.token)
  realtimeOffs.push(
    onRealtime('ticket.changed', refreshCountsSoon),
    onRealtime('tickets.changed', refreshCountsSoon),
    onRealtime('chat.message', refreshChatSoon),
    onRealtime('chat.read', refreshChatSoon),
    onRealtime('chat.conversation', refreshChatSoon),
    onRealtime('support.queue', refreshChatSoon),
    // Reconnected after a break (e.g. the server was updated): counters may be out of date
    onRealtime('realtime.connected', (e) => { if (e.resumed) { refreshCountsSoon(); refreshChatSoon() } }),
  )
  try {
    settings.value = await getPublicSettings()
    applyDarkStyle(settings.value.dark_style)
    // The favicon is the Eça Ajuda mark (index.html); a favicon set in Definições still takes precedence
    if (settings.value.favicon_url && settings.value.favicon_url !== settings.value.logo_url) applyFavicon(settings.value.favicon_url)
  } catch { /* ignore */ }
  refreshCounts()
  refreshChatBadges()
  loadSupportStatus()
  supportTimer = setInterval(() => loadSupportStatus(true), 5 * 60000)
})

watch(() => route.path, (p) => { if (p === '/chat') chatUnread.value = 0; else refreshChatSoon() })

onBeforeUnmount(() => {
  document.removeEventListener('click', closeNotifications)
  realtimeOffs.forEach((off) => off())
  if (supportTimer) clearInterval(supportTimer)
})
</script>

<style scoped>
.preview-switch { display: inline-flex; align-items: center; gap: 8px; height: 36px; padding: 0 10px 0 10px; border: 1px solid var(--c-border); border-radius: 10px; background: var(--c-surface); color: var(--c-muted); font-size: 12.5px; font-weight: 700; cursor: pointer; }
.preview-switch .material-icons { font-size: 17px; }
.preview-switch .hd-toggle-track { position: relative; display: inline-block; width: 34px; height: 18px; border-radius: 9px; }
.preview-switch .hd-toggle-thumb { top: 2px; left: 2px; width: 14px; height: 14px; }
.preview-switch .hd-toggle-track.on .hd-toggle-thumb { transform: translateX(16px); }
.preview-switch.on { border-color: #F59E0B; color: #B45309; background: rgba(245, 158, 11, .1); }
.dark .preview-switch.on { color: #FCD34D; }
.preview-banner { background: #FFF7ED; border-color: #FDBA74; color: #9A3412; }
.dark .preview-banner { background: #431407; border-color: #7C2D12; color: #FED7AA; }
@media (max-width: 900px) { .preview-switch-label { display: none; } }
.support-pill { margin-left: auto; font-size: 10px; font-weight: 800; padding: 1px 7px; border-radius: 999px; background: var(--c-bg); color: var(--c-muted); border: 1px solid var(--c-border); }
.support-pill.on { background: rgba(34, 197, 94, .14); color: #15803D; border-color: rgba(34, 197, 94, .35); }
.dark .support-pill.on { color: #4ADE80; }
.demo-banner {
  align-items: center;
  background: #FEF3C7;
  border-bottom: 1px solid #FCD34D;
  color: #92400E;
  display: flex;
  font-size: 13px;
  gap: 10px;
  line-height: 1.4;
  padding: 10px 20px;
}

.dark .demo-banner {
  background: #451A03;
  border-color: #78350F;
  color: #FDE68A;
}

.demo-banner-btn {
  background: transparent;
  border: 1px solid currentColor;
  border-radius: 6px;
  color: inherit;
  cursor: pointer;
  flex-shrink: 0;
  font: 600 12px var(--font-sans);
  margin-left: auto;
  padding: 4px 12px;
  white-space: nowrap;
}

.demo-banner-btn:hover {
  opacity: .75;
}

.app-shell {
  display: flex;
  height: 100vh;
  min-height: 100vh;
  overflow: hidden;
  background: var(--c-bg);
}
.app-sidebar {
  position: fixed;
  top: 0;
  left: 0;
  height: 100vh;
  z-index: 20;
}
.app-main {
  margin-left: 260px;
  flex: 1;
  display: flex;
  flex-direction: column;
  height: 100vh;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}
.app-credit {
  text-align: center;
  font-size: 11.5px;
  color: var(--c-muted);
  padding: 18px 16px 22px;
  line-height: 1.5;
}
.app-content {
  flex: 1 1 auto;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior-y: contain;
  -webkit-overflow-scrolling: touch;
}

.app-version-link {
  border-top: 1px solid var(--c-border);
  color: var(--c-muted);
  display: block;
  font-size: 11px;
  font-weight: 700;
  padding: 9px 14px;
  text-align: center;
  text-decoration: none;
}

.app-version-link:hover {
  color: var(--c-primary);
}
.mobile-topbar {
  display: none;
}
.mobile-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.mobile-logo-img, .mobile-logo-dot {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  flex: 0 0 auto;
}
.mobile-logo-img {
  object-fit: contain;
  border-radius: 0;
}
.brand-eca { text-decoration: none; flex-direction: column; align-items: flex-start; gap: 8px; padding: 16px 18px 14px; }
.brand-eca-nome { height: 58px; width: auto; display: block; }
.brand-eca .hd-sidebar-logo-sub { line-height: 1.35; text-decoration: none; }
.brand-org-logo { display: block; height: 20px; width: auto; margin-bottom: 5px; }
.dark .brand-org-logo { background: #fff; border-radius: 6px; padding: 2px 5px; }
.brand-eca:hover .brand-eca-nome { transform: rotate(-2deg); }
.brand-eca-nome { transition: transform .2s ease; }
.mobile-logo-dot {
  background: var(--c-primary);
}
.mobile-title {
  font-weight: 700;
  font-size: 13px;
  line-height: 1.2;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: calc(100vw - 112px);
}

.mobile-subtitle {
  color: var(--c-muted);
  font-size: 12px;
}
.notif-wrap {
  position: relative;
}
.notif-panel {
  position: absolute;
  top: 44px;
  right: 0;
  width: min(340px, calc(100vw - 24px));
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-surface);
  box-shadow: 0 18px 40px rgba(15, 23, 42, 0.16);
  z-index: 50;
  overflow: hidden;
}
.notif-title {
  padding: 14px 16px;
  font-weight: 700;
  border-bottom: 1px solid var(--c-border);
}
.notif-item {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 10px;
  padding: 13px 16px;
  color: var(--c-text);
  text-decoration: none;
  border-bottom: 1px solid var(--c-border);
  font-size: 13px;
}
.notif-item:hover {
  background: var(--c-bg);
}
.notif-item .material-icons {
  color: var(--c-primary);
  font-size: 18px;
}
.notif-empty {
  padding: 18px 16px;
  color: var(--c-muted);
  font-size: 13px;
}

.notif-push {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 16px;
  border-top: 1px solid var(--c-border);
  font-size: 12px;
}
.notif-push-label {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 4px;
  color: var(--c-muted);
  line-height: 1.3;
}
.notif-push-blocked {
  color: #ef4444;
}
.notif-push-ios {
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--c-muted);
}
.notif-push-btn {
  flex-shrink: 0;
  border: 1px solid var(--c-border);
  background: transparent;
  color: var(--c-muted);
  border-radius: 5px;
  padding: 4px 10px;
  font-size: 12px;
  cursor: pointer;
}
.notif-push-btn:hover:not(:disabled) {
  background: var(--c-bg);
}
.notif-push-btn:disabled {
  opacity: .5;
  cursor: default;
}
.notif-push-btn-primary {
  background: var(--c-primary);
  border-color: var(--c-primary);
  color: #fff;
  display: flex;
  align-items: center;
  gap: 4px;
}
.notif-push-btn-primary:hover:not(:disabled) {
  background: var(--c-primary-dark, #1251a0);
}

/* Mobile nav button — only visible on mobile */
.mobile-nav-btn { display: none; }
.mobile-header-brand { display: none; }
.mobile-header-logo { width: 28px; height: 28px; border-radius: 6px; object-fit: contain; flex-shrink: 0; }
.mobile-header-dot { width: 28px; height: 28px; border-radius: 6px; background: var(--c-primary); flex-shrink: 0; }
.mobile-header-name { font-weight: 700; font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

@media (max-width: 820px) {
  .app-shell {
    display: block;
    height: 100vh;
    height: 100dvh;
    min-height: 100vh;
    min-height: 100dvh;
    overflow: hidden;
    padding-top: 0;  /* hd-header is now sticky at top:0, no fixed topbar */
  }
  /* Hide the old fixed topbar — it was covered by the browser chrome */
  .mobile-topbar { display: none !important; }

  /* Show hamburger + brand inside hd-header */
  .mobile-nav-btn {
    display: flex;
    flex-shrink: 0;
  }
  .mobile-header-brand {
    display: flex;
    align-items: center;
    gap: 8px;
    flex: 1;
    min-width: 0;
    cursor: pointer;
  }

  /* Sidebar: drop down from below the sticky hd-header (~56px) */
  .app-sidebar {
    position: fixed;
    top: 56px;
    left: 0;
    right: 0;
    height: auto;
    width: 100%;
    transform: translateY(-130%);
    opacity: 0;
    pointer-events: none;
    transition: transform .2s ease, opacity .2s ease;
    box-shadow: 0 18px 40px rgba(15, 23, 42, .18);
    z-index: 70;
  }
  .app-sidebar.open {
    transform: translateY(0);
    opacity: 1;
    pointer-events: auto;
  }
  .app-main {
    margin-left: 0;
    height: 100vh;
    height: 100dvh;
    min-height: 0;
    overflow: hidden;
  }
  :deep(.hd-sidebar) {
    width: 100%;
    min-height: auto;
    border-right: 0;
    border-bottom: 1px solid var(--c-border);
  }
  :deep(.hd-sidebar-logo) {
    display: none;
  }
  :deep(.hd-nav) {
    display: grid;
    grid-template-columns: 1fr;
    gap: 8px;
    padding: 12px;
    max-height: calc(100vh - 56px - 56px);
    overflow-y: auto;
  }
  :deep(.hd-nav-section) {
    display: block;
    grid-column: 1 / -1;
    padding: 10px 4px 2px;
  }
  :deep(.hd-nav-item) {
    min-height: 48px;
    padding: 10px 12px;
    white-space: normal;
    border: 1px solid var(--c-border);
    background: var(--c-surface);
  }
  :deep(.hd-sidebar-user) {
    display: flex;
    padding: 12px 14px;
  }
  :deep(.hd-header) {
    position: sticky;
    top: 0;
    z-index: 80;
    gap: 8px;
    padding: max(env(safe-area-inset-top, 0px), 10px) 12px 10px;
    height: auto;
    flex-wrap: nowrap;
  }
  :deep(.hd-header-title) {
    display: none;
  }
  :deep(.hd-search) {
    display: none;
  }
  :deep(.hd-header-actions) {
    gap: 6px;
    flex-shrink: 0;
    margin-left: auto;
  }
  :deep(.hd-header-actions > .hd-avatar) {
    display: none;
  }
}
</style>
