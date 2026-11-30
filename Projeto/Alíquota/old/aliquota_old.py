import re
import math
import unicodedata
from pathlib import Path
import pandas as pd


# ============================================================
# 1. CONFIGURAÇÕES
# ============================================================

ARQUIVO_ORIGINAL = Path(
    "Main_TI/Dados 2027/fichas_propostas - 31-05-2027.txt"
)

# Ajuste os nomes dos arquivos de escritório e alimentos
# para os nomes reais existentes na sua pasta.
ARQUIVOS_OLLAMA = {
    "TI": Path("Main_TI/Dados 2027/resposta_ollama_teste_31-05-2027.txt"),
    "ESCRITORIO": Path("Main_Escritorio/Dados 2027/resposta_ollama_teste_31-05-2027.txt"),
    "ALIMENTOS": Path("Main_Alimentos/Dados 2027/resposta_ollama_teste_31-05-2027.txt"),
}

PASTA_SAIDA = Path("Alíquota")

# Parâmetros estatísticos
CONFIANCA = 0.95
MARGEM_ERRO = 0.05
PROPORCAO = 0.50

# Semente fixa para garantir reprodutibilidade
SEMENTE = 42


# ============================================================
# 2. NORMALIZAÇÃO DOS CAMPOS
# ============================================================

def normalizar_texto(valor):
    if valor is None:
        return ""

    valor = str(valor).strip().upper()

    valor = unicodedata.normalize("NFKD", valor)
    valor = "".join(
        c for c in valor
        if not unicodedata.combining(c)
    )

    valor = re.sub(r"[^A-Z0-9]", "", valor)

    return valor


def normalizar_sequencial(valor):
    valor = str(valor).strip()

    # Trata sequenciais numéricos, inclusive zeros à esquerda
    if re.fullmatch(r"\d+(\.0+)?", valor):
        return str(int(float(valor)))

    return valor.upper()


def extrair_campo(texto, campo):
    padrao = (
        rf"(?im)^\s*{re.escape(campo)}\s*:\s*(.*?)\s*$"
    )

    resultado = re.search(padrao, texto)

    if resultado:
        return resultado.group(1).strip().rstrip(",")

    return None


# ============================================================
# 3. LEITURA DAS FICHAS ORIGINAIS
# ============================================================

def carregar_fichas_originais(caminho):

    texto = caminho.read_text(encoding="utf-8-sig")

    # Cada ficha começa com PROPOSTA Nº
    blocos = re.split(
        r"(?=^PROPOSTA\s*N[º°]\s*\d+)",
        texto,
        flags=re.MULTILINE | re.IGNORECASE
    )

    fichas = []

    for bloco in blocos:

        numero = re.search(
            r"PROPOSTA\s*N[º°]\s*(\d+)",
            bloco,
            re.IGNORECASE
        )

        if not numero:
            continue

        proposta_numero = int(numero.group(1))

        sequencial = extrair_campo(
            bloco, "Sequencial Compra"
        )

        razao_social = extrair_campo(
            bloco, "Órgão (Razão Social)"
        )

        ano = extrair_campo(bloco, "Ano da Compra")

        if not sequencial or not razao_social:
            print(
                f"[AVISO] Ficha {proposta_numero} "
                "sem identificador suficiente."
            )
            continue

        chave = (
            normalizar_texto(razao_social),
            normalizar_sequencial(sequencial)
        )

        fichas.append({
            "proposta_numero": proposta_numero,
            "razao_social": razao_social,
            "sequencial": sequencial,
            "ano": ano,
            "chave": chave,
            "ficha_original": bloco.strip()
        })

    return fichas


# ============================================================
# 4. LEITURA DAS RESPOSTAS POSITIVAS DO OLLAMA
# ============================================================

def carregar_respostas_ollama(caminho):

    texto = caminho.read_text(encoding="utf-8-sig")

    # Cada resposta começa com Razão social
    blocos = re.split(
        r"(?=^\s*Razão social\s*:)",
        texto,
        flags=re.MULTILINE | re.IGNORECASE
    )

    respostas = []

    for bloco in blocos:

        razao_social = extrair_campo(
            bloco, "Razão social"
        )

        numero_contrato = extrair_campo(
            bloco, "Número do contrato"
        )

        classificacao = extrair_campo(
            bloco, "É computação"
        )

        if not razao_social or not numero_contrato:
            continue

        # Os arquivos fornecidos devem conter respostas positivas
        if classificacao and classificacao.lower() != "true":
            continue

        chave = (
            normalizar_texto(razao_social),
            normalizar_sequencial(numero_contrato)
        )

        respostas.append({
            "razao_social": razao_social,
            "numero_contrato": numero_contrato,
            "chave": chave,
            "resposta_ollama": bloco.strip()
        })

    return respostas


