import heapq
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Roteirizador Trilhos SP",
    page_icon="🚇",
    layout="wide",
)

ARQUIVO_EXCEL = "Trasnporte sobre trilhos.xlsx"

CORES_LINHAS = {
    "Linha 1 - Azul": "#0455A1",
    "Linha 2 - Verde": "#007E5E",
    "Linha 3 - Vermelha": "#EE372F",
    "Linha 4 - Amarela": "#D4A000",
    "Linha 5 - Lilás": "#9B3894",
    "Linha 6 - Laranja": "#F58220",
    "Linha 7 - Rubi": "#CA016B",
    "Linha 7 - Rubi (Extensão Jundiaí)": "#CA016B",
    "Linha 8 - Diamante": "#7F8C8D",
    "Linha 8 - Diamante (Extensão Amador Bueno)": "#7F8C8D",
    "Linha 9 - Esmeralda": "#01A9A7",
    "Linha 10 - Turquesa": "#049FC3",
    "Linha 11 - Coral": "#F68368",
    "Linha 12 - Safira": "#133C8D",
    "Linha 13 - Jade": "#00B352",
    "Linha 13 - Jade (Expresso Aeroporto)": "#00B352",
    "Linha 15 - Prata": "#707B7C",
    "Linha 17 - Ouro": "#B7950B",
}


def nome_curto_linha(nome_completo: str) -> str:
    """Converte 'Linha 8 - Diamante' em '8', extensões em '8 (Ext.)' e Expresso em '13 (Expresso)'."""
    parte_num = nome_completo.split(" - ")[0].replace("Linha ", "").strip()
    if "Extensão" in nome_completo:
        return f"{parte_num} (Ext.)"
    if "Expresso" in nome_completo:
        return f"{parte_num} (Expresso)"
    return parte_num

def formatar_trajeto_colorido(rota: dict, estacao_destino: str) -> str:
    """Gera HTML colorido no formato: '8 - Barra Funda → 3 - Sé → 1 - Portuguesa-Tietê'."""
    linhas = rota["linhas"]
    trocas = rota["estacoes_troca"]

    # Cada etapa de linha termina na estação de baldeação correspondente ou no destino final
    pontos_parada = []
    for texto_troca in trocas:
        # Extrai apenas o nome da estação antes do parêntese '(Linha X -> Linha Y)'
        nome_estacao = texto_troca.split(" (")[0].strip()
        pontos_parada.append(nome_estacao)
    pontos_parada.append(estacao_destino)

    segmentos_html = []
    for linha_nome, estacao_fim in zip(linhas, pontos_parada):
        cor = CORES_LINHAS.get(linha_nome, "#333333")
        num_curto = nome_curto_linha(linha_nome)
        segmentos_html.append(
            f"<span style='color: {cor}; font-weight: 700;'>{num_curto} - {estacao_fim}</span>"
        )

    return " <span style='color: #888888;'>→</span> ".join(segmentos_html)


@st.cache_data
def carregar_rede(caminho_excel: str):
    df_trechos = pd.read_excel(caminho_excel, sheet_name="Tempo entre estações")
    df_integ = pd.read_excel(caminho_excel, sheet_name="Tempo de integração")
    df_espera = pd.read_excel(caminho_excel, sheet_name="Tempo média de espera")

    for df in (df_trechos, df_integ, df_espera):
        for col in df.select_dtypes(include="object").columns:
            df[col] = df[col].astype(str).str.strip()

    # Normaliza Água Branca (L6) para conectar com a integração da Linha 7
    mapa_nomes = {"Água Branca (L6)": "Água Branca"}
    df_trechos["Estacao_Origem"] = df_trechos["Estacao_Origem"].replace(mapa_nomes)
    df_trechos["Estacao_Destino"] = df_trechos["Estacao_Destino"].replace(mapa_nomes)
    df_integ["Estacao_Origem"] = df_integ["Estacao_Origem"].replace(mapa_nomes)
    df_integ["Estacao_Destino"] = df_integ["Estacao_Destino"].replace(mapa_nomes)

    return df_trechos, df_integ, df_espera


