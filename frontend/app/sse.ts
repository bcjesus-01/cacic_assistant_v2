// Lógica pura do stream SSE (sem React): interpretar um bloco de evento e atualizar o estado.

export type EstadoStream = {
  texto: string;
  finished: boolean;
  erro: string;
  // Tipo do erro, para a tela escolher o botão certo.
  tipoErro: "" | "erro" | "cota" | "ocupado" | "limite" | "bloqueado";
  fontes: string[];
};

export const MENSAGEM_CONEXAO =
  "Não foi possível falar com o assistente agora. Verifique sua conexão e tente novamente.";
export const MENSAGEM_SEM_RESPOSTA = "Não recebi resposta do servidor. Tente novamente.";

export function estadoInicial(): EstadoStream {
  return { texto: "", finished: false, erro: "", tipoErro: "", fontes: [] };
}

// Mensagem amigável para respostas HTTP que não são um stream.
export function mensagemHttp(status: number): string {
  if (status === 429) return "Muitas perguntas em pouco tempo. Aguarde um instante e tente novamente.";
  if (status >= 500) return "O assistente está indisponível no momento. Tente novamente em instantes.";
  return MENSAGEM_CONEXAO;
}

// Separa um bloco SSE (entre linhas em branco) em nome do evento e dado cru.
export function lerEvento(bruto: string): { nome: string; data: string } | null {
  let nome = "message";
  const linhasData: string[] = [];
  for (const line of bruto.split(/\r?\n/)) {
    if (line.startsWith("event:")) {
      nome = line.slice(6).trim() || "message";
    } else if (line.startsWith("data:")) {
      const valor = line.slice(5);
      linhasData.push(valor.startsWith(" ") ? valor.slice(1) : valor);
    }
  }
  if (linhasData.length === 0) return null;
  return { nome, data: linhasData.join("\n") };
}

const EVENTOS_ERRO = ["error", "cota", "ocupado", "limite", "bloqueado"] as const;

// Aplica um evento ao estado. Eventos de erro mostram só a mensagem (o texto parcial é
// descartado, para não deixar meia resposta enganosa); nomes desconhecidos são ignorados.
export function aplicarEvento(estado: EstadoStream, nome: string, data: string): void {
  if (data === "[DONE]") {
    estado.finished = true;
    return;
  }

  let conteudo = data;
  try {
    const parsed = JSON.parse(data); // o backend envia cada token como string JSON
    if (typeof parsed === "string") conteudo = parsed;
  } catch {
    /* se não for JSON, usa o texto cru */
  }

  if ((EVENTOS_ERRO as readonly string[]).includes(nome)) {
    estado.erro = conteudo;
    estado.tipoErro = nome as EstadoStream["tipoErro"];
    estado.texto = "";
  } else if (nome === "reset") {
    estado.texto = "";
  } else if (nome === "fontes") {
    try {
      const parsedFontes = JSON.parse(data);
      if (Array.isArray(parsedFontes)) estado.fontes = parsedFontes;
    } catch {
      /* evento malformado: ignora, não afeta a resposta em si */
    }
  } else if (nome === "message") {
    estado.texto += conteudo;
  }
  // qualquer outro nome: ignorado
}