# ============================================================
# 5. CÁLCULO DO TAMANHO DA AMOSTRA
# ============================================================

def calcular_amostra(populacao):

    if populacao <= 0:
        return 0

    if populacao == 1:
        return 1

    z = 1.959963984540054  # 95% de confiança

    p = PROPORCAO
    e = MARGEM_ERRO

    numerador = populacao * (z ** 2) * p * (1 - p)

    denominador = (
        (e ** 2) * (populacao - 1)
        + (z ** 2) * p * (1 - p)
    )

    tamanho = math.ceil(numerador / denominador)

    return min(tamanho, populacao)


# ============================================================
# 6. CRIAÇÃO DO ÍNDICE DAS FICHAS
# ============================================================

def criar_indice(fichas):

    indice = {}

    for ficha in fichas:

        chave = ficha["chave"]

        indice.setdefault(chave, []).append(ficha)

    return indice


# ============================================================
# 7. PROCESSAMENTO DE CADA ÁREA
# ============================================================

def processar_area(area, caminho_ollama, fichas, indice):

    print("\n" + "=" * 65)
    print(f"PROCESSANDO ÁREA: {area}")
    print("=" * 65)

    respostas = carregar_respostas_ollama(caminho_ollama)

    chaves_positivas = {
        resposta["chave"] for resposta in respostas
    }

    # Identifica chaves duplicadas no arquivo original
    chaves_duplicadas = {
        chave
        for chave, registros in indice.items()
        if len(registros) > 1
    }

    positivas = []
    ambiguidades = []
    nao_encontradas = []

    for resposta in respostas:

        chave = resposta["chave"]

        registros = indice.get(chave, [])

        if len(registros) == 0:
            nao_encontradas.append({
                "area": area,
                "razao_social_ollama": resposta["razao_social"],
                "numero_contrato": resposta["numero_contrato"]
            })

        elif len(registros) > 1:
            ambiguidades.append({
                "area": area,
                "razao_social": resposta["razao_social"],
                "numero_contrato": resposta["numero_contrato"],
                "propostas_encontradas": [
                    r["proposta_numero"] for r in registros
                ]
            })

        else:
            ficha = registros[0].copy()

            ficha["estrato_gemma"] = "POSITIVA"

            positivas.append(ficha)

    # Remove duplicidades nas respostas positivas
    positivas_unicas = {
        ficha["proposta_numero"]: ficha
        for ficha in positivas
    }

    positivas = list(positivas_unicas.values())

    # Chaves ambíguas não podem ser consideradas negativas
    chaves_indisponiveis = (
        chaves_duplicadas
        | chaves_positivas.intersection(chaves_duplicadas)
    )

    # As negativas são as fichas que não aparecem
    # no arquivo de respostas positivas do Ollama.
    negativas = []

    for ficha in fichas:

        chave = ficha["chave"]

        if chave in chaves_indisponiveis:
            continue

        if chave not in chaves_positivas:

            registro = ficha.copy()
            registro["estrato_gemma"] = "NEGATIVA"

            negativas.append(registro)

    # ========================================================
    # 8. CÁLCULO DAS AMOSTRAS
    # ========================================================

    n_positivas = len(positivas)
    n_negativas = len(negativas)

    amostra_pos = calcular_amostra(n_positivas)
    amostra_neg = calcular_amostra(n_negativas)

    print(f"Positivas encontradas: {n_positivas}")
    print(f"Negativas identificadas: {n_negativas}")

    print(f"Amostra positiva: {amostra_pos}")
    print(f"Amostra negativa: {amostra_neg}")

    # ========================================================
    # 9. SORTEIO ALEATÓRIO
    # ========================================================

    df_positivas = pd.DataFrame(positivas)
    df_negativas = pd.DataFrame(negativas)

    sorteio_pos = df_positivas.sample(
        n=amostra_pos,
        random_state=SEMENTE
    ) if amostra_pos else df_positivas

    sorteio_neg = df_negativas.sample(
        n=amostra_neg,
        random_state=SEMENTE
    ) if amostra_neg else df_negativas

    # ========================================================
    # 10. CRIAÇÃO DA AMOSTRA CEGA
    # ========================================================

    amostra = pd.concat(
        [sorteio_pos, sorteio_neg],
        ignore_index=True
    )

    amostra = amostra.sample(
        frac=1,
        random_state=SEMENTE
    ).reset_index(drop=True)

    # Arquivo destinado ao avaliador humano
    validacao = pd.DataFrame({
        "ID_Avaliacao": range(1, len(amostra) + 1),
        "Area": area,
        "Numero_Proposta": amostra["proposta_numero"],
        "Ficha_Original": amostra["ficha_original"],
        "Classificacao_Humana": "",
        "Observacoes": ""
    })

    # Não incluir a classificação do Gemma neste arquivo
    caminho_validacao = (
        PASTA_SAIDA / f"validacao_humana_{area}.csv"
    )

    validacao.to_csv(
        caminho_validacao,
        index=False,
        encoding="utf-8-sig"
    )

    # ========================================================
    # 11. ARQUIVO INTERNO DE CONTROLE DO PESQUISADOR
    # ========================================================

    controle = amostra[[
        "proposta_numero",
        "razao_social",
        "sequencial",
        "ano",
        "estrato_gemma",
        "ficha_original"
    ]].copy()

    controle.insert(0, "area", area)

    caminho_controle = (
        PASTA_SAIDA / f"controle_pesquisador_{area}.csv"
    )

    controle.to_csv(
        caminho_controle,
        index=False,
        encoding="utf-8-sig"
    )

    # ========================================================
    # 12. RELATÓRIO DE INCONSISTÊNCIAS
    # ========================================================

    pd.DataFrame(ambiguidades).to_csv(
        PASTA_SAIDA / f"ambiguidades_{area}.csv",
        index=False,
        encoding="utf-8-sig"
    )

    pd.DataFrame(nao_encontradas).to_csv(
        PASTA_SAIDA / f"nao_encontradas_{area}.csv",
        index=False,
        encoding="utf-8-sig"
    )

    resumo = {
        "area": area,
        "total_respostas_ollama": len(respostas),
        "positivas_correspondentes": n_positivas,
        "negativas_identificadas": n_negativas,
        "amostra_positiva": amostra_pos,
        "amostra_negativa": amostra_neg,
        "total_amostra": amostra_pos + amostra_neg,
        "ambiguidades": len(ambiguidades),
        "nao_encontradas": len(nao_encontradas)
    }

    print(f"Arquivo humano: {caminho_validacao}")
    print(f"Arquivo de controle: {caminho_controle}")
    print(f"Ambiguidades: {len(ambiguidades)}")
    print(f"Não encontradas: {len(nao_encontradas)}")

    return resumo


# ============================================================
# 13. EXECUÇÃO PRINCIPAL
# ============================================================

def main():

    PASTA_SAIDA.mkdir(
        parents=True,
        exist_ok=True
    )

    print("Carregando fichas originais...")

    fichas = carregar_fichas_originais(
        ARQUIVO_ORIGINAL
    )

    print(f"Fichas carregadas: {len(fichas)}")

    indice = criar_indice(fichas)

    resultados = []

    for area, caminho in ARQUIVOS_OLLAMA.items():

        if not caminho.exists():
            print(
                f"\n[ERRO] Arquivo não encontrado: {caminho}"
            )
            continue

        resumo = processar_area(
            area,
            caminho,
            fichas,
            indice
        )

        resultados.append(resumo)

    # Relatório consolidado
    if resultados:

        df_resumo = pd.DataFrame(resultados)

        df_resumo.to_csv(
            PASTA_SAIDA / "resumo_amostragem.csv",
            index=False,
            encoding="utf-8-sig"
        )

        print("\n" + "=" * 65)
        print("AMOSTRAGEM CONCLUÍDA")
        print("=" * 65)

        print(df_resumo.to_string(index=False))

    else:
        print("Nenhuma área foi processada.")


if __name__ == "__main__":
    main()
