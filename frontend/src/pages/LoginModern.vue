<template>
  <div class="lg-wrap hd-login-wrap">
    <div class="lg-bg-blob lg-bg-blob-1"></div>
    <div class="lg-bg-blob lg-bg-blob-2"></div>

    <!-- Left: form -->
    <main class="lg-left">
      <div class="lg-brand">
        <img src="/marca/eca-ajuda-nome.svg" alt="Eça Ajuda" class="lg-marca" />
        <div>
          <div class="lg-org"><img :src="settings.logo_url || '/marca/agrupamento.svg'" alt="" class="lg-org-logo" />{{ settings.org_name }}</div>
          <div class="lg-org-sub">Centro de apoio digital</div>
        </div>
      </div>

      <div class="lg-form">
        <div class="lg-badge"><span class="material-icons">waving_hand</span> Bem-vindo</div>
        <h1 class="lg-title">Eça <span class="lg-title-accent">Ajuda</span></h1>
        <p class="lg-lema">O centro de apoio digital do agrupamento: computadores, projetores, rede, contas e plataformas.</p>
        <p class="lg-sub">Entre com a sua conta institucional para abrir e acompanhar pedidos de apoio.</p>

        <div class="lg-info">
          <span class="material-icons">info</span>
          <div>
            <strong>Instruções de acesso</strong>
            Use as mesmas credenciais do mail institucional.
          </div>
        </div>

        <div v-if="error" class="lg-error">{{ error }}</div>

        <button class="lg-btn-main" :disabled="loading" @click="onMicrosoftLogin">
          <span class="lg-ms-logo" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
          Entrar com email ou conta da escola
        </button>
        <p class="lg-hint">Autenticação segura via Microsoft Entra ID</p>

        <button v-if="!showLocalLogin" class="lg-link" type="button" @click="showLocalLogin = true">
          Entrar com conta local
        </button>
        <template v-if="showLocalLogin">
          <div class="lg-divider"><span>conta local</span></div>
          <div class="lg-fields">
            <input class="hd-input" v-model="username" autocomplete="username" placeholder="Email ou utilizador" @keyup.enter="onAdLogin" />
            <input class="hd-input" v-model="password" type="password" autocomplete="current-password" placeholder="Palavra-passe" @keyup.enter="onAdLogin" />
          </div>
          <button class="lg-btn-local" :disabled="loading || !username || !password" @click="onAdLogin">
            <span class="material-icons">shield</span>
            {{ loading ? 'A autenticar...' : 'Entrar com conta local' }}
          </button>
          <p class="lg-hint">Autenticação com conta criada pelo administrador</p>
        </template>

        <button class="lg-btn-help" type="button" @click="openContactForm">
          <span class="material-icons">help_outline</span>
          Não consigo entrar (mail institucional ou Inovar)
        </button>

        <DemoLoginPicker v-if="demoProfiles.length" :profiles="demoProfiles" />

        <div class="lg-theme">
          <span class="material-icons">dark_mode</span>
          <span class="lg-theme-label">Modo escuro</span>
          <div class="lg-theme-toggle" role="group" aria-label="Escolher modo escuro no login">
            <button type="button" :class="{ selected: !loginDark }" @click="setLoginDark(false)">Não</button>
            <button type="button" :class="{ selected: loginDark }" @click="setLoginDark(true)">Sim</button>
          </div>
        </div>
      </div>

      <p class="lg-footer">{{ versionLabelText }} · © 2026 Agrupamento de Escolas Eça de Queirós<br>{{ APP_CREDIT }}</p>
    </main>

    <!-- Right: showcase -->
    <aside class="lg-right">
      <div class="lg-right-blob lg-right-blob-1"></div>
      <div class="lg-right-blob lg-right-blob-2"></div>

      <div class="lg-right-inner">
        <div class="lg-right-org">Agrupamento de Escolas<br>Eça de Queirós</div>
        <a href="https://www.queiroz.pt" target="_blank" rel="noopener" class="lg-right-site">
          www.queiroz.pt <span class="material-icons">open_in_new</span>
        </a>

        <h2 class="lg-quote">“Um sistema simples para que o tempo dos docentes seja gasto com os alunos — não com pedidos perdidos.”</h2>
        <p class="lg-quote-author">— Direção Pedagógica</p>

        <div class="lg-mock" aria-hidden="true">
          <div class="lg-mock-row">
            <span class="lg-mock-dot" style="background:#10B981"></span>
            <div class="lg-mock-text">
              <strong>Projetor da sala 14</strong>
              <small>T-112 · há 10 min</small>
            </div>
            <span class="lg-mock-pill">Resolvido</span>
          </div>
        </div>

        <ul class="lg-features">
          <li v-for="f in features" :key="f.title">
            <div class="lg-feat-icon" :style="{ background: f.color }"><span class="material-icons">{{ f.icon }}</span></div>
            <div>
              <div class="lg-feat-title">{{ f.title }}</div>
              <div class="lg-feat-sub">{{ f.sub }}</div>
            </div>
          </li>
        </ul>
      </div>
    </aside>

    <!-- Login notice modal -->
    <div v-if="showNotice" class="modal-backdrop" @click.self="showNotice = false">
      <div class="modal-card hd-card">
        <div class="modal-head">
          <div style="font-weight:700;font-size:16px;display:flex;align-items:center;gap:8px">
            <span class="material-icons" style="font-size:20px;color:var(--c-primary)">info</span>
            Aviso
          </div>
          <button class="hd-icon-btn" @click="showNotice = false" title="Fechar">
            <span class="material-icons">close</span>
          </button>
        </div>
        <p style="font-size:13.5px;line-height:1.6;color:var(--c-text);white-space:pre-line">{{ loginNoticeText }}</p>
        <div class="modal-actions">
          <button class="hd-btn hd-btn-primary" @click="showNotice = false">Entendi</button>
        </div>
      </div>
    </div>

    <!-- No institutional access contact form modal -->
    <div v-if="showContactForm" class="modal-backdrop" @click.self="closeContactForm">
      <div class="modal-card hd-card">
        <div class="modal-head">
          <div style="font-weight:700;font-size:16px;display:flex;align-items:center;gap:8px">
            <span class="material-icons" style="font-size:20px;color:var(--c-primary)">mail</span>
            Não consigo entrar (mail institucional ou Inovar)
          </div>
          <button class="hd-icon-btn" @click="closeContactForm" title="Fechar">
            <span class="material-icons">close</span>
          </button>
        </div>

        <NoAccessContactForm @close="closeContactForm" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import NoAccessContactForm from '../components/NoAccessContactForm.vue'
