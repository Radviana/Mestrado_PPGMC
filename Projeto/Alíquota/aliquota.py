import re
import math
import random
import pandas as pd
from pathlib import Path


# ============================================================
# CONFIGURAÇÕES
# ============================================================

ARQUIVO_FICHAS =  Path(
    "Main_TI/Dados 2027/fichas_propostas - 31-05-2027.txt"
)

ARQUIVOS_OLLAMA = {
    "TI": Path("Main_TI/Dados 2027/resposta_ollama_teste_31-05-2027.txt"),
    "ESCRITORIO": Path("Main_Escritorio/Dados 2027/resposta_ollama_teste_31-05-2027.txt"),
    "ALIMENTOS": Path("Main_Alimentos/Dados 2027/resposta_ollama_teste_31-05-2027.txt")
}

CONFIANCA_Z = 1.959963984540054  # 95%
MARGEM_ERRO = 0.05               # 5%
PROPORCAO = 0.5                  # 50%
SEMENTE = 42
PASTA_ALIQUOTA = Path(__file__).resolve().parent


# ============================================================
# CÁLCULO DO TAMANHO DA AMOSTRA
# ============================================================

def calcular_amostra(populacao):
    """
    Calcula o tamanho da amostra considerando:
    - 95% de confiança;
    - 5% de margem de erro;
    - proporção de 50%;
    - correção para população finita.
    """

    if populacao <= 0:
        return 0

    z = CONFIANCA_Z
    e = MARGEM_ERRO
    p = PROPORCAO

    numerador = populacao * (z ** 2) * p * (1 - p)

    denominador = (
        (e ** 2) * (populacao - 1)
        + (z ** 2) * p * (1 - p)
    )

    return math.ceil(numerador / denominador)


# ============================================================
# LEITURA E SEPARAÇÃO DAS FICHAS ORIGINAIS
# ============================================================

def carregar_fichas(caminho):
    texto = caminho.read_text(encoding="utf-8-sig")

    registros = re.split(
        r"(?=^PROPOSTA\s*N[º°o.]?\s*\d+)",
        texto,
        flags=re.MULTILINE | re.IGNORECASE
    )

    registros = [
        registro.strip()
        for registro in registros
        if re.search(
            r"^PROPOSTA\s*N[º°o.]?\s*\d+",
            registro.strip(),
            flags=re.IGNORECASE
        )
    ]

    return registros


# ============================================================
# LEITURA E SEPARAÇÃO DAS RESPOSTAS DO OLLAMA
# ============================================================

def carregar_respostas_ollama(caminho):
    texto = caminho.read_text(encoding="utf-8-sig")

    registros = re.split(
        r"(?=^Razão social\s*:)",
        texto,
        flags=re.MULTILINE | re.IGNORECASE
    )

    registros = [
        registro.strip()
        for registro in registros
        if re.search(
            r"^Razão social\s*:",
            registro.strip(),
            flags=re.IGNORECASE
        )
    ]

    return registros


# ============================================================
# SORTEIO ALEATÓRIO
# ============================================================

def sortear_registros(registros, quantidade, area, nome_arquivo):
    quantidade = min(quantidade, len(registros))

    sorteados = random.sample(
        list(enumerate(registros, start=1)),
        quantidade
    )

    dados = []

    for numero_original, registro in sorteados:
        dados.append({
            "Area": area,
            "Arquivo_Origem": nome_arquivo,
            "Registro_Original": numero_original,
            "Registro_Completo": registro,
            "Classificacao_Humana": "",
            "Observacoes": ""
        })

    return pd.DataFrame(dados)


# ============================================================
# EXPORTAÇÃO
# ============================================================

def exportar_amostra(df, nome_arquivo):
    caminho_saida = PASTA_ALIQUOTA / nome_arquivo
    df.to_csv(
        caminho_saida,
        index=False,
        encoding="utf-8-sig"
    )


# ============================================================
# EXECUÇÃO PRINCIPAL
# ============================================================

def main():

    random.seed(SEMENTE)

    print("\n========== SORTEIO DAS AMOSTRAS ==========\n")

    # --------------------------------------------------------
    # 1. FICHAS ORIGINAIS
    # --------------------------------------------------------

    fichas = carregar_fichas(ARQUIVO_FICHAS)

    total_fichas = len(fichas)
    amostra_fichas = calcular_amostra(total_fichas)

    df_fichas = sortear_registros(
        fichas,
        amostra_fichas,
        "FICHAS_ORIGINAIS",
        ARQUIVO_FICHAS.name
    )

    exportar_amostra(
        df_fichas,
        "amostra_fichas_propostas.csv"
    )

    print("FICHAS ORIGINAIS")
    print(f"População: {total_fichas}")
    print(f"Amostra sorteada: {len(df_fichas)}\n")

    # --------------------------------------------------------
    # 2. RESPOSTAS POSITIVAS DO OLLAMA
    # --------------------------------------------------------

    respostas_por_area = {}

    for area, caminho in ARQUIVOS_OLLAMA.items():

        respostas = carregar_respostas_ollama(caminho)

        respostas_por_area[area] = respostas

    # População total das respostas positivas
    total_respostas = sum(
        len(respostas)
        for respostas in respostas_por_area.values()
    )

    # Calcula uma única amostra para o conjunto das áreas
    tamanho_amostra_total = calcular_amostra(total_respostas)

    print("RESPOSTAS POSITIVAS DO OLLAMA")
    print(f"População total: {total_respostas}")
    print(f"Amostra total: {tamanho_amostra_total}\n")

    # --------------------------------------------------------
    # 3. DISTRIBUIÇÃO PROPORCIONAL ENTRE AS ÁREAS
    # --------------------------------------------------------

    distribuicao = {}

    for area, respostas in respostas_por_area.items():

        proporcao_area = len(respostas) / total_respostas

        distribuicao[area] = (
            tamanho_amostra_total * proporcao_area
        )

    # Arredondamento pelo método dos maiores restos
    quantidades = {
        area: math.floor(valor)
        for area, valor in distribuicao.items()
    }

    restantes = tamanho_amostra_total - sum(quantidades.values())

    areas_ordenadas = sorted(
        distribuicao,
        key=lambda area: distribuicao[area] - quantidades[area],
        reverse=True
    )

    for area in areas_ordenadas[:restantes]:
        quantidades[area] += 1

    # --------------------------------------------------------
    # 4. SORTEIO E EXPORTAÇÃO POR ÁREA
    # --------------------------------------------------------

    for area, respostas in respostas_por_area.items():

        quantidade = quantidades[area]

        df_area = sortear_registros(
            respostas,
            quantidade,
            area,
            ARQUIVOS_OLLAMA[area].name
        )

        nome_saida = f"amostra_ollama_{area.lower()}.csv"

        exportar_amostra(df_area, nome_saida)

        print(f"Área: {area}")
        print(f"População: {len(respostas)}")
        print(f"Amostra sorteada: {len(df_area)}")
        print(f"Arquivo gerado: {nome_saida}\n")

    print("========== SORTEIO CONCLUÍDO ==========")


if __name__ == "__main__":
    main()