def construir_grafo(
    df_trechos,
    df_integ,
    df_espera,
    col_faixa: str,
    linhas_ativas: list,
    espera_expresso_planejada: float | None = None,
):
    df_t = df_trechos[df_trechos["Linha"].isin(linhas_ativas)].copy()
    df_i = df_integ[
        df_integ["Linha_Origem"].isin(linhas_ativas)
        & df_integ["Linha_Destino"].isin(linhas_ativas)
    ].copy()

    # Tempo médio de espera = metade do intervalo (headway / 2)
    espera_linha = dict(zip(df_espera["Linha"], df_espera[col_faixa] / 2.0))

    # Se o modo planejado estiver ativo, ajusta a espera do Expresso Aeroporto
    if (
        espera_expresso_planejada is not None
        and "Linha 13 - Jade (Expresso Aeroporto)" in espera_linha
    ):
        espera_linha["Linha 13 - Jade (Expresso Aeroporto)"] = espera_expresso_planejada

    grafo = {}
    estacoes_set = set()

    for _, row in df_t.iterrows():
        u = (row["Estacao_Origem"], row["Linha"])
        v = (row["Estacao_Destino"], row["Linha"])
        tempo_viagem = float(row["Tempo_Min"])

        estacoes_set.add(row["Estacao_Origem"])
        estacoes_set.add(row["Estacao_Destino"])

        grafo.setdefault(u, []).append((v, tempo_viagem, "viagem", ""))
        grafo.setdefault(v, []).append((u, tempo_viagem, "viagem", ""))

    for _, row in df_i.iterrows():
        u = (row["Estacao_Origem"], row["Linha_Origem"])
        v = (row["Estacao_Destino"], row["Linha_Destino"])
        caminhada = float(row["Tempo_Caminhada_Min"])
        obs = str(row["Tipo_Integracao"])

        # Só cria aresta de baldeação se ambas as estações existirem no grafo ativo
        if u in grafo and v in grafo:
            espera_v = espera_linha.get(row["Linha_Destino"], 0.0)
            espera_u = espera_linha.get(row["Linha_Origem"], 0.0)

            grafo[u].append(
                (
                    v,
                    caminhada + espera_v,
                    "baldeacao",
                    f"{obs} (caminhada {caminhada:.1f} min + espera {espera_v:.1f} min)",
                )
            )
            grafo[v].append(
                (
                    u,
                    caminhada + espera_u,
                    "baldeacao",
                    f"{obs} (caminhada {caminhada:.1f} min + espera {espera_u:.1f} min)",
                )
            )

    return grafo, sorted(estacoes_set), espera_linha


def encontrar_melhores_rotas(
    grafo: dict,
    espera_linha: dict,
    origem: str,
    destino: str,
    max_rotas: int = 5,
    penalidade_baldeacao: float = 0.0,
):
    if origem == destino:
        return []

    nos_origem = [no for no in grafo if no[0] == origem]
    if not nos_origem:
        return []

    # Fila de prioridade: (custo_ordenacao, tempo_real, caminho_nos, passos)
    pq = []
    for no_ini in nos_origem:
        esp_ini = espera_linha.get(no_ini[1], 0.0)
        passo_ini = [
            {
                "etapa": "Embarque inicial",
                "estacao": no_ini[0],
                "linha": no_ini[1],
                "tempo_min": esp_ini,
                "detalhe": f"Espera média na plataforma ({esp_ini:.1f} min)",
            }
        ]
        heapq.heappush(pq, (esp_ini, esp_ini, [no_ini], passo_ini))

    rotas_validas = []
    assinaturas_vistas = set()
    visitas_no = {}

    while pq and len(rotas_validas) < max_rotas:
        custo_ord, tempo_real, caminho, passos = heapq.heappop(pq)
        atual = caminho[-1]

        # Chegou na estação de destino
        if atual[0] == destino:
            # Descarta rotas cuja última ação foi baldear dentro do próprio destino
            if passos[-1]["etapa"] == "Baldeação":
                continue

            # Assinatura pela sequência de linhas + estações de transferência
            seq_linhas = []
            estacoes_troca = []
            for p in passos:
                if not seq_linhas or seq_linhas[-1] != p["linha"]:
                    seq_linhas.append(p["linha"])
                if p["etapa"] == "Baldeação":
                    estacoes_troca.append(p["estacao"])

            assinatura = (tuple(seq_linhas), tuple(estacoes_troca))
            if assinatura not in assinaturas_vistas:
                assinaturas_vistas.add(assinatura)
                rotas_validas.append(
                    {
                        "tempo_total": tempo_real,
                        "linhas": seq_linhas,
                        "qtd_baldeacoes": len(estacoes_troca),
                        "estacoes_troca": estacoes_troca,
                        "passos": passos,
                    }
                )
            continue

        visitas_no[atual] = visitas_no.get(atual, 0) + 1
        if visitas_no[atual] > max_rotas * 6:
            continue

        for prox, peso_tempo, tipo, detalhe in grafo.get(atual, []):
            if prox in caminho:
                continue

            # Evita duas baldeações seguidas sem viajar de trem entre elas
            if tipo == "baldeacao" and passos[-1]["etapa"] == "Baldeação":
                continue

            penalidade = penalidade_baldeacao if tipo == "baldeacao" else 0.0
            novo_passo = {
                "etapa": "Baldeação" if tipo == "baldeacao" else "Viagem",
                "estacao": f"{atual[0]} → {prox[0]}" if tipo == "viagem" else f"{atual[0]} ({atual[1]} → {prox[1]})",
                "linha": prox[1],
                "tempo_min": peso_tempo,
                "detalhe": detalhe if tipo == "baldeacao" else f"Deslocamento entre estações ({peso_tempo:.1f} min)",
            }

            heapq.heappush(
                pq,
                (
                    custo_ord + peso_tempo + penalidade,
                    tempo_real + peso_tempo,
                    caminho + [prox],
                    passos + [novo_passo],
                ),
            )

    return sorted(rotas_validas, key=lambda r: r["tempo_total"])


