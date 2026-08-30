# nassau — CLI do Portal do Aluno UNINASSAU

CLI para acessar o Portal do Aluno (`https://aluno.uninassau.edu.br/`) reusando
a sessão já logada no seu navegador. Saída **JSON por padrão** (pipeável a `jq`);
use `--table` para leitura humana.

## Por que reusar cookies

O portal é uma app **OutSystems** atrás de **Akamai** (bloqueia `curl` puro com
403) e o login é **federado SAML → Microsoft ADFS**. Em vez de automatizar esse
fluxo, a CLI reaproveita os cookies de uma sessão que você já abriu no
navegador. Todo request é feito com impersonação TLS/HTTP2 do Chrome (via
`curl_cffi`), necessária para passar pelo Akamai.

## Instalação

```bash
uv tool install --python 3.12 --editable .
```

> `--python 3.12` é necessário porque o `rookiepy` (extração de cookies) só
> publica wheels até cp312.

## Uso

```bash
# 1) faça login em https://aluno.uninassau.edu.br/ no seu Chromium
# 2) importe a sessão:
nassau login --browser chromium

# 3) confirme:
nassau whoami

# alternativa manual (cole o header Cookie do DevTools):
nassau login --cookie-header -   # depois cole e Ctrl-D
```

Multi-conta: `nassau accounts list`, `nassau accounts use <nome>`,
flag global `--account`, ou `NASSAUCLI_COOKIE="a=b; c=d"` no ambiente.

### Comandos de área

Cada um busca a tela real do portal (GET) e extrai o conteúdo em JSON:

`home`, `perfil`, `grade`, `horario`, `financeiro`, `biblioteca`, `renovacao`,
`disciplinas`, `atividades`, `duvidas`, `dados-financeiros`, `preferencias`,
`bibvirtual`, `dispensa`, `edicao-matricula`, `valores`, `segunda-chamada`,
`negociacao`, `certificados`.

`negociacao` traz a negociação de débitos (responsável financeiro, total em
aberto, valor a negociar). `certificados` traz diplomas e certificados já
emitidos ("Nenhum documento disponível no momento" é resposta normal quando
não há nada emitido ainda).

`valores` e `segunda-chamada` descobrem sozinhos os parâmetros do aluno
(curso/período/coligada) lendo a home — nada fica hardcoded; use
`--curso-edicao`/`--periodo`/`--coligada` para sobrescrever se precisar.

`bibvirtual` redireciona para um middleware externo (SSO); a CLI reporta o
host de destino em vez de tentar extrair conteúdo de terceiro.

`financeiro` traz as DUAS abas do portal no mesmo JSON — `tables[0]` é
"A pagar", `tables[1]` é "Pagos" (histórico); a troca de aba no portal é só
CSS/JS, o servidor já manda as duas tabelas prontas. Para o código PIX
copia-e-cola de uma cobrança, ver `nassau pagamentos` abaixo.

Portal antigo, sob `/portalaluno/` (outro módulo OutSystems, com seus
próprios ids): `nassau legado home|relatorios|aquisicoes|recomendacao|reserva|cadastro`.

### `nassau notas`

Não existe tela dedicada de notas no portal (testado: o router de telas
`LinkFromCoexistence?Page=` só aceita `SEGUNDACHAMADA`). As notas vêm dos
cards de disciplina da própria home — por isso só existe o que o card mostra
(avaliação e média da turma; **não há frequência em nenhuma tela mapeada**).

```bash
nassau notas --table
nassau notas --disciplina "banco de dados"   # filtro tolerante a acento/caixa

nassau notas --periodos                      # períodos na timeline da home
nassau notas --periodo 2025.2 --table        # troca a timeline antes de listar
```

