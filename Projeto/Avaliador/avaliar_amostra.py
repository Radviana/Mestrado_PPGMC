import re
import csv
import ollama
import subprocess
import pandas as pd
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQUIVO_ENTRADA = PASTA / "amostra_fichas_propostas.csv"
ARQUIVO_DETALHADO = PASTA / "resultado_ollama_380_detalhado.csv"
ARQUIVO_CONSOLIDADO = PASTA / "resultado_ollama_380_consolidado.csv"

MODELO = "gemma3"

AREAS = ("TI", "ESCRITORIO", "ALIMENTOS")

COLUNAS_DETALHADO = [
    "ID_PROPOSTA",
    "Registro_Original",
    "Area",
    "Modelo",
    "Status_Execucao",
    "Classificacao_Ollama",
    "Justificativa",
    "Resposta_Bruta",
    "Opcoes_Geracao",
    "Observacao",
]


# Função para gerar o prompt de avaliação de licitações de tecnologia da informação
def prompt_ti(proposta):
    return f"""
Você é um analista especializado em licitações públicas e tecnologia da informação.

Analise o conteúdo de {proposta} e determine se a licitação representa uma oportunidade na área de computação, com foco em:
- computadores
- notebooks
- servidores
- supercomputadores
- infraestrutura de TI

Regras importantes:

1. Se a licitação não for de computação, apenas retorne "Proposta X não é computação" onde X é o número do contrato

2. Use principalmente:
- "objetoCompra"
- "informacaoComplementar"
- contexto semântico

3. Diferencie:
- Compra direta de equipamentos
- Serviços relacionados à TI
- Itens não relacionados
4. Seja conservador: só marque como computação se houver evidência clara ou plausível.

5. Caso a licitação não seja da área, retorne como "Proposta X não é computação" e siga para a próxima.
6. Para a saída, formate exatamente como abaixo, sem alterar a estrutura, mesmo que algum campo seja null ou vazio:
Razão social: razão social da empresa contratante,
É computação: true/false,
Número do contrato: usando o campo Sequencial Compra,
Tipo principal: computadores | notebooks | servidores | supercomputadores | infraestrutura_ti | nao_aplicavel,
Subtipo: descrição mais específica ou null,
Indicadores encontrados: "palavra1", "palavra2",
Risco de ser falso positivo: baixo | medio | alto,
Justificativa: "explicação técnica baseada nos dados"
"""


# Função para gerar o prompt de avaliação de materiais de escritório e papelaria
def prompt_escritorio(proposta):
    return f"""
Você é um analista especializado em licitações públicas e materiais de escritório e papelaria.

Analise o conteúdo de {proposta} e determine se a licitação representa uma oportunidade na área de materiais de escritório e papelaria, com foco em:
- canetas, lápis, lapiseiras e marcadores
- papel, blocos, envelopes e etiquetas
- cadernos, agendas e materiais para escrita
- pastas, arquivos e organizadores
- grampeadores, clipes, tesouras e outros acessórios de escritório
- materiais e suprimentos de escritório em geral

Regras importantes:

1. Se a licitação não for de materiais de escritório ou papelaria, apenas retorne "Proposta X não é material de escritório" onde X é o número do contrato
2. Use principalmente:
- "objetoCompra"
- "informacaoComplementar"
- contexto semântico

3. Diferencie:
- Compra direta de materiais de escritório e papelaria
- Serviços relacionados ao fornecimento desses materiais
- Itens não relacionados

4. Seja conservador: só marque como material de escritório se houver evidência clara ou plausível.

5. Caso a licitação não seja da área, retorne como "Proposta X não é material de escritório" e siga para a próxima.
6. Para a saída, formate exatamente como abaixo, sem alterar a estrutura, mesmo que algum campo seja null ou vazio:
Razão social: razão social da empresa contratante,
É material de escritório: true/false,
Número do contrato: usando o campo Sequencial Compra,
Tipo principal: escrita | papel | cadernos_agendas | organizacao_arquivamento | acessorios_escritorio | suprimentos_escritorio | nao_aplicavel,
Subtipo: descrição mais específica ou null,
Indicadores encontrados: "palavra1", "palavra2",
Risco de ser falso positivo: baixo | medio | alto,
Justificativa: "explicação técnica baseada nos dados"
"""