import { errorMessage } from '../utils/feedback'
import { erroDaEntrada } from '../utils/loginErro'
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '../stores/auth'
import { getPublicSettings } from '../api/settings'
import DemoLoginPicker from '../components/DemoLoginPicker.vue'
import { applyFavicon } from '../utils/branding'
import { APP_CREDIT, versionLabel } from '../utils/version'

const auth = useAuthStore()
const loading = ref(false)
const error = ref('')
const username = ref('')
const password = ref('')
const showLocalLogin = ref(false)
const loginDark = ref(false)
const settings = ref({ org_name: 'Agrupamento de Escolas Eça de Queirós', logo_url: '', favicon_url: '' })
const versionLabelText = versionLabel()
const showNotice = ref(false)
const loginNoticeText = ref('')
const demoProfiles = ref<string[]>([])

const showContactForm = ref(false)

const features = [
  { title: 'Aberto → Atribuído → Em Curso → Resolvido', sub: 'Estados claros e auditáveis', color: '#10B981', icon: 'task_alt' },
  { title: 'Integração com Microsoft Entra ID', sub: 'Login institucional com a conta Microsoft', color: '#3B82F6', icon: 'shield' },
  { title: 'Notificações e tempos de resposta configuráveis', sub: 'Cada categoria com o seu prazo', color: '#F59E0B', icon: 'notifications_active' },
]

onMounted(async () => {
  error.value = erroDaEntrada()
  setLoginDark(false)
  try {
    const s = await getPublicSettings()
    settings.value = s
    if (s.favicon_url && s.favicon_url !== s.logo_url) applyFavicon(s.favicon_url)
    demoProfiles.value = s.demo_mode_enabled ? (s.demo_profiles || []) : []
    if (s.login_notice_enabled && s.login_notice_text) {
      loginNoticeText.value = s.login_notice_text
      showNotice.value = true
    }
  }
  catch { /* ignore */ }
})

function setLoginDark(enabled: boolean) {
  loginDark.value = enabled
  localStorage.setItem('dark', enabled ? '1' : '0')
  document.documentElement.classList.toggle('dark', enabled)
}