Por padrão só o período "atual" da sessão é lido. `--periodo` troca a
timeline de períodos da home (`wtDivTimeLine`, o carrossel "2025.2 2026.1
2026.2 ...") antes de listar — os mesmos cards que já alimentam `notas`, só
que de outro semestre.

### `nassau pagamentos` — PIX de uma cobrança

```bash
nassau pagamentos listar --table              # cobranças "A pagar", numeradas
nassau pagamentos pix 1 --confirmar           # código PIX copia-e-cola
```

Clicar em "PIX" dispara, no servidor, a geração de uma cobrança PIX real
(mesmo botão do navegador) — por isso é tratado como ação **MUTANTE**: sem
`--confirmar`, erro e nada é disparado, no mesmo padrão de `nassau menu abrir`.

### `nassau documentos` — declarações e histórico

`/portalaluno/Relatorios.aspx` ("Declarações e históricos" no menu) gera PDFs
por postback. A CLI resolve o alvo pelo **texto do link**, nunca por id — os
ids do OutSystems mudam a cada deploy.

```bash
nassau documentos listar --table          # o que está disponível agora
nassau documentos baixar historico --saida ./documentos
nassau documentos baixar --tudo --saida ./documentos --pausa 0.8
```

Slugs: `historico`, `vinculo`, `regularidade`, `ingresso-ead`, `vinculo-ead`,
`vinculo-ead-polo`, `aprovacao-ead`, `carga-horaria`, `responsavel-financeiro`.
Também aceita o texto exato do link em vez do slug.

> **Contas sem vínculo com o portal legado**: `documentos`/`legado` dependem
> do app `/portalaluno/*`, que fica fora do alcance do SSO automático pra
> contas sem vínculo com esse sistema mais antigo (visto numa matrícula
> 2026.2) — o erro reportado é `AuthExpiredError`, igual ao de sessão vencida,
> mas re-logar no navegador não resolve. Ver docstring de
> `nassaucli/documentos.py`.

Comprovante de renovação por período (`/Aluno/ComprovanteRenovacao.aspx`,
diferente de `documentos baixar`/`menu abrir` porque deixa escolher o período
em vez de pegar cego o que já vier selecionado):

```bash
nassau documentos comprovante-periodos          # períodos com comprovante disponível
nassau documentos comprovante --periodo 20262 --saida ./documentos
nassau documentos comprovante --saida ./documentos   # sem --periodo: o mais recente
```

### `nassau estagios` — portal de estágios

Módulo próprio (`/Estagios/`), fora de `/Aluno/`, alcançável até agora só por
`nassau menu abrir "Portal de estágios"`:

```bash
nassau estagios listar --table       # lista de processos (vazia é normal, não é erro)
nassau estagios materiais --table    # guia / modelos de documentos / FAQ disponíveis agora
nassau estagios guia --saida ./estagios   # tenta baixar "Baixe o guia de estágio!"
```

`estagios guia` é um caso testado e documentado de FALHA HONESTA: o postback
do link é um `__doPostBack` de verdade, mas devolve a mesma página sem
arquivo — confirmado até no navegador de verdade (o clique real dispara
`POST /Estagios/Estagios.aspx` e nenhum download chega). O comando relata o
erro em vez de fingir sucesso. "Modelos de documentos" fica de fora de
propósito: o GET devolveu mais de 36 MB e estourou timeout na sondagem.

### `nassau notificacoes` — sino da home + tela dedicada

```bash
nassau notificacoes listar --table   # tela dedicada (vazia é normal, não é erro)
nassau notificacoes sino             # abre o popup do sino da home
```

O sino (`nassau notificacoes sino`) precisa de um transporte diferente do
resto do projeto: replica o envelope AJAX do `OsAjax` do navegador
(`postback.osajax`), não um `submit` de formulário comum — foi assim que uma
varredura de rede com um Chrome real corrigiu um negativo antigo (ver seção
abaixo). Dentro do popup há o link "Todas as notificações", que leva à tela
dedicada (`notificacoes listar`), uma tela GET comum.

### `nassau materiais` — contadores por turma

```bash
nassau materiais --table   # recados/materiais/Sway/Forms de cada turma matriculada
```

Chama `serapi.azurewebsites.net`, um host à parte descoberto na mesma
varredura — a CLI raspa a URL, o token e o corpo do POST direto do `<script>`
que `MeuCursoHome.aspx` já embute (o token muda a cada render; nada é montado
à mão). Zero em todos os campos é resultado normal.

### `nassau menu` — itens só acessíveis por postback

Meus documentos, Certificados e diplomas, Comprovante de Renovação, Portal de
estágios/Formando, Acompanhar Chamados — e as ações que MUDAM algo de verdade
no portal (Mudança de Curso/Turma/Turno, Transferências, Abrir Chamado), que
só disparam com `--confirmar`:

```bash
nassau menu listar --table
nassau menu abrir "Meus documentos" --saida ./menu
nassau menu abrir "Abrir Chamado" --confirmar   # sem --confirmar: erro, nada é disparado
```

Notificações NÃO está mais aqui: é um widget AJAX puro do OutSystems que não
navega com um `submit` de formulário comum — precisa do transporte OsAjax
próprio (`nassau notificacoes sino`, ver acima). A busca global
(ElasticSearch) continua sem candidato: responde ao transporte OsAjax, mas a
página não tem campo de termo nenhum; use `nassau raw post` se precisar
sondar algo assim de novo.

### Raw (sempre disponível)

```bash
nassau raw get /IdPRouter/SelectCourse.aspx
nassau raw get /alguma/pagina --host aluno.sereduc.com
nassau raw post /caminho --data '{"x":1}'
nassau raw screenservice PortalAcademico/Bloco/GetNotas --input '{"periodo":"2025.1"}'
```

## AVA — Sala de aula virtual (Ser Connect)

A sala de aula virtual (`serconnect.sereducacional.com`) é acessada pelo mesmo
SSO (sem senha). O grupo `ava` lista o conteúdo e **baixa as aulas/materiais**.

```bash
nassau ava login                 # autentica e mostra a disciplina atual
nassau ava whoami --table        # identidade no Ser Connect (alias, matrícula, e-mail)
nassau ava unidades --table      # lista as unidades
nassau ava conteudo              # arquivos/vídeos/webaulas (ao vivo e gravadas, link do Teams) da disciplina
nassau ava conteudo --unidade <uuid>   # vídeos + SCORM de uma unidade
nassau ava progresso | professores | tutoriais
nassau ava weblinks <uuid>       # resolve uma folha WEBLINK/LTI (uuid de `ava conteudo`)
nassau ava desempenho --table    # notas por atividade (AV1/AV2/AOL...) e pendências, via AVA
nassau ava progresso-geral --table   # progresso + professor de CADA disciplina, sem trocar
nassau ava calendario --de 2026-08-01 --ate 2026-09-30    # padrão: mês corrente
nassau ava avaliacoes --de 2026-08-01 --ate 2026-09-30    # provas/AOL (calendar/assessments)
nassau ava sofia                 # link do plano de estudos Sofia (LTI)
nassau ava mural --table         # avisos/recados do professor na disciplina atual
nassau ava forum --table         # tópicos do fórum (discussão entre alunos)
nassau ava forum --unidade <uuid>   # fórum de uma unidade específica
nassau ava forum <uuid>          # um tópico + todas as respostas (aninhadas)
nassau ava raw /units/<uuid>     # GET cru na API de conteúdo

# baixar (vídeos em MP4 + arquivos/ebooks + aulas SCORM interativas)
nassau ava baixar --unidade <uuid> --saida ./aulas
nassau ava baixar --tudo --tipo todos --quality max --saida ./aulas
#   --tipo video|arquivo|scorm|todos   --quality max|1080p|720p|480p|360p|240p
```

`calendario` traz só marcadores por dia (`{date, events, count}`); os eventos
de verdade (prova, aula ao vivo, início/fim de disciplina) vêm de
`avaliacoes` e, via `ava raw`, de `/calendar/bookings`/`/calendar/academic`/
`/calendar/terms` — cada um limitado a faixas de ~1 mês pelo servidor.

Organiza em `./aulas/<disciplina>/<unidade>/…` (arquivos da disciplina em
`_material/`) e **pula o que já foi baixado**. Vídeos vêm do player
Sambatech/Spalla resolvidos para MP4 assinado; arquivos vêm de URLs S3
assinadas. Se algum vídeo usar HLS, cai para `ffmpeg` (se instalado).

SCORM (`unit["scorm"]`, aulas interativas tipo Articulate/iSpring) é
**espelhado** para `<unidade>/<nome do scorm>/` — é um pacote de site estático
(HTML/CSS/JS/fontes/mídia), não um arquivo único, então não há
`imsmanifest.xml` acessível pra listar tudo de uma vez: a CLI baixa os pontos
de entrada conhecidos e segue toda referência relativa encontrada até esgotar.
Abra `abrir.html` dentro da pasta no navegador para rodar offline (já vem
reapontado pro mirror local, com o shim de tracking do SCORM em modo no-op).

"Webaulas" — gravações de aula ao vivo (`content_type == "PAGES"`) — também são
baixadas junto com `--tipo video`/`todos`, em `<disciplina>/_webaulas/` (ou
`<unidade>/` quando ligadas a uma unidade específica). É uma página com um
link no corpo; quando aponta pra uma gravação Spalla, baixa normal como
videoaula; quando é só o convite da reunião (Teams/Zoom, sem gravação ainda),
a CLI reporta `"link externo, baixe manualmente: <url>"` em vez de tentar
baixar algo que não existe.

### Todas as disciplinas do semestre

O AVA só expõe **uma** disciplina por vez (a que a sessão considera "atual").
Não há endpoint de listagem na API do AVA — a lista real vive no portal
(`/Aluno/MeuCursoHome.aspx`), e a troca é feita ali por um postback no botão
"Sala de Aula Virtual" de cada disciplina.

```bash
nassau ava disciplinas --table   # lista as disciplinas matriculadas no semestre
nassau ava trocar "Banco de Dados"   # troca a disciplina "atual" do AVA
#   (a troca só dura dentro do mesmo processo — ver nota abaixo)

# baixa TODAS as disciplinas, trocando a atual a cada uma
nassau ava baixar --todas-disciplinas --saida ./aulas
nassau ava baixar --todas-disciplinas --disciplina "Redes" --disciplina "Banco"
#   --disciplina NOME é repetível e filtra por nome (senão, baixa todas)
```

Disciplinas cuja "DATA DE INÍCIO" ainda não chegou aparecem na lista mas não
têm sala aberta ainda; `--todas-disciplinas` reporta essa disciplina como
`"status": "erro"` no resumo (isolado — as demais continuam normalmente).

`--pausa` (padrão 0.8s) controla o intervalo entre trocas de disciplina e
entre páginas da listagem — mantém o ritmo educado pedido nas Notas abaixo.

> A seleção de disciplina não é persistida pelo servidor entre chamadas: ela
> só sobrevive enquanto o mesmo processo do `nassau` estiver rodando. Por
> isso `ava trocar` sozinho é útil para depuração, mas `ava baixar
> --todas-disciplinas` é quem realmente aproveita a troca (troca e baixa na
> mesma execução).

## O que foi sondado e NÃO existe

Quatro rodadas de varredura ao vivo (as duas últimas com um Chrome real via
playwright, capturando toda a rede) confirmaram que os itens abaixo **não têm
fonte de dados** no portal — não vale a pena pedir de novo sem uma mudança
visível no site:

- **Frequência/faltas**: nenhuma tela ou API tem esse dado (nem AVA, nem
  postback do card de disciplina na home).
- **Busca global (ElasticSearch)**: responde ao transporte OsAjax, mas a
  página não tem campo de termo nenhum nem query string que funcione.
- **Agenda/compromissos**: vem inteira do Outlook (widget "Compromissos"
  aponta pra `outlook.office.com`), não é dado do portal.
- API de conteúdo do AVA (Ser Connect): já mapeada por completo — ver
  docstring de `nassaucli/ava.py`. Fora de `/api/resources/student/content/*`,
  o SPA só chama `/api/resources/auth/me` (`nassau ava whoami`); outras rotas
  sem o prefixo `student/content` existem mas devolvem `403
  CANNOT_ACCESS_CONTENT` (outro papel).
- **Nenhuma tela de `aluno.uninassau.edu.br` tem API JSON própria**, exceto
  `serapi.azurewebsites.net` (`nassau materiais`) — o resto do tráfego que uma
  página dispara é só telemetria (Analytics, Clicky, mPulse, Akamai). A 4ª
  rodada abriu num Chrome real as 13 telas de `SCREENS` que faltavam
  (`TelaRenovacao`, `DuvidasFrequentes`, `MeusDados` com steps,
  `DispensaDeDisciplinasAluno`, `edicaomatricula`, `ConsultaValordeDisciplina`,
  segunda chamada, e as 5 telas do portal legado) e confirmou o mesmo: nada de
  novo, nem nas abas internas de `LinkTelaPagamentos`/`SobreOCurso`.
- **Rotas `/profile`, `/notifications`, `/settings`, `/home/your-studies` do
  SPA do AVA**: não existem no front (404 client-side, React Router).

O **sino de notificações** SAIU desta lista: estava documentado errado (o
widget testado antes não era o sino de verdade) — ver `nassau notificacoes`
acima. `/my-performance` e o **mural de avisos** (`/discipline/notifications`)
também saíram: a 4ª rodada baixou os chunks JS reais do Next.js (não só o SDK
de feature flags, capturado sem querer nas rodadas anteriores) e achou as
duas chamadas — ver `nassau ava desempenho` e `nassau ava mural`.

`/discipline/progress` e `/discipline/teachers` já eram só o que pareciam
(nenhuma rota nova sobrou pra achar), mas cavar mais fundo em `discipline()`
achou um bug: as **webaulas** (aula ao vivo e gravações, link do Teams)
ficavam num array `weblessonsContent` que `ava conteudo` nunca lia. Corrigido
— agora aparecem com `type: "WEBLESSONS"` e os campos `url`/`start_date`/
`status`/`recording`. Cavando `/disciplines/owned` de novo (achado junto com
o mural), ficou claro que cada item vem com o `progress` DAQUELA disciplina,
não só da atual — ver `nassau ava progresso-geral`.

Pedindo pra cavar mais em `calendario`/`weblinks`: **`calendario` não tinha
nada** (os dropdowns de evento só mostram o que `calendar_events()` já traz).
Mas `weblinks()` estava **quebrado desde sempre** — o path antigo
(`GET /weblinks/`, sem uuid) sempre devolvia `NOT_FOUND`, e nenhuma sondagem
anterior tinha uma folha `WEBLINK` real pra flagrar isso. Corrigido pro path
de verdade, achado lendo o dispatcher de clique do SPA: `GET /weblinks/{uuid}`,
o uuid da própria folha (mesma família de `file()`/`page()`) — `nassau ava
weblinks <uuid>` agora exige o argumento. De quebra, `LTI` (mesmo tratamento
de `WEBLINK` no app) passou a aparecer em `ava conteudo`.

## Notas

- API interna não documentada (screenservices OutSystems) — pode mudar sem
  aviso. Use com parcimônia, sem loops de scraping agressivo.
- A descriptografia de cookies no Linux depende da keyring do desktop; se ela
  estiver bloqueada, use `--cookie-header -`.
- Sessão expira → a CLI detecta e pede novo `login`.
- Ids de widget do OutSystems (`wt59$...`, `wt100$wt21$wtMenu$...`) mudam a
  cada deploy — por isso `documentos`/`menu` nunca hardcodam um id: resolvem
  o alvo pelo texto do link no HTML lido na hora. Se um rótulo mudar no
  portal, `nassau documentos listar` mostra `"disponivel": false`.

## Desenvolvimento

```bash
uv pip install -e '.[dev]'
uvx ruff check nassaucli tests
uvx --with-editable . pytest -q tests/
```

Os testes rodam offline sobre fixtures HTML reais capturadas do portal
(`tests/fixtures/`, já sanitizadas de dados pessoais) — não fazem request.