# Função para gerar o prompt de avaliação de alimentos e nutrição
def prompt_alimentos(proposta):
    return f"""
Você é um analista especializado em licitações públicas e alimentos.

Analise o conteúdo de {proposta} e determine se a licitação representa uma oportunidade na área de alimentação e nutrição, com foco em:

- hortifruti
- frutas
- legumes
- verduras
- alimentos perecíveis
- merenda escolar
- gêneros alimentícios
- produtos agropecuários

Regras importantes:
1. Se a licitação não for de alimentação, apenas retorne "Proposta X não é alimentação" onde X é o número do contrato

2. Use principalmente:
- "objetoCompra"
- "informacaoComplementar"
- contexto semântico

3. Diferencie:
- Compra direta de alimentos
- Serviços de alimentação ou nutrição
- Itens não relacionados a alimentos

4. Seja conservador: só marque como alimentação se houver evidência clara ou plausível.
5. Caso a licitação não seja da área, retorne como "Proposta X não é alimentação" e siga para a próxima.
6. Para a saída, formate exatamente como abaixo, sem alterar a estrutura, mesmo que algum campo seja null ou vazio:
Razão social: razão social da empresa contratante,
É alimentação: true/false,
Número do contrato: usando o campo Sequencial Compra,
Tipo principal: hortifruti | frutas | legumes | verduras | pereciveis | merenda_escolar | alimentos | nao_aplicavel,
Subtipo: descrição mais específica ou null,
Indicadores encontrados: "palavra1", "palavra2",
Risco de ser falso positivo: baixo | medio | alto,
Justificativa: "explicação técnica baseada nos dados"
"""


PROMPTS = {
    "TI": prompt_ti,
    "ESCRITORIO": prompt_escritorio,
    "ALIMENTOS": prompt_alimentos,
}

ROTULOS = {
    "TI": "É computação",
    "ESCRITORIO": "É material de escritório",
    "ALIMENTOS": "É alimentação",
}


# Função para extrair campos da ficha de proposta a partir do texto bruto.
def extrair_campos_ficha(texto):
    campos = {}
    for linha in str(texto).splitlines():
        linha = linha.strip()
        if not linha or ":" not in linha:
            continue
        chave, valor = linha.split(":", 1)
        chave = chave.strip()
        valor = valor.strip()
        if chave and chave not in campos:
            campos[chave] = valor
    return campos


# Função para obter a proposta formatada para o prompt, incluindo os campos extraídos da ficha.
def obter_proposta_para_prompt(texto):
    campos = extrair_campos_ficha(texto)

    # Mantém todos os campos textuais originais em "dadosFicha" e também
    # mapeia os campos usados pelos prompts para nomes equivalentes aos da API.
    proposta = {
        "orgaoEntidade": {
            "razaoSocial": campos.get("Órgão (Razão Social)", "-"),
            "cnpj": campos.get("CNPJ do Órgão", "-"),
        },
        "sequencialCompra": campos.get("Sequencial Compra", "-"),
        "objetoCompra": campos.get("Objeto", "-"),
        "informacaoComplementar": campos.get("Informação Complementar", "-"),
        "numeroControlePNCP": campos.get("Número Controle PNCP", "-"),
        "anoCompra": campos.get("Ano da Compra", "-"),
        "numeroCompra": campos.get("Número da Compra", "-"),
        "modalidadeNome": campos.get("Modalidade", "-"),
        "unidadeOrgao": {
            "ufSigla": campos.get("UF", "-"),
            "municipioNome": campos.get("Município", "-"),
            "nomeUnidade": campos.get("Unidade", "-"),
        },
        "dadosFicha": campos,
    }
    return proposta, campos


# Função para classificar a resposta do modelo como POSITIVO, NEGATIVO ou INDETERMINADO com base no rótulo esperado e na presença de palavras-chave negativas.
def classificar_resposta(area, resposta):
    rotulo = re.escape(ROTULOS[area])
    padrao = rf"{rotulo}\s*:\s*(true|false)\b"
    encontrado = re.search(padrao, resposta or "", flags=re.IGNORECASE)

    if encontrado:
        return "POSITIVO" if encontrado.group(1).lower() == "true" else "NEGATIVO"

    # Os prompts originais também admitem uma resposta curta negativa.
    negativos = {
        "TI": r"não é computação",
        "ESCRITORIO": r"não é material de escritório",
        "ALIMENTOS": r"não é alimentação",
    }
    if re.search(negativos[area], resposta or "", flags=re.IGNORECASE):
        return "NEGATIVO"

    # Não converter resposta ausente ou fora do formato em negativo.
    return "INDETERMINADO"


