#!/usr/bin/env python3
"""
Baixa dados de Estatísticas do Pix no Portal de Dados Abertos do BCB.

Exemplos:
  python3 pix_bcb_mensal.py --mes 2024-05
  python3 pix_bcb_mensal.py --mes anterior --formato json
  python3 pix_bcb_mensal.py --mes 2024-05 --recursos transacoes fraudes
  python3 pix_bcb_mensal.py --indicadores-api --inicio 2020-11 --fim anterior
"""

from __future__ import annotations

import argparse
import calendar
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


BASE_URL = "https://olinda.bcb.gov.br/olinda/servico/Pix_DadosAbertos/versao/v1/odata"
INICIO_API_PIX = "2020-11"
RECURSOS_PADRAO = ["transacoes", "municipios", "fraudes", "chaves", "usuarios_dict"]
FORMA_INICIACAO_DESCRICAO = {
    "APDN": "Pix por aproximação com QR Code dinâmico",
    "APES": "Pix por aproximação com QR Code estático",
    "AUTO": "Pix Automático",
    "DICT": "Pix iniciado por chave Pix",
    "INIC": "Pix iniciado com todas as informações do recebedor",
    "MANU": "Pix iniciado por inserção manual dos dados",
    "QRDN": "Pix iniciado por QR Code dinâmico",
    "QRES": "Pix iniciado por QR Code estático",
    "Nao disponivel": "Não disponível na base",
}
NATUREZA_DESCRICAO = {
    "P2P": "Pessoa física para pessoa física",
    "P2B": "Pessoa física para pessoa jurídica",
    "P2G": "Pessoa física para governo",
    "B2P": "Pessoa jurídica para pessoa física",
    "B2B": "Pessoa jurídica para pessoa jurídica",
    "B2G": "Pessoa jurídica para governo",
    "G2P": "Governo para pessoa física",
    "G2B": "Governo para pessoa jurídica",
    "G2G": "Governo para governo",
    "Nao disponivel": "Não disponível na base",
}


@dataclass(frozen=True)
class RecursoPix:
    nome: str
    endpoint: str
    parametros: dict[str, str]
    campo_mes: str
    valor_mes: str


def mes_anterior(hoje: Optional[date] = None) -> str:
    hoje = hoje or date.today()
    ano = hoje.year
    mes = hoje.month - 1
    if mes == 0:
        ano -= 1
        mes = 12
    return f"{ano:04d}-{mes:02d}"


def parse_mes(valor: str) -> tuple[str, str, str]:
    if valor == "anterior":
        valor = mes_anterior()

    try:
        ano_s, mes_s = valor.split("-", 1)
        ano = int(ano_s)
        mes = int(mes_s)
        if not 1 <= mes <= 12:
            raise ValueError
    except ValueError:
        raise SystemExit("Use mês no formato AAAA-MM, por exemplo: 2024-05")

    yyyymm = f"{ano:04d}{mes:02d}"
    primeiro_dia = f"{ano:04d}-{mes:02d}-01"
    ultimo_dia = f"{ano:04d}-{mes:02d}-{calendar.monthrange(ano, mes)[1]:02d}"
    return yyyymm, primeiro_dia, ultimo_dia


def iterar_meses(inicio: str, fim: str) -> Iterable[tuple[str, str, str]]:
    inicio_yyyymm, _, _ = parse_mes(inicio)
    fim_yyyymm, _, _ = parse_mes(fim)
    ano = int(inicio_yyyymm[:4])
    mes = int(inicio_yyyymm[4:])
    fim_int = int(fim_yyyymm)

    while int(f"{ano:04d}{mes:02d}") <= fim_int:
        yield parse_mes(f"{ano:04d}-{mes:02d}")
        mes += 1
        if mes == 13:
            mes = 1
            ano += 1


def recursos_disponiveis(yyyymm: str, primeiro_dia: str, ultimo_dia: str) -> dict[str, RecursoPix]:
    return {
        "transacoes": RecursoPix(
            nome="transacoes",
            endpoint="EstatisticasTransacoesPix(Database=@Database)",
            parametros={"@Database": f"'{yyyymm}'"},
            campo_mes="AnoMes",
            valor_mes=yyyymm,
        ),
        "municipios": RecursoPix(
            nome="municipios",
            endpoint="TransacoesPixPorMunicipio(DataBase=@DataBase)",
            parametros={"@DataBase": f"'{yyyymm}'"},
            campo_mes="AnoMes",
            valor_mes=yyyymm,
        ),
        "fraudes": RecursoPix(
            nome="fraudes",
            endpoint="EstatisticasFraudesPix(Database=@Database)",
            parametros={"@Database": f"'{yyyymm}'"},
            campo_mes="AnoMes",
            valor_mes=yyyymm,
        ),
        "chaves": RecursoPix(
            nome="chaves",
            endpoint="ChavesPix(Data=@Data)",
            parametros={"@Data": f"'{primeiro_dia}'"},
            campo_mes="Data",
            valor_mes=ultimo_dia,
        ),
        "usuarios_dict": RecursoPix(
            nome="usuarios_dict",
            endpoint="PixUsuariosCadastradosDICT",
            parametros={},
            campo_mes="DataGraficosPix",
            valor_mes=ultimo_dia,
        ),
    }


