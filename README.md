# Coleta de dados do Pix no Banco Central

Um simples script em Python para baixar dados públicos do Pix pela API OData do Portal de Dados Abertos do Banco Central do Brasil e gerar indicadores agregados.

Fonte oficial: https://dadosabertos.bcb.gov.br/dataset/pix

## Arquivo principal

- `pix_bcb_mensal.py`: baixa os dados do Pix e gera indicadores.

## Requisitos

O script usa apenas bibliotecas padrão do Python. Não é necessário instalar pacotes externos.

```bash
python3
```

## Recursos da API

O script trabalha com estes recursos OData:

- `transacoes`: estatísticas de transações Pix.
- `municipios`: transações Pix por município.
- `fraudes`: estatísticas de fraude no Pix via MED.
- `chaves`: estoque de chaves Pix por participante.
- `usuarios_dict`: usuários cadastrados no DICT.

## Coleta mensal

Baixar todos os recursos de um mês específico:

```bash
python3 pix_bcb_mensal.py --mes 2024-05
```

Baixar o mês anterior:

```bash
python3 pix_bcb_mensal.py --mes anterior
```

Escolher a pasta de saída:

```bash
python3 pix_bcb_mensal.py --mes 2024-05 --saida dados_pix
```

Salvar em JSON em vez de CSV:

```bash
python3 pix_bcb_mensal.py --mes 2024-05 --formato json
```

Baixar apenas alguns recursos:

```bash
python3 pix_bcb_mensal.py --mes 2024-05 --recursos transacoes fraudes
```

Estrutura de saída:

```text
dados_pix/
  202405/
    transacoes_202405.csv
    municipios_202405.csv
    fraudes_202405.csv
    chaves_202405.csv
    usuarios_dict_202405.csv
```

## Indicadores pela API

Para baixar o histórico da API aberta e gerar indicadores agregados:

```bash
python3 pix_bcb_mensal.py --indicadores-api
```

Por padrão, esse modo baixa de `2020-11` até o mês anterior à data de execução.

Definir período:

```bash
python3 pix_bcb_mensal.py --indicadores-api --inicio 2020-11 --fim 2026-05
```

Escolher pasta de saída:

```bash
python3 pix_bcb_mensal.py --indicadores-api --inicio 2020-11 --fim anterior --saida dados_pix
```

Salvar em JSON:

```bash
python3 pix_bcb_mensal.py --indicadores-api --inicio 2020-11 --fim 2026-05 --formato json
```

Esse modo salva os dados brutos baixados da API e os indicadores calculados.

Exemplo de estrutura:

```text
dados_pix/
  indicadores_api/
    brutos/
      202405/
        transacoes_202405.csv
        municipios_202405.csv
        fraudes_202405.csv
        chaves_202405.csv
        usuarios_dict_202405.csv
    indicadores/
      transacoes_mensais.csv
      transacoes_por_natureza.csv
      transacoes_por_forma_iniciacao.csv
      transacoes_por_idade_pagador.csv
      transacoes_por_idade_recebedor.csv
      transacoes_por_regiao_pagador.csv
      transacoes_por_regiao_recebedor.csv
      transacoes_por_finalidade.csv
      chaves_por_tipo.csv
      chaves_por_natureza.csv
      chaves_por_segmento.csv
      usuarios_cadastrados_dict.csv
      participantes_com_chaves.csv
      participantes_com_chaves_por_segmento.csv
      fraudes_med.csv
    metadados_indicadores_api.json
```

### Campos `valor` e `quantidade`

Nos indicadores de transações, como `transacoes_mensais.csv`, `transacoes_por_natureza.csv`, `transacoes_por_forma_iniciacao.csv`, `transacoes_por_idade_pagador.csv`, `transacoes_por_regiao_pagador.csv` e `transacoes_por_finalidade.csv`, o script agrega dois campos principais:

| Campo | Significado |
|---|---|
| `valor` | Soma do campo `VALOR` da API. Representa o volume financeiro das transações Pix em reais. |
| `quantidade` | Soma do campo `QUANTIDADE` da API. Representa o número de transações Pix. |

Exemplo: em `transacoes_por_forma_iniciacao.csv`, uma linha com `AnoMes = 202405` e `FORMAINICIACAO = DICT` mostra o valor total e a quantidade total de transações Pix iniciadas por chave Pix em maio de 2024.