# Função para extrair a justificativa da resposta do modelo, procurando a seção "Justificativa" e retornando seu conteúdo.
def extrair_justificativa(resposta):
    match = re.search(
        r"Justificativa\s*:\s*(.*)",
        resposta or "",
        flags=re.IGNORECASE | re.DOTALL,
    )
    return match.group(1).strip() if match else ""


# Função para carregar os registros concluídos do arquivo detalhado, retornando um conjunto de tuplas (ID_PROPOSTA, Area) para evitar reprocessamento.
def carregar_concluidos():
    concluidos = set()
    if ARQUIVO_DETALHADO.exists():
        try:
            anterior = pd.read_csv(ARQUIVO_DETALHADO, dtype=str).fillna("")
            for _, linha in anterior.iterrows():
                if linha.get("Status_Execucao") == "SUCESSO":
                    concluidos.add(
                        (linha.get("ID_PROPOSTA", ""), linha.get("Area", "")))
        except Exception as erro:
            raise RuntimeError(
                f"Não foi possível ler {ARQUIVO_DETALHADO}: {erro}"
            )
    return concluidos


# Função para gravar o resultado da avaliação em um arquivo CSV detalhado, criando o cabeçalho se o arquivo não existir.
def gravar_resultado(registro):
    existe = ARQUIVO_DETALHADO.exists()
    with ARQUIVO_DETALHADO.open(
        "a", newline="", encoding="utf-8-sig"
    ) as arquivo:
        escritor = csv.DictWriter(
            arquivo,
            fieldnames=COLUNAS_DETALHADO,
            extrasaction="ignore",
        )
        if not existe:
            escritor.writeheader()
        escritor.writerow(registro)


# Função para executar a avaliação de uma área específica usando o modelo Ollama, capturando a resposta, classificando-a e retornando um dicionário com os resultados.
def executar_area(client, area, id_proposta, registro_original, proposta):
    prompt = PROMPTS[area]

    try:
        resposta_obj = client.generate(
            model=MODELO,
            prompt=prompt(proposta),
        )

        resposta = resposta_obj.response
        classificacao = classificar_resposta(area, resposta)

        return {
            "ID_PROPOSTA": id_proposta,
            "Registro_Original": registro_original,
            "Area": area,
            "Modelo": MODELO,
            "Status_Execucao": "SUCESSO",
            "Classificacao_Ollama": classificacao,
            "Justificativa": extrair_justificativa(resposta),
            "Resposta_Bruta": resposta,
            "Opcoes_Geracao": "Padrão do Ollama",
            "Observacao": "",
        }

    except Exception as erro:
        return {
            "ID_PROPOSTA": id_proposta,
            "Registro_Original": registro_original,
            "Area": area,
            "Modelo": MODELO,
            "Status_Execucao": "ERRO",
            "Classificacao_Ollama": "NAO_AVALIADO",
            "Justificativa": "",
            "Resposta_Bruta": "",
            "Opcoes_Geracao": "Padrão do Ollama",
            "Observacao": f"{type(erro).__name__}: {erro}",
        }


# Função para gerar um arquivo consolidado a partir do detalhado, mantendo apenas a última ocorrência de cada proposta/área e mesclando os resultados por ID_PROPOSTA e Registro_Original.
def gerar_consolidado():
    if not ARQUIVO_DETALHADO.exists():
        return

    detalhado = pd.read_csv(ARQUIVO_DETALHADO, dtype=str).fillna("")
    if detalhado.empty:
        return

    # Mantém a última ocorrência de cada proposta/área, útil após retomadas.
    detalhado = detalhado.drop_duplicates(
        subset=["ID_PROPOSTA", "Area"], keep="last"
    )

    partes = []
    for area in AREAS:
        colunas = [
            "ID_PROPOSTA",
            "Registro_Original",
            "Classificacao_Ollama",
            "Justificativa",
            "Resposta_Bruta",
            "Status_Execucao",
        ]
        parte = detalhado.loc[detalhado["Area"] == area, colunas].copy()
        parte = parte.rename(
            columns={
                "Classificacao_Ollama": f"OLLAMA_{area}",
                "Justificativa": f"JUSTIFICATIVA_{area}",
                "Resposta_Bruta": f"RESPOSTA_BRUTA_{area}",
                "Status_Execucao": f"STATUS_{area}",
            }
        )
        partes.append(parte)

    consolidado = partes[0]
    for parte in partes[1:]:
        consolidado = consolidado.merge(
            parte, on=["ID_PROPOSTA", "Registro_Original"], how="outer"
        )

    consolidado.to_csv(
        ARQUIVO_CONSOLIDADO,
        index=False,
        encoding="utf-8-sig",
    )


