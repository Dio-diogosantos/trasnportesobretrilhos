import heapq
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from io import BytesIO
import requests
from PIL import Image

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

    pontos_parada = []
    for texto_troca in trocas:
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

URL_MAPA_OFICIAL = "https://www.metrocptm.com.br/wp-content/uploads/2025/08/mapa-metropolitano-2025-atualizado-1.jpeg"


@st.cache_data
def carregar_imagem_mapa(url: str):
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    img = Image.open(BytesIO(resp.content))
    return img, img.size  # (largura, altura)


def desenhar_sobre_mapa_oficial(rota: dict, pixels_dict: dict):
    """Desenha o trajeto selecionado diretamente sobre a arte do mapa metropolitano de SP."""
    if not pixels_dict:
        return None

    img, (largura, altura) = carregar_imagem_mapa(URL_MAPA_OFICIAL)

    nos_px = []
    tempo_acum = 0.0

    for p in rota["passos"]:
        tempo_acum += p["tempo_min"]
        if p["etapa"] == "Embarque inicial":
            est = p["estacao"]
            if est in pixels_dict:
                px_x, px_y = pixels_dict[est]
                nos_px.append(
                    {
                        "estacao": est,
                        "linha": p["linha"],
                        "evento": "Origem",
                        "tempo_acum": tempo_acum,
                        "detalhe": p["detalhe"],
                        "x": px_x,
                        "y": px_y,
                    }
                )
        elif p["etapa"] == "Viagem":
            _, dest_trecho = p["estacao"].split(" → ")
            if dest_trecho in pixels_dict:
                px_x, px_y = pixels_dict[dest_trecho]
                nos_px.append(
                    {
                        "estacao": dest_trecho,
                        "linha": p["linha"],
                        "evento": "Parada",
                        "tempo_acum": tempo_acum,
                        "detalhe": p["detalhe"],
                        "x": px_x,
                        "y": px_y,
                    }
                )
        elif p["etapa"] == "Baldeação":
            if nos_px:
                nos_px[-1]["evento"] = "Baldeação"
                nos_px[-1]["detalhe"] = f"Baldeação → {p['linha']}: {p['detalhe']}"
            est_bald = p["estacao"].split(" (")[0].strip()
            if est_bald in pixels_dict:
                px_x, px_y = pixels_dict[est_bald]
                nos_px.append(
                    {
                        "estacao": est_bald,
                        "linha": p["linha"],
                        "evento": "Baldeação_Entrada",
                        "tempo_acum": tempo_acum,
                        "detalhe": p["detalhe"],
                        "x": px_x,
                        "y": px_y,
                    }
                )

    if len(nos_px) < 2:
        return None

    nos_px[-1]["evento"] = "Destino"

    fig = go.Figure()

    # Imagem oficial como plano de fundo
    fig.add_layout_image(
        dict(
            source=img,
            xref="x",
            yref="y",
            x=0,
            y=0,
            sizex=largura,
            sizey=altura,
            sizing="stretch",
            opacity=0.88,
            layer="below",
        )
    )

    # Halo branco de contraste por baixo do traçado para destacar na arte colorida
    fig.add_trace(
        go.Scatter(
            x=[n["x"] for n in nos_px],
            y=[n["y"] for n in nos_px],
            mode="lines",
            line=dict(width=12, color="rgba(255, 255, 255, 0.95)"),
            showlegend=False,
            hoverinfo="skip",
        )
    )

    # Traçado principal colorido por linha
    segmentos = []
    seg_atual = [nos_px[0]]
    for no in nos_px[1:]:
        if no["evento"] == "Baldeação_Entrada":
            segmentos.append(seg_atual)
            seg_atual = [no]
        else:
            seg_atual.append(no)
    segmentos.append(seg_atual)

    linhas_legenda = set()
    for seg in segmentos:
        linha_nome = seg[0]["linha"]
        cor = CORES_LINHAS.get(linha_nome, "#111111")
        mostrar_leg = linha_nome not in linhas_legenda
        linhas_legenda.add(linha_nome)

        fig.add_trace(
            go.Scatter(
                x=[n["x"] for n in seg],
                y=[n["y"] for n in seg],
                mode="lines",
                line=dict(width=6, color=cor),
                name=linha_nome,
                legendgroup=linha_nome,
                showlegend=mostrar_leg,
                hoverinfo="skip",
            )
        )

    # Marcadores das estações
    for no in nos_px:
        if no["evento"] == "Baldeação_Entrada":
            continue
        cor = CORES_LINHAS.get(no["linha"], "#111111")
        eh_destaque = no["evento"] in ("Origem", "Baldeação", "Destino")

        fig.add_trace(
            go.Scatter(
                x=[no["x"]],
                y=[no["y"]],
                mode="markers",
                marker=dict(
                    size=16 if eh_destaque else 8,
                    color="#FFFFFF" if eh_destaque else cor,
                    line=dict(color=cor, width=4 if eh_destaque else 2),
                ),
                showlegend=False,
                hovertemplate=(
                    f"<b>{no['estacao']}</b> ({no['evento']})<br>"
                    f"Linha: {no['linha']}<br>"
                    f"Tempo acumulado: {no['tempo_acum']:.1f} min<br>"
                    f"{no['detalhe']}<extra></extra>"
                ),
            )
        )

    # Enquadra o zoom automaticamente na região do trajeto (com margem de folga)
    xs = [n["x"] for n in nos_px]
    ys = [n["y"] for n in nos_px]
    margem_x = max(180, (max(xs) - min(xs)) * 0.25)
    margem_y = max(180, (max(ys) - min(ys)) * 0.25)

    fig.update_xaxes(
        range=[max(0, min(xs) - margem_x), min(largura, max(xs) + margem_x)],
        showgrid=False,
        zeroline=False,
        visible=False,
    )
    # No eixo Y de imagens, 0 fica no topo e 'altura' na base (eixo invertido)
    fig.update_yaxes(
        range=[min(altura, max(ys) + margem_y), max(0, min(ys) - margem_y)],
        showgrid=False,
        zeroline=False,
        visible=False,
        scaleanchor="x",
        scaleratio=1,
    )

    fig.update_layout(
        height=560,
        margin=dict(l=0, r=0, t=35, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
    )
    return fig


@st.cache_data
def carregar_rede(caminho_excel: str):
    xls = pd.ExcelFile(caminho_excel)
    df_trechos = pd.read_excel(xls, sheet_name="Tempo entre estações")
    df_integ = pd.read_excel(xls, sheet_name="Tempo de integração")
    df_espera = pd.read_excel(xls, sheet_name="Tempo média de espera")

    for df in (df_trechos, df_integ, df_espera):
        for col in df.select_dtypes(include="object").columns:
            df[col] = df[col].astype(str).str.strip()

    mapa_nomes = {"Água Branca (L6)": "Água Branca"}
    df_trechos["Estacao_Origem"] = df_trechos["Estacao_Origem"].replace(mapa_nomes)
    df_trechos["Estacao_Destino"] = df_trechos["Estacao_Destino"].replace(mapa_nomes)
    df_integ["Estacao_Origem"] = df_integ["Estacao_Origem"].replace(mapa_nomes)
    df_integ["Estacao_Destino"] = df_integ["Estacao_Destino"].replace(mapa_nomes)

    coords_dict = {}
    if "Coordenadas" in xls.sheet_names:
        df_coords = pd.read_excel(xls, sheet_name="Coordenadas")
        df_coords["Estacao"] = (
            df_coords["Estacao"].astype(str).str.strip().replace(mapa_nomes)
        )
        for _, r in df_coords.dropna(subset=["Latitude", "Longitude"]).iterrows():
            coords_dict[r["Estacao"]] = (float(r["Latitude"]), float(r["Longitude"]))

    return df_trechos, df_integ, df_espera, coords_dict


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

    espera_linha = dict(zip(df_espera["Linha"], df_espera[col_faixa] / 2.0))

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


def desenhar_diagrama_rota(rota: dict, estacao_origem: str, estacao_destino: str):
    """Desenha um mapa esquemático linear colorido da rota selecionada."""
    passos = rota["passos"]

    nos_plot = []
    tempo_acum = 0.0

    for p in passos:
        tempo_acum += p["tempo_min"]
        if p["etapa"] == "Embarque inicial":
            nos_plot.append(
                {
                    "estacao": p["estacao"],
                    "linha": p["linha"],
                    "evento": "Origem",
                    "tempo_acum": tempo_acum,
                    "detalhe": p["detalhe"],
                }
            )
        elif p["etapa"] == "Viagem":
            _, dest_trecho = p["estacao"].split(" → ")
            nos_plot.append(
                {
                    "estacao": dest_trecho,
                    "linha": p["linha"],
                    "evento": "Parada",
                    "tempo_acum": tempo_acum,
                    "detalhe": p["detalhe"],
                }
            )
        elif p["etapa"] == "Baldeação":
            if nos_plot:
                nos_plot[-1]["evento"] = "Baldeação"
                nos_plot[-1]["detalhe"] = f"Baldeação → {p['linha']}: {p['detalhe']}"
            est_bald = p["estacao"].split(" (")[0].strip()
            nos_plot.append(
                {
                    "estacao": est_bald,
                    "linha": p["linha"],
                    "evento": "Baldeação_Entrada",
                    "tempo_acum": tempo_acum,
                    "detalhe": p["detalhe"],
                }
            )

    if nos_plot:
        nos_plot[-1]["evento"] = "Destino"

    x_atual = 0
    for idx, no in enumerate(nos_plot):
        if idx > 0 and no["evento"] != "Baldeação_Entrada":
            x_atual += 1
        no["x"] = x_atual

    fig = go.Figure()

    segmentos = []
    seg_atual = [nos_plot[0]]
    for no in nos_plot[1:]:
        if no["evento"] == "Baldeação_Entrada":
            segmentos.append(seg_atual)
            seg_atual = [no]
        else:
            seg_atual.append(no)
    segmentos.append(seg_atual)

    linhas_na_legenda = set()
    for seg in segmentos:
        linha_nome = seg[0]["linha"]
        cor = CORES_LINHAS.get(linha_nome, "#555555")
        mostrar_legenda = linha_nome not in linhas_na_legenda
        linhas_na_legenda.add(linha_nome)

        fig.add_trace(
            go.Scatter(
                x=[n["x"] for n in seg],
                y=[0] * len(seg),
                mode="lines",
                line=dict(color=cor, width=8),
                name=linha_nome,
                legendgroup=linha_nome,
                showlegend=mostrar_legenda,
                hoverinfo="skip",
            )
        )

    for no in nos_plot:
        if no["evento"] == "Baldeação_Entrada":
            continue
        cor = CORES_LINHAS.get(no["linha"], "#555555")
        eh_destaque = no["evento"] in ("Origem", "Baldeação", "Destino")

        fig.add_trace(
            go.Scatter(
                x=[no["x"]],
                y=[0],
                mode="markers+text" if eh_destaque else "markers",
                marker=dict(
                    size=16 if eh_destaque else 9,
                    color="#FFFFFF" if eh_destaque else cor,
                    line=dict(color=cor, width=4 if eh_destaque else 2),
                ),
                text=[f"<b>{no['estacao']}</b>"] if eh_destaque else [""],
                textposition="top center",
                textfont=dict(size=12),
                showlegend=False,
                hovertemplate=(
                    f"<b>{no['estacao']}</b> ({no['evento']})<br>"
                    f"Linha: {no['linha']}<br>"
                    f"Tempo acumulado: {no['tempo_acum']:.1f} min<br>"
                    f"{no['detalhe']}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        height=230,
        margin=dict(l=30, r=30, t=40, b=20),
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            range=[-0.8, x_atual + 0.8],
        ),
        yaxis=dict(
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            range=[-0.6, 0.9],
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def desenhar_mapa_geografico(rota: dict, coords_dict: dict):
    """Desenha o traçado real da rota sobre o mapa da Região Metropolitana de SP."""
    if not coords_dict:
        return None

    nos_geo = []
    tempo_acum = 0.0

    for p in rota["passos"]:
        tempo_acum += p["tempo_min"]
        if p["etapa"] == "Embarque inicial":
            est = p["estacao"]
            if est in coords_dict:
                lat, lon = coords_dict[est]
                nos_geo.append(
                    {
                        "estacao": est,
                        "linha": p["linha"],
                        "evento": "Origem",
                        "tempo_acum": tempo_acum,
                        "detalhe": p["detalhe"],
                        "lat": lat,
                        "lon": lon,
                    }
                )
        elif p["etapa"] == "Viagem":
            _, dest_trecho = p["estacao"].split(" → ")
            if dest_trecho in coords_dict:
                lat, lon = coords_dict[dest_trecho]
                nos_geo.append(
                    {
                        "estacao": dest_trecho,
                        "linha": p["linha"],
                        "evento": "Parada",
                        "tempo_acum": tempo_acum,
                        "detalhe": p["detalhe"],
                        "lat": lat,
                        "lon": lon,
                    }
                )
        elif p["etapa"] == "Baldeação":
            if nos_geo:
                nos_geo[-1]["evento"] = "Baldeação"
                nos_geo[-1]["detalhe"] = f"Baldeação → {p['linha']}: {p['detalhe']}"
            est_bald = p["estacao"].split(" (")[0].strip()
            if est_bald in coords_dict:
                lat, lon = coords_dict[est_bald]
                nos_geo.append(
                    {
                        "estacao": est_bald,
                        "linha": p["linha"],
                        "evento": "Baldeação_Entrada",
                        "tempo_acum": tempo_acum,
                        "detalhe": p["detalhe"],
                        "lat": lat,
                        "lon": lon,
                    }
                )

    if len(nos_geo) < 2:
        return None

    nos_geo[-1]["evento"] = "Destino"

    segmentos = []
    seg_atual = [nos_geo[0]]
    for no in nos_geo[1:]:
        if no["evento"] == "Baldeação_Entrada":
            segmentos.append(seg_atual)
            seg_atual = [no]
        else:
            seg_atual.append(no)
    segmentos.append(seg_atual)

    fig = go.Figure()
    linhas_legenda = set()

    for seg in segmentos:
        linha_nome = seg[0]["linha"]
        cor = CORES_LINHAS.get(linha_nome, "#333333")
        mostrar_leg = linha_nome not in linhas_legenda
        linhas_legenda.add(linha_nome)

        fig.add_trace(
            go.Scattermap(
                lat=[n["lat"] for n in seg],
                lon=[n["lon"] for n in seg],
                mode="lines",
                line=dict(width=5, color=cor),
                name=linha_nome,
                legendgroup=linha_nome,
                showlegend=mostrar_leg,
                hoverinfo="skip",
            )
        )

    for no in nos_geo:
        if no["evento"] == "Baldeação_Entrada":
            continue
        cor = CORES_LINHAS.get(no["linha"], "#333333")
        eh_destaque = no["evento"] in ("Origem", "Baldeação", "Destino")

        fig.add_trace(
            go.Scattermap(
                lat=[no["lat"]],
                lon=[no["lon"]],
                mode="markers+text" if eh_destaque else "markers",
                marker=dict(
                    size=14 if eh_destaque else 8,
                    color=cor,
                ),
                text=[no["estacao"]] if eh_destaque else [""],
                textposition="top right",
                showlegend=False,
                hovertemplate=(
                    f"<b>{no['estacao']}</b> ({no['evento']})<br>"
                    f"Linha: {no['linha']}<br>"
                    f"Tempo acumulado: {no['tempo_acum']:.1f} min<br>"
                    f"{no['detalhe']}<extra></extra>"
                ),
            )
        )

    lat_centro = sum(n["lat"] for n in nos_geo) / len(nos_geo)
    lon_centro = sum(n["lon"] for n in nos_geo) / len(nos_geo)

    fig.update_layout(
        map=dict(
            style="open-street-map",
            center=dict(lat=lat_centro, lon=lon_centro),
            zoom=11,
        ),
        height=460,
        margin=dict(l=0, r=0, t=35, b=0),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="left",
            x=0,
        ),
    )
    return fig


def encontrar_melhores_rotas(
    grafo: dict,
    espera_linha: dict,
    origem: str,
    destino: str,
    max_rotas: int = 4,
    criterio: str = "tempo",
):
    if origem == destino:
        return []

    nos_origem = [no for no in grafo if no[0] == origem]
    if not nos_origem:
        return []

    linhas_na_origem = {no[1] for no in nos_origem}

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
        chave_ord = (esp_ini, 0, 0) if criterio == "tempo" else (0, 0, esp_ini)
        heapq.heappush(pq, (chave_ord, esp_ini, 0, 0, [no_ini], passo_ini))

    rotas_validas = []
    assinaturas_vistas = set()
    visitas_no = {}

    while pq and len(rotas_validas) < max_rotas:
        _, tempo_real, qtd_estacoes, qtd_bald, caminho, passos = heapq.heappop(pq)
        atual = caminho[-1]

        if atual[0] == destino:
            if passos[-1]["etapa"] == "Baldeação":
                continue

            seq_linhas = []
            estacoes_troca = []
            for p in passos:
                if not seq_linhas or seq_linhas[-1] != p["linha"]:
                    seq_linhas.append(p["linha"])
                if p["etapa"] == "Baldeação":
                    estacoes_troca.append(p["estacao"])

            assinatura = tuple(seq_linhas)
            if assinatura not in assinaturas_vistas:
                assinaturas_vistas.add(assinatura)
                rotas_validas.append(
                    {
                        "tempo_total": tempo_real,
                        "qtd_estacoes": qtd_estacoes,
                        "linhas": seq_linhas,
                        "qtd_baldeacoes": len(estacoes_troca),
                        "estacoes_troca": estacoes_troca,
                        "passos": passos,
                    }
                )
            continue

        visitas_no[atual] = visitas_no.get(atual, 0) + 1
        if visitas_no[atual] > max_rotas * 10:
            continue

        for prox, peso_tempo, tipo, detalhe in grafo.get(atual, []):
            if prox in caminho:
                continue

            if tipo == "baldeacao":
                if passos[-1]["etapa"] == "Baldeação":
                    continue
                if prox[1] in linhas_na_origem and prox[1] != caminho[0][1]:
                    continue
                linhas_ja_usadas = {no[1] for no in caminho}
                if prox[1] in linhas_ja_usadas:
                    continue

            novo_tempo = tempo_real + peso_tempo
            novas_estacoes = qtd_estacoes + (1 if tipo == "viagem" else 0)
            novas_bald = qtd_bald + (1 if tipo == "baldeacao" else 0)

            novo_passo = {
                "etapa": "Baldeação" if tipo == "baldeacao" else "Viagem",
                "estacao": f"{atual[0]} → {prox[0]}"
                if tipo == "viagem"
                else f"{atual[0]} ({atual[1]} → {prox[1]})",
                "linha": prox[1],
                "tempo_min": peso_tempo,
                "detalhe": detalhe
                if tipo == "baldeacao"
                else f"Deslocamento entre estações ({peso_tempo:.1f} min)",
            }

            chave_ord = (
                (novo_tempo, novas_estacoes, novas_bald)
                if criterio == "tempo"
                else (novas_estacoes, novas_bald, novo_tempo)
            )
            heapq.heappush(
                pq,
                (
                    chave_ord,
                    novo_tempo,
                    novas_estacoes,
                    novas_bald,
                    caminho + [prox],
                    passos + [novo_passo],
                ),
            )

    if criterio == "tempo":
        return sorted(rotas_validas, key=lambda r: (r["tempo_total"], r["qtd_estacoes"]))
    return sorted(
        rotas_validas,
        key=lambda r: (r["qtd_estacoes"], r["qtd_baldeacoes"], r["tempo_total"]),
    )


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
                    "Estações": 0,
                    "Tempo (min)": p["tempo_min"],
                    "Detalhes": p["detalhe"],
                }
            )
        else:
            origem_t, destino_t = p["estacao"].split(" → ")
            if (
                blocos
                and blocos[-1]["Etapa"] == "Trecho de trem"
                and blocos[-1]["Linha"] == p["linha"]
            ):
                ini_atual = blocos[-1]["Local / Trecho"].split(" → ")[0]
                blocos[-1]["Local / Trecho"] = f"{ini_atual} → {destino_t}"
                blocos[-1]["Estações"] += 1
                blocos[-1]["Tempo (min)"] += p["tempo_min"]
                blocos[-1]["Detalhes"] = (
                    f"{blocos[-1]['Estações']} estação(ões) percorrida(s)"
                )
            else:
                blocos.append(
                    {
                        "Etapa": "Trecho de trem",
                        "Local / Trecho": f"{origem_t} → {destino_t}",
                        "Linha": p["linha"],
                        "Estações": 1,
                        "Tempo (min)": p["tempo_min"],
                        "Detalhes": "1 estação percorrida",
                    }
                )
    return pd.DataFrame(blocos)


# --- INTERFACE STREAMLIT ---
st.title("🚇 Roteirizador sobre Trilhos — Região Metropolitana de SP")
st.markdown(
    "Compare trajetos na malha metroferroviária por **menor tempo total de viagem** "
    "ou **menor quantidade de estações percorridas**."
)

df_trechos, df_integ, df_espera, coords_dict = carregar_rede(ARQUIVO_EXCEL)

# Barra lateral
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

# Seleção compartilhada de Origem e Destino
col_orig, col_dest = st.columns(2)
idx_osasco = lista_estacoes.index("Osasco") if "Osasco" in lista_estacoes else 0
idx_luz = (
    lista_estacoes.index("Luz")
    if "Luz" in lista_estacoes
    else min(1, len(lista_estacoes) - 1)
)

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

st.divider()

# Abas de visualização: Tempo (Principal) vs Quantidade de Estações
aba_tempo, aba_estacoes = st.tabs(
    ["⏱️ Menor Tempo de Viagem", "🚉 Menor Quantidade de Estações"]
)

# ==============================================================================
# ABA 1: MENOR TEMPO DE VIAGEM
# ==============================================================================
with aba_tempo:
    st.subheader(
        f"🧭 Trajetos mais rápidos: {estacao_origem} → {estacao_destino} ({faixa_escolhida})"
    )

    rotas_tempo = encontrar_melhores_rotas(
        grafo=grafo,
        espera_linha=espera_linha,
        origem=estacao_origem,
        destino=estacao_destino,
        max_rotas=qtd_alternativas,
        criterio="tempo",
    )

    if not rotas_tempo:
        st.error("Não foi possível encontrar um caminho conectado entre essas estações.")
    else:
        cols_resumo = st.columns(len(rotas_tempo))
        melhor_tempo = rotas_tempo[0]["tempo_total"]

        for idx, rota in enumerate(rotas_tempo):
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

        st.markdown("")
        for idx, rota in enumerate(rotas_tempo):
            titulo_exp = (
                f"Opção {idx + 1} — {rota['tempo_total']:.1f} min | "
                f"{rota['qtd_estacoes']} estações | "
                f"{rota['qtd_baldeacoes']} baldeação(ões) | "
                f"{' → '.join(rota['linhas'])}"
            )
            with st.expander(titulo_exp, expanded=(idx == 0)):
                df_detalhe = resumir_passos_por_trecho(rota["passos"])
                df_detalhe["Tempo (min)"] = df_detalhe["Tempo (min)"].map(
                    lambda x: f"{x:.1f}"
                )
                st.dataframe(
                    df_detalhe[
                        ["Etapa", "Local / Trecho", "Linha", "Estações", "Tempo (min)", "Detalhes"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

                t_espera_tot = sum(
                    p["tempo_min"]
                    for p in rota["passos"]
                    if p["etapa"] == "Embarque inicial"
                )
                t_trem_tot = sum(
                    p["tempo_min"] for p in rota["passos"] if p["etapa"] == "Viagem"
                )
                t_bald_tot = sum(
                    p["tempo_min"] for p in rota["passos"] if p["etapa"] == "Baldeação"
                )
                st.caption(
                    f"Composição: **{t_trem_tot:.1f} min** nos trens | "
                    f"**{t_espera_tot:.1f} min** espera inicial | "
                    f"**{t_bald_tot:.1f} min** baldeações | "
                    f"**{rota['qtd_estacoes']}** estações percorridas."
                )

        st.divider()
        st.markdown("### 🗺️ Traçado da Rota Selecionada")
        opcoes_nomes = [
            f"Opção {i + 1} ({r['tempo_total']:.1f} min — {' → '.join(nome_curto_linha(l) for l in r['linhas'])})"
            for i, r in enumerate(rotas_tempo)
        ]
        escolha_tracado = st.selectbox(
            "Selecione a opção para visualizar o diagrama e o mapa:",
            options=range(len(rotas_tempo)),
            format_func=lambda idx: opcoes_nomes[idx],
            key="select_tracado_tempo",
        )

        rota_selecionada = rotas_tempo[escolha_tracado]

        st.plotly_chart(
            desenhar_diagrama_rota(rota_selecionada, estacao_origem, estacao_destino),
            use_container_width=True,
            key="diagrama_tempo",
        )

        fig_mapa = desenhar_mapa_geografico(rota_selecionada, coords_dict)
        if fig_mapa is not None:
            st.plotly_chart(
                fig_mapa,
                use_container_width=True,
                key="mapa_tempo",
            )
# ==============================================================================
# ABA 2: MENOR QUANTIDADE DE ESTAÇÕES (SALTOS / NÓS NO GRAFO)
# ==============================================================================
with aba_estacoes:
    st.subheader(
        f"🚉 Trajetos com menos estações: {estacao_origem} → {estacao_destino}"
    )
    st.caption(
        "Ordenado pela menor quantidade de estações percorridas (saltos no grafo), "
        "usando o menor número de baldeações como critério de desempate."
    )

    rotas_estacoes = encontrar_melhores_rotas(
        grafo=grafo,
        espera_linha=espera_linha,
        origem=estacao_origem,
        destino=estacao_destino,
        max_rotas=qtd_alternativas,
        criterio="estacoes",
    )

    if not rotas_estacoes:
        st.error("Não foi possível encontrar um caminho conectado entre essas estações.")
    else:
        cols_est = st.columns(len(rotas_estacoes))
        menor_qtd_est = rotas_estacoes[0]["qtd_estacoes"]

        for idx, rota in enumerate(rotas_estacoes):
            diff_est = rota["qtd_estacoes"] - menor_qtd_est
            delta_est_txt = (
                "Menos estações"
                if idx == 0 and diff_est == 0
                else ("Mesma qtd." if diff_est == 0 else f"+{diff_est} estação(ões)")
            )
            with cols_est[idx]:
                st.metric(
                    label=f"Opção {idx + 1} ({rota['qtd_baldeacoes']} baldeação(ões))",
                    value=f"{rota['qtd_estacoes']} estações",
                    delta=delta_est_txt,
                    delta_color="normal" if diff_est == 0 else "inverse",
                )
                st.caption(f"Tempo estimado: **{rota['tempo_total']:.1f} min**")
                trajeto_html = formatar_trajeto_colorido(rota, estacao_destino)
                st.markdown(
                    f"<div style='font-size: 0.9rem; line-height: 1.5; margin-top: -4px;'>{trajeto_html}</div>",
                    unsafe_allow_html=True,
                )

        st.markdown("")
        for idx, rota in enumerate(rotas_estacoes):
            titulo_exp_est = (
                f"Opção {idx + 1} — {rota['qtd_estacoes']} estações | "
                f"{rota['qtd_baldeacoes']} baldeação(ões) | "
                f"Tempo est.: {rota['tempo_total']:.1f} min | "
                f"{' → '.join(rota['linhas'])}"
            )
            with st.expander(titulo_exp_est, expanded=(idx == 0)):
                df_det_est = resumir_passos_por_trecho(rota["passos"])
                df_det_est["Tempo (min)"] = df_det_est["Tempo (min)"].map(
                    lambda x: f"{x:.1f}"
                )
                st.dataframe(
                    df_det_est[
                        ["Etapa", "Local / Trecho", "Linha", "Estações", "Tempo (min)", "Detalhes"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

        st.divider()
        st.markdown("### 🗺️ Traçado da Rota Selecionada")
        opcoes_nomes_est = [
            f"Opção {i + 1} ({r['qtd_estacoes']} estações — {' → '.join(nome_curto_linha(l) for l in r['linhas'])})"
            for i, r in enumerate(rotas_estacoes)
        ]
        escolha_tracado_est = st.selectbox(
            "Selecione a opção para visualizar o diagrama e o mapa:",
            options=range(len(rotas_estacoes)),
            format_func=lambda idx: opcoes_nomes_est[idx],
            key="select_tracado_estacoes",
        )

        rota_sel_est = rotas_estacoes[escolha_tracado_est]

        st.plotly_chart(
            desenhar_diagrama_rota(rota_sel_est, estacao_origem, estacao_destino),
            use_container_width=True,
            key="diagrama_estacoes",
        )

        fig_mapa_est = desenhar_mapa_geografico(rota_sel_est, coords_dict)
        if fig_mapa_est is not None:
            st.plotly_chart(
                fig_mapa_est,
                use_container_width=True,
                key="mapa_estacoes",
            )