Nos indicadores de chaves, como `chaves_por_tipo.csv`, `chaves_por_natureza.csv` e `chaves_por_segmento.csv`, o campo agregado é `qtdChaves`, que representa o estoque de chaves Pix no último dia do mês.

### Descrição dos códigos

Alguns campos da API usam códigos. O script mantém o código original e adiciona uma coluna descritiva nos indicadores agregados.

No arquivo `transacoes_por_forma_iniciacao.csv`:

| Código | Descrição |
|---|---|
| `APDN` | Pix por aproximação com QR Code dinâmico |
| `APES` | Pix por aproximação com QR Code estático |
| `AUTO` | Pix Automático |
| `DICT` | Pix iniciado por chave Pix |
| `INIC` | Pix iniciado com todas as informações do recebedor |
| `MANU` | Pix iniciado por inserção manual dos dados |
| `QRDN` | Pix iniciado por QR Code dinâmico |
| `QRES` | Pix iniciado por QR Code estático |
| `Nao disponivel` | Não disponível na base |

Esse arquivo inclui a coluna `FormaIniciacaoDescricao`.

Observação sobre Pix por aproximação: conforme orientação do Banco Central, `APDN` e `APES` são variações de Pix por aproximação. `APDN` é usado quando o pagamento é iniciado por aproximação a partir de informações geradas para um QR Code dinâmico; `APES` é usado quando o pagamento é iniciado por aproximação a partir de informações geradas para um QR Code estático. Portanto, para calcular a categoria conceitual `Pix por aproximação` pela API, some `APDN + APES`.

Observação sobre a comparação com o CSV exportado do site do BC: nas séries de quantidade da página `Pix em números`, os valores aparecem em milhares de transações. Nos meses testados, a coluna `Pix por aproximação` do CSV do site bateu com `APDN / 1.000`, sem somar `APES`. Para reproduzir exatamente o CSV exportado do site, use essa regra; para calcular a categoria oficial pela API, use `APDN + APES`.

No arquivo `transacoes_por_natureza.csv`, a coluna `NaturezaDescricao` traduz códigos como `P2P`, `P2B`, `B2B` e similares.

## Relação com a página Pix em números

O script não consulta mais a página `Pix em números` nem os endpoints do site do BC.

Os indicadores são calculados a partir da API OData aberta. Isso permite recuperar histórico anterior a 2024 quando o recurso da API possui esses dados.

Alguns indicadores exibidos na página do BC não têm equivalente direto nos recursos OData atuais:

- valores ou quantidades fora do SPI;
- recorde diário de transações;
- usuários que já fizeram Pix;
- contas cadastradas no DICT;
- classificação oficial de participantes.

Quando há uma aproximação possível pela API, o script gera um indicador derivado. Por exemplo, `participantes_com_chaves` conta ISPBs presentes no recurso `ChavesPix`; isso não deve ser tratado como a tabela oficial de participantes da página.

## Agendamento

No macOS ou Linux, é possível agendar com `cron`.

Exemplo: rodar todo dia 5, às 9h, puxando o mês anterior:

```bash
0 9 5 * * /usr/bin/python3 /caminho/para/pix_bcb_mensal.py --mes anterior --saida /caminho/para/dados_pix
```

Exemplo: atualizar os indicadores da API todo dia 5, às 10h:

```bash
0 10 5 * * /usr/bin/python3 /caminho/para/pix_bcb_mensal.py --indicadores-api --inicio 2020-11 --fim anterior --saida /caminho/para/dados_pix
```

Para editar o cron:

```bash
crontab -e
```

## Exemplos completos

Rodar dentro da pasta do projeto:

```bash
cd /Users/bruno/Documents/99_Dev/gh/api-bacen
python3 pix_bcb_mensal.py --mes anterior --saida dados_pix
```

Baixar maio de 2024 em JSON:

```bash
cd /Users/bruno/Documents/99_Dev/gh/api-bacen
python3 pix_bcb_mensal.py --mes 2024-05 --formato json --saida dados_pix
```

Gerar indicadores com histórico completo da API:

```bash
cd /Users/bruno/Documents/99_Dev/gh/api-bacen
python3 pix_bcb_mensal.py --indicadores-api --inicio 2020-11 --fim anterior --saida dados_pix
```