# Função principal que coordena a execução do script, incluindo a leitura do CSV de entrada, verificação de colunas, inicialização do cliente Ollama, execução das avaliações por área e geração dos arquivos detalhado e consolidado.
def main():
    if not ARQUIVO_ENTRADA.exists():
        raise FileNotFoundError(
            f"Arquivo não encontrado: {ARQUIVO_ENTRADA}\n"
            "Coloque avaliar_amostra.py na mesma pasta do CSV "
            "ou ajuste ARQUIVO_ENTRADA no início do script."
        )

    amostra = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")

    if "Registro_Completo" not in amostra.columns:
        raise ValueError(
            "O CSV precisa conter a coluna 'Registro_Completo'."
        )

    if "Registro_Original" not in amostra.columns:
        amostra["Registro_Original"] = [
            str(i + 1) for i in range(len(amostra))
        ]

    if "ID_PROPOSTA" not in amostra.columns:
        amostra["ID_PROPOSTA"] = amostra["Registro_Original"].apply(
            lambda x: f"PROP_{x}"
        )

    if amostra["ID_PROPOSTA"].duplicated().any():
        raise ValueError(
            "Há IDs de proposta duplicados no CSV. "
            "Verifique a coluna ID_PROPOSTA antes de executar."
        )

    print(f"Fichas carregadas: {len(amostra)}")
    print(f"Modelo: {MODELO}")
    print("Verificando disponibilidade do modelo no Ollama...")

    # O modelo precisa estar instalado localmente. O pull não é automático
    # para evitar iniciar um download grande sem confirmação.
    client = ollama.Client()
    client.show(MODELO)

    concluidos = carregar_concluidos()
    total_tarefas = len(amostra) * len(AREAS)
    tarefas_pendentes = sum(
        1
        for _, linha in amostra.iterrows()
        for area in AREAS
        if (linha["ID_PROPOSTA"], area) not in concluidos
    )

    print(f"Classificações previstas: {total_tarefas}")
    print(f"Já concluídas: {total_tarefas - tarefas_pendentes}")
    print(f"Pendentes: {tarefas_pendentes}")

    for indice, linha in amostra.iterrows():
        id_proposta = linha["ID_PROPOSTA"]
        registro_original = linha["Registro_Original"]
        texto_ficha = linha["Registro_Completo"]

        proposta, campos = obter_proposta_para_prompt(texto_ficha)

        print(
            f"\nFicha {indice + 1}/{len(amostra)} — "
            f"{id_proposta} — Sequencial: "
            f"{campos.get('Sequencial Compra', '-')}"
        )

        for area in AREAS:
            if (id_proposta, area) in concluidos:
                print(f"  {area}: já concluída; pulando.")
                continue

            print(f"  Executando {area}...")
            resultado = executar_area(
                client,
                area,
                id_proposta,
                registro_original,
                proposta,
            )
            gravar_resultado(resultado)

            if resultado["Status_Execucao"] == "SUCESSO":
                concluidos.add((id_proposta, area))

            print(
                f"  {area}: {resultado['Classificacao_Ollama']} "
                f"({resultado['Status_Execucao']})"
            )

    gerar_consolidado()

    print("\nExecução finalizada.")
    print(f"Detalhado: {ARQUIVO_DETALHADO}")
    print(f"Consolidado: {ARQUIVO_CONSOLIDADO}")
    print(
        "Confira registros INDETERMINADOS e ERROS antes de calcular "
        "as métricas."
    )


if __name__ == "__main__":
    main()
