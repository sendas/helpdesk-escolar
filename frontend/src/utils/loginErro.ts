// Mensagens do regresso da entrada Microsoft (/login?erro=...), enviadas pelo servidor em /auth/azure-callback
const MENSAGENS: Record<string, string> = {
  aluno:
    'As contas de aluno não entram no Eça Ajuda: é o centro de apoio dos professores e funcionários. '
    + 'Se é aluno ou encarregado de educação e precisa de ajuda (por exemplo, não consegue entrar no mail da escola ou no Inovar), '
    + 'carregue em «Não consigo entrar» e deixe o pedido, ou fale com o diretor de turma.',
  microsoft:
    'A Microsoft não deixou entrar com esta conta. Tente outra vez; se continuar, carregue em «Não consigo entrar» e deixe o pedido.',
  expirou: 'O pedido de entrada expirou. Carregue outra vez em «Entrar com email ou conta da escola».',
  falhou: 'Não foi possível entrar com a conta Microsoft. Tente outra vez dentro de momentos.',
}

/** Lê ?erro= do endereço, devolve a mensagem e limpa o endereço (para não reaparecer ao recarregar). */
export function erroDaEntrada(): string {
  const params = new URLSearchParams(window.location.search)
  const codigo = params.get('erro')
  if (!codigo) return ''
  params.delete('erro')
  const resto = params.toString()
  window.history.replaceState(window.history.state, '', window.location.pathname + (resto ? `?${resto}` : '') + window.location.hash)
  return MENSAGENS[codigo] || MENSAGENS.falhou
}