def resumir_passos_por_trecho(passos: list):
    """Agrupa estações consecutivas na mesma linha para exibição limpa."""
    blocos = []
    for p in passos:
        if p["etapa"] in ("Embarque inicial", "Baldeação"):
            blocos.append(
                {
                    "Etapa": p["etapa"],
                    "Local / Trecho": p["estacao"],
                    "Linha": p["linha"],
                    "Paradas": 0,
                    "Tempo (min)": p["tempo_min"],
                    "Detalhes": p["detalhe"],
                }
            )
        else:  # Viagem
            origem_t, destino_t = p["estacao"].split(" → ")
            if blocos and blocos[-1]["Etapa"] == "Trecho de trem" and blocos[-1]["Linha"] == p["linha"]:
                ini_atual = blocos[-1]["Local / Trecho"].split(" → ")[0]
                blocos[-1]["Local / Trecho"] = f"{ini_atual} → {destino_t}"
                blocos[-1]["Paradas"] += 1
                blocos[-1]["Tempo (min)"] += p["tempo_min"]
                blocos[-1]["Detalhes"] = f"{blocos[-1]['Paradas']} estação(ões) percorrida(s)"
            else:
                blocos.append(
                    {
                        "Etapa": "Trecho de trem",
                        "Local / Trecho": f"{origem_t} → {destino_t}",
                        "Linha": p["linha"],
                        "Paradas": 1,
                        "Tempo (min)": p["tempo_min"],
                        "Detalhes": "1 estação percorrida",
                    }
                )
    return pd.DataFrame(blocos)


# --- INTERFACE STREAMLIT ---
st.title("🚇 Roteirizador sobre Trilhos — Região Metropolitana de SP")
st.markdown(
    "Calcule e compare os trajetos mais rápidos entre estações considerando "
    "**deslocamento entre estações**, **caminhada nas baldeações** e **tempo médio de espera na plataforma**."
)

df_trechos, df_integ, df_espera = carregar_rede(ARQUIVO_EXCEL)

# Barra lateral: Cenário Operacional e Linhas Ativas
with st.sidebar:
    st.header("⚙️ Parâmetros da Viagem")

    faixas_opcoes = {
        "Pico Manhã (Dias Úteis)": "Pico_Manha_Min",
        "Vale / Entre-Pico (Dias Úteis)": "Vale_Dia_Util_Min",
        "Pico Tarde (Dias Úteis)": "Pico_Tarde_Min",
        "Finais de Semana / Feriados": "Fim_de_Semana_Min",
    }
    faixa_escolhida = st.selectbox(
        "Faixa horária:",
        options=list(faixas_opcoes.keys()),
        index=0,
    )
    col_faixa = faixas_opcoes[faixa_escolhida]

    st.divider()
    modo_expresso = st.radio(
        "Expresso Aeroporto (Linha 13):",
        options=[
            "Viagem planejada (horário marcado)",
            "Chegada aleatória (média de 30 min)",
        ],
        index=0,
        help="No modo planejado, considera que você sincroniza sua chegada na plataforma próximo ao horário de partida do expresso.",
    )

    if modo_expresso == "Viagem planejada (horário marcado)":
        espera_expresso_val = st.number_input(
            "Margem de espera na plataforma (min):",
            min_value=1.0,
            max_value=30.0,
            value=6.0,
            step=1.0,
        )
    else:
        espera_expresso_val = None

    st.divider()
    qtd_alternativas = st.slider(
        "Número de opções de trajeto:",
        min_value=1,
        max_value=6,
        value=4,
    )

    incluir_expansoes = st.checkbox(
        "Incluir Linhas 6-Laranja e 17-Ouro",
        value=True,
    )

    todas_linhas = sorted(df_trechos["Linha"].unique())
    if not incluir_expansoes:
        linhas_ativas = [
            l for l in todas_linhas if l not in ("Linha 6 - Laranja", "Linha 17 - Ouro")
        ]
    else:
        linhas_ativas = todas_linhas