def montar_url(recurso: RecursoPix) -> str:
    filtro = f"{recurso.campo_mes} eq {recurso.valor_mes}"
    parametros = {
        **recurso.parametros,
        "$filter": filtro,
        "$format": "json",
    }
    query = urlencode(parametros, quote_via=quote)
    return f"{BASE_URL}/{recurso.endpoint}?{query}"


def baixar_payload(url: str) -> dict[str, Any]:
    req = Request(url, headers={"User-Agent": "pix-bcb-api/1.0"})
    try:
        with urlopen(req, timeout=180) as resposta:
            return json.load(resposta)
    except HTTPError as erro:
        detalhe = erro.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {erro.code}: {detalhe}") from erro
    except URLError as erro:
        raise RuntimeError(f"Falha de rede: {erro}") from erro


def baixar_json(url: str) -> list[dict[str, Any]]:
    payload = baixar_payload(url)
    return payload.get("value", [])


def salvar_csv(caminho: Path, linhas: list[dict[str, Any]]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if not linhas:
        caminho.write_text("", encoding="utf-8")
        return

    campos: list[str] = []
    for linha in linhas:
        for campo in linha.keys():
            if campo not in campos:
                campos.append(campo)

    with caminho.open("w", newline="", encoding="utf-8") as arquivo:
        writer = csv.DictWriter(arquivo, fieldnames=campos)
        writer.writeheader()
        writer.writerows(linhas)


def salvar_json(caminho: Path, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def salvar_dados(caminho_base: Path, formato: str, linhas: list[dict[str, Any]]) -> Path:
    destino = caminho_base.with_suffix(f".{formato}")
    if formato == "csv":
        salvar_csv(destino, linhas)
    else:
        salvar_json(destino, linhas)
    return destino


def baixar_recurso(nome: str, yyyymm: str, primeiro_dia: str, ultimo_dia: str) -> list[dict[str, Any]]:
    disponiveis = recursos_disponiveis(yyyymm, primeiro_dia, ultimo_dia)
    if nome not in disponiveis:
        validos = ", ".join(disponiveis)
        raise SystemExit(f"Recurso inválido: {nome}. Use um destes: {validos}")
    return baixar_json(montar_url(disponiveis[nome]))


def numero(valor: Any) -> float:
    if valor is None:
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    try:
        return float(str(valor).replace(",", "."))
    except ValueError:
        return 0.0


def descrever_codigo(codigo: Any, mapa: dict[str, str]) -> str:
    if codigo is None:
        return "Não informado"
    return mapa.get(str(codigo), str(codigo))


def adicionar_grupo(
    destino: dict[tuple[Any, ...], dict[str, Any]],
    chave: tuple[Any, ...],
    dimensoes: dict[str, Any],
    valores: dict[str, float],
) -> None:
    if chave not in destino:
        destino[chave] = {**dimensoes, **{campo: 0.0 for campo in valores}}
    for campo, valor in valores.items():
        destino[chave][campo] += valor


def valores_ordenados(grupos: dict[tuple[Any, ...], dict[str, Any]]) -> list[dict[str, Any]]:
    return [grupos[chave] for chave in sorted(grupos)]


def gerar_indicadores_api(
    dados_por_mes: dict[str, dict[str, list[dict[str, Any]]]]
) -> dict[str, list[dict[str, Any]]]:
    transacoes_mensais: dict[tuple[Any, ...], dict[str, Any]] = {}
    natureza: dict[tuple[Any, ...], dict[str, Any]] = {}
    forma_iniciacao: dict[tuple[Any, ...], dict[str, Any]] = {}
    idade_pagador: dict[tuple[Any, ...], dict[str, Any]] = {}
    idade_recebedor: dict[tuple[Any, ...], dict[str, Any]] = {}
    regiao_pagador: dict[tuple[Any, ...], dict[str, Any]] = {}
    regiao_recebedor: dict[tuple[Any, ...], dict[str, Any]] = {}
    finalidade: dict[tuple[Any, ...], dict[str, Any]] = {}
    chaves_tipo: dict[tuple[Any, ...], dict[str, Any]] = {}
    chaves_natureza: dict[tuple[Any, ...], dict[str, Any]] = {}
    chaves_segmento: dict[tuple[Any, ...], dict[str, Any]] = {}
    participantes: dict[tuple[Any, ...], dict[str, Any]] = {}
    participantes_segmento: dict[tuple[Any, ...], dict[str, Any]] = {}

    usuarios_dict: list[dict[str, Any]] = []
    fraudes: list[dict[str, Any]] = []

    for yyyymm in sorted(dados_por_mes):
        dados = dados_por_mes[yyyymm]

        for linha in dados.get("transacoes", []):
            valores = {
                "valor": numero(linha.get("VALOR")),
                "quantidade": numero(linha.get("QUANTIDADE")),
            }
            adicionar_grupo(
                transacoes_mensais,
                (yyyymm,),
                {"AnoMes": int(yyyymm)},
                valores,
            )
            adicionar_grupo(
                natureza,
                (yyyymm, linha.get("NATUREZA")),
                {
                    "AnoMes": int(yyyymm),
                    "NATUREZA": linha.get("NATUREZA"),
                    "NaturezaDescricao": descrever_codigo(linha.get("NATUREZA"), NATUREZA_DESCRICAO),
                },
                valores,
            )
            adicionar_grupo(
                forma_iniciacao,
                (yyyymm, linha.get("FORMAINICIACAO")),
                {
                    "AnoMes": int(yyyymm),
                    "FORMAINICIACAO": linha.get("FORMAINICIACAO"),
                    "FormaIniciacaoDescricao": descrever_codigo(
                        linha.get("FORMAINICIACAO"),
                        FORMA_INICIACAO_DESCRICAO,
                    ),
                },
                valores,
            )
            adicionar_grupo(
                idade_pagador,
                (yyyymm, linha.get("PAG_IDADE")),
                {"AnoMes": int(yyyymm), "PAG_IDADE": linha.get("PAG_IDADE")},
                valores,
            )
            adicionar_grupo(
                idade_recebedor,
                (yyyymm, linha.get("REC_IDADE")),
                {"AnoMes": int(yyyymm), "REC_IDADE": linha.get("REC_IDADE")},
                valores,
            )
            adicionar_grupo(
                regiao_pagador,
                (yyyymm, linha.get("PAG_REGIAO")),
                {"AnoMes": int(yyyymm), "PAG_REGIAO": linha.get("PAG_REGIAO")},
                valores,
            )
            adicionar_grupo(
                regiao_recebedor,
                (yyyymm, linha.get("REC_REGIAO")),
                {"AnoMes": int(yyyymm), "REC_REGIAO": linha.get("REC_REGIAO")},
                valores,
            )
            adicionar_grupo(
                finalidade,
                (yyyymm, linha.get("FINALIDADE")),
                {"AnoMes": int(yyyymm), "FINALIDADE": linha.get("FINALIDADE")},
                valores,
            )

        ispbs = set()
        segmentos_por_ispb: dict[str, str] = {}
        for linha in dados.get("chaves", []):
            data_ref = linha.get("Data")
            qtd = numero(linha.get("qtdChaves"))
            adicionar_grupo(
                chaves_tipo,
                (yyyymm, linha.get("TipoChave")),
                {"AnoMes": int(yyyymm), "Data": data_ref, "TipoChave": linha.get("TipoChave")},
                {"qtdChaves": qtd},
            )
            adicionar_grupo(
                chaves_natureza,
                (yyyymm, linha.get("NaturezaUsuario")),
                {"AnoMes": int(yyyymm), "Data": data_ref, "NaturezaUsuario": linha.get("NaturezaUsuario")},
                {"qtdChaves": qtd},
            )
            adicionar_grupo(
                chaves_segmento,
                (yyyymm, linha.get("Segmento")),
                {"AnoMes": int(yyyymm), "Data": data_ref, "Segmento": linha.get("Segmento")},
                {"qtdChaves": qtd},
            )
            ispb = str(linha.get("ISPB", "")).strip()
            if ispb:
                ispbs.add(ispb)
                segmentos_por_ispb[ispb] = linha.get("Segmento")

        adicionar_grupo(
            participantes,
            (yyyymm,),
            {"AnoMes": int(yyyymm)},
            {"participantes_com_chaves": float(len(ispbs))},
        )
        for segmento in set(segmentos_por_ispb.values()):
            total = sum(1 for valor in segmentos_por_ispb.values() if valor == segmento)
            adicionar_grupo(
                participantes_segmento,
                (yyyymm, segmento),
                {"AnoMes": int(yyyymm), "Segmento": segmento},
                {"participantes_com_chaves": float(total)},
            )

        usuarios_dict.extend(dados.get("usuarios_dict", []))
        fraudes.extend(dados.get("fraudes", []))

    return {
        "transacoes_mensais": valores_ordenados(transacoes_mensais),
        "transacoes_por_natureza": valores_ordenados(natureza),
        "transacoes_por_forma_iniciacao": valores_ordenados(forma_iniciacao),
        "transacoes_por_idade_pagador": valores_ordenados(idade_pagador),
        "transacoes_por_idade_recebedor": valores_ordenados(idade_recebedor),
        "transacoes_por_regiao_pagador": valores_ordenados(regiao_pagador),
        "transacoes_por_regiao_recebedor": valores_ordenados(regiao_recebedor),
        "transacoes_por_finalidade": valores_ordenados(finalidade),
        "chaves_por_tipo": valores_ordenados(chaves_tipo),
        "chaves_por_natureza": valores_ordenados(chaves_natureza),
        "chaves_por_segmento": valores_ordenados(chaves_segmento),
        "usuarios_cadastrados_dict": sorted(usuarios_dict, key=lambda item: item.get("DataGraficosPix", "")),
        "participantes_com_chaves": valores_ordenados(participantes),
        "participantes_com_chaves_por_segmento": valores_ordenados(participantes_segmento),
        "fraudes_med": sorted(fraudes, key=lambda item: item.get("AnoMes", 0)),
    }


def salvar_recursos_mensais(args: argparse.Namespace) -> None:
    if not args.mes:
        raise SystemExit("Use --mes no formato AAAA-MM ou informe --indicadores-api.")

    yyyymm, primeiro_dia, ultimo_dia = parse_mes(args.mes)
    saida = Path(args.saida) / yyyymm

    for nome in args.recursos:
        print(f"Baixando {nome}...")
        linhas = baixar_recurso(nome, yyyymm, primeiro_dia, ultimo_dia)
        destino = salvar_dados(saida / f"{nome}_{yyyymm}", args.formato, linhas)
        print(f"  {len(linhas)} linhas -> {destino}")


def salvar_indicadores_api(args: argparse.Namespace) -> None:
    inicio = args.inicio or INICIO_API_PIX
    fim = args.fim or "anterior"
    recursos = args.recursos
    saida = Path(args.saida) / "indicadores_api"
    dados_por_mes: dict[str, dict[str, list[dict[str, Any]]]] = {}

    for yyyymm, primeiro_dia, ultimo_dia in iterar_meses(inicio, fim):
        dados_por_mes[yyyymm] = {}
        print(f"Baixando dados da API para {yyyymm}...")
        for recurso in recursos:
            linhas = baixar_recurso(recurso, yyyymm, primeiro_dia, ultimo_dia)
            dados_por_mes[yyyymm][recurso] = linhas
            destino = salvar_dados(saida / "brutos" / yyyymm / f"{recurso}_{yyyymm}", args.formato, linhas)
            print(f"  {recurso}: {len(linhas)} linhas -> {destino}")

    indicadores = gerar_indicadores_api(dados_por_mes)
    for nome, linhas in indicadores.items():
        destino = salvar_dados(saida / "indicadores" / nome, args.formato, linhas)
        print(f"Indicador {nome}: {len(linhas)} linhas -> {destino}")

    metadados = {
        "fonte": "API OData Pix_DadosAbertos",
        "inicio": inicio,
        "fim": mes_anterior() if fim == "anterior" else fim,
        "recursos": recursos,
        "observacoes": [
            "Os indicadores são calculados somente com os recursos da API OData aberta.",
            "A página Pix em números usa alguns dados não presentes nos recursos OData atuais, como valores fora do SPI e recorde diário.",
            "Participantes por segmento são derivados dos ISPBs presentes em ChavesPix; não equivalem necessariamente à tabela oficial de participantes da página.",
        ],
    }
    salvar_json(saida / "metadados_indicadores_api.json", metadados)


def main() -> int:
    parser = argparse.ArgumentParser(description="Baixa dados do Pix no BCB.")
    parser.add_argument("--mes", help="Mês de referência: AAAA-MM ou 'anterior'.")
    parser.add_argument("--inicio", help="Mês inicial para --indicadores-api. Padrão: 2020-11.")
    parser.add_argument("--fim", help="Mês final para --indicadores-api. Padrão: anterior.")
    parser.add_argument(
        "--recursos",
        nargs="+",
        default=RECURSOS_PADRAO,
        help="Recursos: transacoes, municipios, fraudes, chaves, usuarios_dict.",
    )
    parser.add_argument("--saida", default="dados_pix", help="Pasta onde os arquivos serão salvos.")
    parser.add_argument("--formato", choices=["csv", "json"], default="csv")
    parser.add_argument(
        "--indicadores-api",
        action="store_true",
        help="Baixa o histórico da API aberta e gera indicadores agregados.",
    )
    args = parser.parse_args()

    if not args.mes and not args.indicadores_api:
        raise SystemExit("Informe --mes AAAA-MM, --mes anterior ou --indicadores-api.")

    if args.mes:
        salvar_recursos_mensais(args)

    if args.indicadores_api:
        salvar_indicadores_api(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