function onMicrosoftLogin() {
  error.value = ''
  auth.loginAzure()
}

async function onAdLogin() {
  loading.value = true
  error.value = ''
  try {
    await auth.loginLdap(username.value.trim(), password.value)
  } catch (e: any) {
    error.value = e?.code === 'ECONNABORTED'
      ? 'Tempo de autenticação esgotado. Tente novamente.'
      : errorMessage(e, 'Erro de autenticação')
  } finally {
    loading.value = false
  }
}

function openContactForm() {
  showContactForm.value = true
}

function closeContactForm() {
  showContactForm.value = false
}

</script>

<style scoped>
/* ── Page ── */
.lg-wrap {
  position: relative;
  overflow: hidden;
  display: flex;
  min-height: 100vh;
  background: linear-gradient(160deg, #FFFAF3 0%, #FFF4E6 55%, #FFF8EC 100%);
}
.dark .lg-wrap { background: linear-gradient(160deg, #0F1117 0%, #0F172A 60%, #0D1A1C 100%); }

.lg-bg-blob { position: absolute; border-radius: 50%; filter: blur(60px); pointer-events: none; opacity: .55; }
.lg-bg-blob-1 { width: 380px; height: 380px; left: -120px; top: -120px; background: #FFD7A8; }
.lg-bg-blob-2 { width: 320px; height: 320px; left: 25%; bottom: -160px; background: #FFE9A3; }
.dark .lg-bg-blob { opacity: .18; }

/* ── Left (form) ── */
.lg-left {
  position: relative;
  z-index: 1;
  width: 46%;
  min-width: 420px;
  display: flex;
  flex-direction: column;
  padding: 28px 56px;
}

.lg-brand { display: flex; align-items: center; gap: 12px; }
.lg-logo { width: 56px; height: 46px; object-fit: contain; border-radius: 10px; }
.lg-marca { height: 64px; width: auto; display: block; flex-shrink: 0; }
.lg-lema { color: var(--c-text); font-size: 15px; font-weight: 600; line-height: 1.45; margin: 0 0 6px; }
.lg-logo-fallback {
  display: grid; place-items: center;
  background: linear-gradient(135deg, var(--c-primary), var(--c-primary-strong));
}
.lg-logo-fallback .material-icons { color: #fff; font-size: 26px; }
.lg-org { font-weight: 700; font-size: 14px; line-height: 1.3; color: var(--c-text); }
.lg-org-logo { display: block; height: 30px; width: auto; margin-bottom: 6px; }
.dark .lg-org-logo { background: #fff; border-radius: 8px; padding: 3px 6px; }
.lg-org-sub { font-size: 12px; color: var(--c-muted); margin-top: 2px; }

.lg-form {
  margin: auto 0;
  padding: 28px 0 20px;
  max-width: 440px;
  width: 100%;
}

.lg-badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px; font-weight: 700;
  color: var(--c-primary);
  background: var(--c-primary-soft);
  margin-bottom: 14px;
}
.lg-badge .material-icons { font-size: 15px; }
.dark .lg-badge { color: #93C5FD; background: rgba(246, 160, 77, .16); }

.lg-title {
  font-size: 34px;
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: -.01em;
  margin: 0 0 10px;
  color: var(--c-text);
}
/* the orange of the Eça Ajuda mark (darker shade for legible text) */
.lg-title-accent { color: #c2570c; }
.dark .lg-title-accent { color: #f6a04d; }
.lg-sub { color: var(--c-muted); font-size: 14px; line-height: 1.5; margin: 0 0 18px; }

.lg-info {
  display: flex; gap: 10px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(59, 130, 246, .08);
  border: 1px solid rgba(59, 130, 246, .2);
  font-size: 12.5px; line-height: 1.45;
  color: var(--c-muted);
  margin-bottom: 18px;
}
.lg-info .material-icons { color: #3B82F6; font-size: 18px; flex-shrink: 0; }
.lg-info strong { display: block; color: var(--c-text); margin-bottom: 2px; }

.lg-error {
  background: #FEF2F2; border: 1px solid #FECACA; border-radius: 10px;
  padding: 10px 14px; font-size: 13px; color: #DC2626; margin-bottom: 14px;
}

.lg-btn-main {
  width: 100%;
  display: flex; align-items: center; justify-content: center; gap: 12px;
  padding: 14px 20px;
  border: 0; border-radius: 14px;
  font: 700 15px var(--font-sans);
  color: #fff;
  cursor: pointer;
  background: linear-gradient(135deg, var(--c-primary), var(--c-primary-strong));
  box-shadow: 0 10px 22px rgba(194, 87, 12, .22);
  transition: transform .15s ease, box-shadow .15s ease;
}
.lg-btn-main:hover { transform: translateY(-1px); box-shadow: 0 14px 28px rgba(194, 87, 12, .3); }
.dark .lg-btn-main { background: linear-gradient(135deg, #D8691A, #A8480A); box-shadow: 0 10px 22px rgba(0, 0, 0, .35); }
.lg-btn-main:disabled { opacity: .6; cursor: not-allowed; transform: none; }

.lg-ms-logo {
  display: grid; grid-template-columns: 1fr 1fr; gap: 2px;
  width: 18px; height: 18px;
  padding: 3px; border-radius: 5px; background: #fff;
  box-sizing: content-box;
}
.lg-ms-logo i { display: block; }
.lg-ms-logo i:nth-child(1) { background: #F25022; }
.lg-ms-logo i:nth-child(2) { background: #7FBA00; }
.lg-ms-logo i:nth-child(3) { background: #00A4EF; }
.lg-ms-logo i:nth-child(4) { background: #FFB900; }

.lg-hint { text-align: center; font-size: 12px; color: var(--c-muted); margin: 10px 0 0; }

.lg-link {
  display: block; margin: 12px auto 0;
  padding: 4px 8px; border: 0; background: transparent;
  color: var(--c-primary); font: 600 12.5px var(--font-sans);
  cursor: pointer; text-decoration: underline; text-underline-offset: 3px;
}

.lg-divider {
  display: flex; align-items: center; gap: 12px;
  margin: 18px 0 14px;
  font-size: 12px; color: var(--c-muted);
}
.lg-divider::before, .lg-divider::after { content: ''; flex: 1; height: 1px; background: var(--c-border); }

.lg-fields { display: flex; flex-direction: column; gap: 10px; }

.lg-btn-local {
  width: 100%;
  display: flex; align-items: center; justify-content: center; gap: 8px;
  margin-top: 12px; padding: 12px 18px;
  border: 0; border-radius: 12px;
  font: 700 14px var(--font-sans);
  color: var(--c-surface); background: var(--c-text);
  cursor: pointer;
}
.lg-btn-local .material-icons { font-size: 18px; }
.lg-btn-local:disabled { opacity: .5; cursor: not-allowed; }

.lg-btn-help {
  width: 100%;
  display: flex; align-items: center; justify-content: center; gap: 8px;
  margin-top: 16px; padding: 9px 14px;
  border: 0; border-radius: 12px;
  font: 700 13px var(--font-sans);
  color: var(--c-primary);
  background: var(--c-primary-soft);
  border: 1px solid color-mix(in srgb, var(--c-primary) 22%, transparent);
  cursor: pointer;
  transition: transform .15s ease;
}
.lg-btn-help:hover { transform: translateY(-1px); }
.lg-btn-help .material-icons { font-size: 17px; }

.lg-theme {
  display: flex; align-items: center; gap: 8px;
  margin-top: 18px; padding: 8px 10px;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: color-mix(in srgb, var(--c-surface) 70%, transparent);
}
.lg-theme > .material-icons { font-size: 17px; color: var(--c-muted); }
.lg-theme-label { flex: 1; font-size: 12.5px; font-weight: 700; color: var(--c-text); }
.lg-theme-toggle {
  display: inline-flex; overflow: hidden;
  border-radius: 8px; border: 1px solid var(--c-border); background: var(--c-bg);
}
.lg-theme-toggle button {
  min-width: 52px; padding: 6px 10px;
  border: 0; background: transparent; cursor: pointer;
  font: 700 12px var(--font-sans); color: var(--c-muted);
}
.lg-theme-toggle button.selected { background: var(--c-text); color: var(--c-surface); }

.lg-footer { font-size: 11.5px; color: var(--c-muted); margin: 0; }

/* ── Right (showcase) ── */
.lg-right {
  position: relative;
  flex: 1;
  margin: 16px 16px 16px 0;
  border-radius: 28px;
  overflow: hidden;
  display: flex;
  align-items: center;
  padding: 48px 56px;
  color: var(--c-text);
  background: linear-gradient(145deg, #FFF6EA 0%, #FFEFDB 50%, #FFF8EC 100%);
  border: 1px solid rgba(194, 87, 12, .1);
  box-shadow: 0 20px 50px rgba(194, 87, 12, .08);
}
.dark .lg-right {
  background: linear-gradient(145deg, #151B2B 0%, #131C30 55%, #10232A 100%);
  border-color: rgba(246, 160, 77, .14);
  box-shadow: none;
}
.lg-right-blob { position: absolute; border-radius: 50%; pointer-events: none; }
.lg-right-blob-1 { width: 340px; height: 340px; right: -110px; top: -110px; background: rgba(194, 87, 12, .07); }
.lg-right-blob-2 { width: 260px; height: 260px; left: -80px; bottom: -120px; background: rgba(255, 196, 61, .12); }

.lg-right-inner { position: relative; max-width: 520px; }
.lg-right-org { font-size: 24px; font-weight: 800; line-height: 1.2; margin-bottom: 6px; color: var(--c-text); }
.lg-right-site {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 13px; font-weight: 600; color: var(--c-primary); text-decoration: none;
}
.lg-right-site .material-icons { font-size: 14px; }
.lg-right-site:hover { text-decoration: underline; }

.lg-quote { font-size: 22px; font-weight: 600; line-height: 1.35; margin: 30px 0 8px; color: var(--c-text); }
.lg-quote-author { font-size: 13px; color: var(--c-muted); margin: 0 0 26px; }

.lg-mock {
  display: inline-block;
  padding: 10px;
  border-radius: 16px;
  background: rgba(255, 255, 255, .55);
  border: 1px solid rgba(194, 87, 12, .12);
  margin-bottom: 26px;
}
.dark .lg-mock { background: rgba(255, 255, 255, .04); border-color: rgba(246, 160, 77, .14); }
.lg-mock-row {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 14px;
  border-radius: 12px;
  background: var(--c-surface);
  color: var(--c-text);
  box-shadow: 0 8px 20px rgba(15, 23, 42, .08);
}
.lg-mock-dot { width: 10px; height: 10px; border-radius: 50%; box-shadow: 0 0 0 4px rgba(16, 185, 129, .2); }
.lg-mock-text strong { display: block; font-size: 13px; }
.lg-mock-text small { font-size: 11px; color: var(--c-muted); }
.lg-mock-pill {
  margin-left: 18px;
  font-size: 11px; font-weight: 700;
  padding: 3px 10px; border-radius: 999px;
  color: #059669; background: rgba(16, 185, 129, .14);
}

.lg-features { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 10px; }
.lg-features li {
  display: flex; align-items: center; gap: 12px;
  padding: 12px 14px;
  border-radius: 14px;
  background: rgba(255, 255, 255, .7);
  border: 1px solid rgba(194, 87, 12, .08);
}
.dark .lg-features li { background: rgba(255, 255, 255, .04); border-color: rgba(246, 160, 77, .12); }
.lg-feat-icon {
  width: 34px; height: 34px; border-radius: 10px; flex-shrink: 0;
  display: grid; place-items: center;
  box-shadow: 0 6px 14px rgba(15, 23, 42, .12);
}
.lg-feat-icon .material-icons { font-size: 18px; color: #fff; }
.lg-feat-title { font-size: 13.5px; font-weight: 700; color: var(--c-text); }
.lg-feat-sub { font-size: 12px; color: var(--c-muted); margin-top: 1px; }

/* ── Modals ── */
.modal-backdrop {
  position: fixed; inset: 0; z-index: 200;
  background: rgba(0, 0, 0, 0.50);
  display: grid; place-items: center; padding: 20px;
}
.modal-card { width: min(480px, 100%); max-height: calc(100vh - 40px); overflow-y: auto; border-radius: 16px; padding: 24px; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.modal-actions {
  display: flex; justify-content: flex-end; gap: 10px;
  padding-top: 16px; margin-top: 16px; border-top: 1px solid var(--c-border);
}

/* ── Responsive ── */
@media (max-width: 1100px) {
  .lg-left { padding: 28px 36px; }
  .lg-right { padding: 40px 36px; }
}

@media (max-width: 860px) {
  .lg-right { display: none; }
  .lg-left { width: 100%; min-width: 0; padding: max(env(safe-area-inset-top, 0px), 24px) 22px 24px; }
  .lg-form { max-width: none; }
  .lg-title { font-size: 28px; }
}
</style>