grafo, lista_estacoes, espera_linha = construir_grafo(
    df_trechos,
    df_integ,
    df_espera,
    col_faixa,
    linhas_ativas,
    espera_expresso_planejada=espera_expresso_val,
)

# Seleção de Origem e Destino
col_orig, col_dest = st.columns(2)
idx_osasco = lista_estacoes.index("Osasco") if "Osasco" in lista_estacoes else 0
idx_luz = lista_estacoes.index("Luz") if "Luz" in lista_estacoes else min(1, len(lista_estacoes) - 1)

with col_orig:
    estacao_origem = st.selectbox(
        "Estação de embarque (Origem):",
        options=lista_estacoes,
        index=idx_osasco,
    )

with col_dest:
    estacao_destino = st.selectbox(
        "Estação de desembarque (Destino):",
        options=lista_estacoes,
        index=idx_luz,
    )

if estacao_origem == estacao_destino:
    st.warning("Selecione estações diferentes para origem e destino.")
    st.stop()

rotas = encontrar_melhores_rotas(
    grafo=grafo,
    espera_linha=espera_linha,
    origem=estacao_origem,
    destino=estacao_destino,
    max_rotas=qtd_alternativas,
)

if not rotas:
    st.error("Não foi possível encontrar um caminho conectado entre essas estações com as linhas ativas.")
    st.stop()

st.divider()
st.subheader(f"🧭 Opções de Trajeto: {estacao_origem} → {estacao_destino} ({faixa_escolhida})")

# Cartões comparativos das rotas encontradas
cols_resumo = st.columns(len(rotas))
melhor_tempo = rotas[0]["tempo_total"]

for idx, rota in enumerate(rotas):
    diff = rota["tempo_total"] - melhor_tempo
    delta_txt = "Mais rápido" if idx == 0 else f"+{diff:.1f} min"
    with cols_resumo[idx]:
        st.metric(
            label=f"Opção {idx + 1} ({rota['qtd_baldeacoes']} baldeação(ões))",
            value=f"{rota['tempo_total']:.1f} min",
            delta=delta_txt,
            delta_color="normal" if idx == 0 else "inverse",
        )
        trajeto_html = formatar_trajeto_colorido(rota, estacao_destino)
        st.markdown(
            f"<div style='font-size: 0.9rem; line-height: 1.5; margin-top: -8px;'>{trajeto_html}</div>",
            unsafe_allow_html=True,
        )

# Detalhamento passo a passo de cada opção
for idx, rota in enumerate(rotas):
    titulo_exp = (
        f"Opção {idx + 1} — {rota['tempo_total']:.1f} min | "
        f"{rota['qtd_baldeacoes']} baldeação(ões) | "
        f"{' → '.join(rota['linhas'])}"
    )
    with st.expander(titulo_exp, expanded=(idx == 0)):
        df_detalhe = resumir_passos_por_trecho(rota["passos"])
        df_detalhe["Tempo (min)"] = df_detalhe["Tempo (min)"].map(lambda x: f"{x:.1f}")
        st.dataframe(
            df_detalhe[["Etapa", "Local / Trecho", "Linha", "Tempo (min)", "Detalhes"]],
            use_container_width=True,
            hide_index=True,
        )

        # Métricas internas da rota (Espera vs. Caminhada vs. Trem)
        t_espera_tot = sum(
            p["tempo_min"] for p in rota["passos"] if p["etapa"] == "Embarque inicial"
        )
        t_trem_tot = sum(
            p["tempo_min"] for p in rota["passos"] if p["etapa"] == "Viagem"
        )
        t_bald_tot = sum(
            p["tempo_min"] for p in rota["passos"] if p["etapa"] == "Baldeação"
        )
        st.caption(
            f"Composição do tempo: **{t_trem_tot:.1f} min** dentro dos trens | "
            f"**{t_espera_tot:.1f} min** de espera inicial | "
            f"**{t_bald_tot:.1f} min** em baldeações (caminhada + espera do próximo trem)."
        )
