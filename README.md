# Meme Piloto 3.3.3 • Railway + PhoneGrid • 19h de Brasília

**V3.3.3 • Legenda com quebras de linha e emojis** — Use `ENTRADA_LEGENDA=CAMPO` para preencher a legenda em uma única operação pelo Android. A preparação testa a conexão antes de abrir o vídeo. Se o processo inicial falhar ao iniciar, o programa pode testar o executor do UI Automator. Após o primeiro envio ao campo, a automação confere o texto completo antes e depois do visto, sem repetir a escrita. Consulte [COLAR-LEGENDA.txt](COLAR-LEGENDA.txt).

**Atualização da V3.2.9 ou da série V3.3** — Mantenha `MODO=pausa` e `AUTORIZAR=NAO` durante a troca. Substitua `main.py`, `instagram.py`, `visao.py`, `colar.py` e `colar.jar` juntos. Na V3.2.9 envie também `Dockerfile` e `legenda-reel.txt`. Preserve qualquer legenda personalizada. A compatibilidade depende do Android do PhoneGrid e do campo do Instagram.

**Texto** — Com `COLAR_LEGENDA=EXATA`, a referência fica fora da legenda. Se ativar a publicação avulsa futuramente, revise a fila manualmente após o envio. `COM_REFERENCIA` acrescenta o identificador público para conferência automática. `NAO` mantém o teclado simples da V3.2.9 e o limite de 300 caracteres. Na prévia com capa primeiro, se a variável estiver ausente, o programa reconhece `@legenda-reel.txt`, várias linhas e texto fora de ASCII em `LEGENDA_REEL` e usa EXATA. Uma publicação real exige a escolha explícita da colagem.

**Confirmação da capa e da legenda** — O Android pode informar que a barra superior aceita cliques. A V3.2.7 podia interpretar essa barra como uma segunda ação sobre o visto. A V3.2.9 confere na hierarquia se a barra contém o título e o botão de confirmação identificado, ativo e clicável. O ponto vem da tela atual. Um botão independente no mesmo ponto continua bloqueando o toque. A regra vale para os dois vistos do fluxo de capa primeiro. O controle de Compartilhar permanece separado.

**Correção do rodapé** — A V3.2.6 podia interromper a edição da capa com “Controle incompatível sobre Compartilhar”. O programa agora reconhece o formulário pela posição dos dois botões e valida o toque da etapa atual. Ao terminar a prévia, avisa se ainda há um obstáculo sobre Compartilhar. Nesse caso mantenha a publicação desativada. O modo de publicação avulsa exige outra leitura válida imediatamente antes de registrar a tentativa. Quando um controle bloqueia a edição, as linhas `Mapa |` descrevem a estrutura já lida sem imprimir a legenda nem o XML.

**Legenda no formulário de Novo reel** — O Android pode continuar mostrando Editar capa, Salvar rascunho e Compartilhar enquanto o campo está aberto. Nesse caso, a V3.2.9 exige a legenda completa no campo de edição e um visto identificado acima dele. Após um único toque, verifica se a edição terminou e se a legenda continua correta. Se o visto persistir, relê a tela uma vez e bloqueia a publicação se a dúvida continuar.

Se o rodapé aceitar cliques, a verificação procura dois botões ativos, separados e alinhados, cada um com seu próprio rótulo interno. A prévia continua sem tocar no rodapé. A publicação avulsa mantém a autorização de perfil, a leitura final independente e o registro de tentativa antes do toque.

Para reproduzir os cenários sem ligar o telefone, use `python -m unittest -v test_legenda329 test_visto328 test_rodape327` com Python 3.12 e Pillow instalados. As telas são sintéticas. O teste da capa usa o mapa de 45 elementos da V3.2.7. O da legenda reproduz o mapa de 108 elementos da V3.2.8. Os logs não incluem o XML completo do aparelho.

**Recuperação da leitura no Android** — Quando o UIAutomator não obtém a raiz da janela ativa durante a criação por Downloads, o programa dá tempo à transição e verifica o foco. Se a segunda leitura indicar o mesmo problema, tenta uma vez `uiautomator dump --windows`. Quando o aparelho devolve várias janelas, exige uma única janela ativa e focada do Instagram na tela principal. Filtra os controles das demais janelas no aparelho. O método depende da versão do Android e pode consumir tempo extra. A recuperação só lê a interface e não intervém na conferência final de publicação.

Na gravação, a capa vem primeiro. Há dois vistos no alto à direita. Um confirma a capa e o outro confirma o texto, ainda na tela “Novo reel”. Após o segundo visto, a capa pode sair de vista. O programa reconhece a posição rolada apenas depois do retorno da edição da capa na mesma sessão. A verificação da legenda completa e do rodapé permanece obrigatória. Os testes usam telas simuladas. A aprovação da prévia não publica o Reel.

**Prévia com AUTO** — Em `MODO=previa` com `REUSAR_MP4=AUTO`, o primeiro vídeo disponível no Drive determina o nome em Downloads. A prévia confere a soma completa antes de abrir o arquivo pelo título exato. Ela envia o MP4 somente se confirmar a ausência da cópia com esse nome, sem apagar cópias antigas. O nome fixo continua válido para conferir um arquivo específico. O modo AUTO não publica e não altera a fila.

**Para retomar a V3.1 ou V3.2.1 no PhoneGrid**, use [PREVIA-PHONEGRID.txt](PREVIA-PHONEGRID.txt). A leitura detalhada de Downloads e dos controles de legenda funciona com a IA desligada. O projeto não testa o IP de saída do dispositivo.

Esta versão experimental usa o Android do PhoneGrid e uma conta pessoal já conectada. A IA é opcional e vem desligada. Ela pode auxiliar a navegação na prévia e na publicação avulsa. A confirmação de Compartilhar fica no código local. O piloto funciona sem a API da Meta. O computador só participa da configuração inicial. O Instagram pode restringir automações não autorizadas. Verifique os termos antes do uso. O caminho pelo player ainda precisa ser validado no seu aparelho. O adaptador depende dos botões e das permissões do app e pode precisar de ajustes.

**Atualização da V3.1** — Mantenha em pausa ao atualizar. O fluxo de Downloads reconhece campos personalizados e verifica a janela do Instagram antes de digitar. O programa confere a legenda por inteiro antes da publicação. Uma resposta perdida não repete a digitação. Veja [04-REEL.txt](04-REEL.txt). A validação foi feita com telas e teclado simulados. Esta edição continua dependente da interface Android.

**Atualização da V3.0** — Consulte [04-REEL.txt](04-REEL.txt). A V3.1 verifica quando “Avançar” é identificado duas vezes no mesmo lugar. A prévia continua sem publicar. O modo `publicar_reel` é uma autorização separada para uma única execução com o MP4 verificado, a primeira foto de Recentes e a legenda escolhida. A próxima execução pode publicar imediatamente. Esta rota mantém os arquivos no aparelho e no Drive.

**Já usa a V2.13 e quer testar a visão?** Siga [03-VISAO.txt](03-VISAO.txt). O primeiro teste usa uma imagem fictícia e uma chamada à OpenAI. O seguinte reutiliza o vídeo em Downloads. Preserve a fila existente e o volume `/data`.

## 1. Teste somente a conexão

1. No PhoneGrid, confira se há acesso à **Open API**, com API ID e API Key. Anote o ID numérico do aparelho. A API local do computador e o MCP local não servem para este teste. Deixe o aparelho desligado.
2. Descompacte o pacote. Coloque os arquivos da pasta em um repositório privado no GitHub, com Dockerfile e railway.toml na raiz. Faça isso antes de baixar credenciais. No Railway crie um serviço separado a partir desse repositório. Use uma réplica e evite rodar dois serviços para o mesmo aparelho.
3. Em Variables, use o editor de texto e substitua os valores abaixo. Guarde segredos somente nas variáveis privadas. Não envie chaves no chat ou em prints.

```dotenv
MODO=telefone
PG_ID=seu_api_id
PG_KEY=sua_api_key
PHONE_ID=id_numerico_do_aparelho
LIMPAR=NAO
```

4. Aplique as alterações. O arquivo railway.toml agenda 22h UTC, equivalentes a 19h em Brasília. Para testar antes, execute manualmente o job no Railway. Confira os logs. A mensagem esperada é “PhoneGrid conectado. envStatus 2”. O teste consulta o aparelho sem ligá-lo. Se o estado vier vazio, confirme o formato de retorno da API antes de avançar. Se aparecer HTTP 401/403 confira permissões e chaves.
5. Use MODO=pausa sempre que terminar os testes. Cada modo ativo será executado diariamente enquanto estiver configurado. O serviço encerra ao concluir a tarefa.

## 2. Configure o Google Drive

Para reduzir exposição, use uma conta Google dedicada somente aos memes. O utilitário solicita acesso amplo ao Drive dessa conta para listar arquivos já existentes e mover os publicados para outra pasta. Não use sua conta principal. Crie uma pasta privada e coloque nela apenas um MP4 de teste, de sua autoria, pequeno, vertical e sem informações pessoais. Crie também uma segunda pasta privada chamada Publicados. Use o ID após /folders/ na URL, sem parâmetros. A fila lê a pasta diretamente, do vídeo mais antigo ao mais novo, sem subpastas. Limite desta versão de 100 MiB por vídeo.

1. No [Google Cloud](https://console.cloud.google.com/) habilite Google Drive API em um projeto. Configure a tela de consentimento OAuth, inclua a conta como usuário de teste e crie credenciais OAuth de aplicativo para computador. Baixe o JSON e salve como cliente.json ao lado de autorizar.py, somente no computador. Em modo de teste pode ser necessário renovar o acesso após sete dias.

2. Com Python 3.12 instalado, rode AUTORIZAR-GOOGLE.bat no Windows ou `python3 autorizar.py` na pasta do projeto. Autorize no navegador e copie as três linhas GOOGLE_ do terminal para as variáveis privadas.
3. Use PASTA_ID para a pasta Pendentes, PUBLICADOS_ID para a pasta Publicados e PERFIL para o nome do Instagram sem @.

## 3. Configure o serviço completo

- O arquivo 01-RAILWAY.txt traz o bloco inicial completo para Variables → Raw Editor. PG_ID identifica a integração, PG_KEY é o segredo da Open API e PHONE_ID identifica o aparelho. Use os valores do painel PhoneGrid. O número de telefone e o usuário do Instagram não servem como PHONE_ID.
- Acrescente as linhas de 02-DRIVE.txt ao bloco anterior, substituindo os exemplos. No Windows, AUTORIZAR-GOOGLE.bat abre o autorizador com o Python instalado. Não salve segredos nos modelos. Faça as substituições diretamente no Railway.
- Anexe um volume persistente ao serviço em /data. Se já usa o piloto 1, preserve o volume e atualize o mesmo serviço com MODO=pausa. Não rode duas versões em paralelo. A fila das 19h mantém a chave da versão antiga.
- O envio usa a URL temporária fornecida pelo PhoneGrid. O serviço não precisa de domínio público, porta aberta ou healthcheck HTTP.
- Quem tiver a URL temporária do vídeo ou da capa consegue baixar o arquivo durante a transferência. Restrinja o acesso aos logs. Use somente conteúdo autorizado.
- Para outra página, use outro serviço com aparelho, perfil, pastas e volume próprios. O mesmo código atende cada página separadamente.

## 4. Teste em ordem

Deixe o aparelho desligado antes do teste. Em `galeria`, `teste_visao` e `previa`, configure também um `TESTE_ID` inédito a cada tentativa, mesmo após uma falha. Use de 1 a 50 letras sem acentos, números, hífens ou sublinhados. O volume guarda o identificador antes do envio. Preserve o volume e o banco da fila.

Para testar a cópia que já está em Download, atualize o serviço em `MODO=pausa` e preserve as demais variáveis. Em `REUSAR_MP4`, use o nome exato do arquivo Android mostrado no log. O exemplo abaixo usa a cópia já conferida na V2.3.

```dotenv
MODO=galeria
TESTE_ID=galeria-v30-01
REUSAR_MP4=meme_b180403edc7ac960.mp4
CAPA=NAO
AUTORIZAR=NAO
LIMPAR=NAO
```

Execute uma vez. O primeiro MP4 disponível no Drive deve continuar sendo o mesmo. Se a cópia estiver ausente ou diferente, o teste para sem reenviar o vídeo. Em `galeria`, o piloto não abre o Instagram. Ao terminar, volte a `MODO=pausa`. Se faltar `Desligamento confirmado`, confira o painel do PhoneGrid imediatamente.

### Como interpretar o teste da galeria

Na reutilização, o piloto solicita a indexação individual antes de consultar a coleção. Se o Android retornar `DeadObjectException`, a conexão com o serviço foi interrompida. O piloto espera três segundos e tenta recuperar o acesso uma vez. Se a leitura de um endereço conhecido foi interrompida, ele tenta ler o mesmo endereço de novo. Cada endereço aceito precisa devolver conteúdo com o mesmo MD5 do arquivo no Drive.

| Log | O que foi confirmado | Próximo passo |
|---|---|---|
| `Galeria confirmada` | O vídeo pôde ser lido pelo MediaStore. | Teste `MODO=previa` com um novo `TESTE_ID` e o mesmo `REUSAR_MP4`. |
| `Acesso por Documentos confirmado. Galeria sem confirmação.` | O provedor de documentos conseguiu abrir o arquivo em Download. A indexação na galeria continua sem confirmação. | É possível testar `previa` com outro `TESTE_ID`. A abertura pelo Instagram depende das permissões do Android. Mantenha a publicação desligada. |
| `Arquivo íntegro, sem URI verificada` | O MP4 está no armazenamento, mas não foi possível confirmar a leitura por um endereço do Android. | Pause os testes. Se a conexão caiu novamente, envie ao suporte do PhoneGrid as linhas `MediaStore` e `Documentos`, sem chaves. |

Com `DOCUMENTOS_DIRETO=NAO` (padrão), o acesso por Documentos só é tentado após uma queda da conexão com o MediaStore, nos testes de MP4 em `galeria` ou `previa`, com `LIMPAR=NAO` e sem envio de capa pelo Drive. Em prévia, é possível escolher uma foto que já está em Recentes. O acesso por Documentos não habilita publicação ou limpeza. O programa não altera permissões, não apaga dados do Android e não reinicia o aparelho para tentar recuperar a conexão.

Se as quedas persistirem, informe ao suporte que o comando `content query` executado por `exeCommand` retorna `android.os.DeadObjectException` ao acessar `content://media/external/video/media` e `content://media/external_primary/video/media`. Informe também o resultado de `scan_file` e peça a verificação do MediaProvider na instância. Preserve a fila e o volume.

### Prévia depois de confirmar o MP4 por Documentos

Para atualizar da V2.13, use `MODO=pausa` e atualize juntos `Dockerfile`, `services.py`, `visao.py`, `instagram.py` e `main.py`. Preserve o volume e as credenciais. A configuração abaixo permite a prévia **sem IA**. Para ativar a visão, siga [o guia da V3.0](03-VISAO.txt). Se já conferiu o MP4 por Documentos, não precisa repetir o teste da galeria. Depois do deploy, deixe o telefone desligado e aplique as variáveis a seguir. Use o nome exato do MP4 que já foi conferido no aparelho e um identificador de teste inédito.

```dotenv
MODO=previa
TESTE_ID=previa-v333-fixa-01
REUSAR_MP4=SUBSTITUA_PELO_NOME_VERIFICADO
DOCUMENTOS_DIRETO=SIM
VIA_PLAYER=SIM
VIA_DOWNLOADS=SIM
IA_TELA=NAO
IA_VISAO=NAO
CAPA=PRIMEIRA
LEGENDAS=DESCRICAO
LIMPAR=NAO
AUTORIZAR=NAO
```

Antes de executar, escreva uma legenda simples, como “Quem faria isso?”, na descrição do MP4 no Drive. O player envia só o vídeo. Para digitar a legenda e as hashtags pelo Android, use letras sem acentos, números, espaços e os sinais `._#!?,-`. O piloto confere esses caracteres antes de ligar o celular. Uma legenda de 11 caracteres composta por M e dez dígitos hexadecimais contém só a referência de conferência. Confira também se a imagem desejada continua na primeira posição, à esquerda, em Recentes.

Execute uma vez. O piloto confere o MP4 local e o conteúdo lido por Documentos com o MD5 do primeiro vídeo disponível no Drive. Pula as consultas ao MediaStore e não reenvia o MP4. Se a leitura falhar, o teste para. O acesso direto por Documentos admite `CAPA=PRIMEIRA` ou `CAPA=NAO` na prévia. Na publicação avulsa exige `CAPA=PRIMEIRA`. Mantenha `LIMPAR=NAO` nos dois modos.

### Abertura do editor na prévia

O log “MP4 confirmado por conteúdo” confirma que o comando de leitura do Android recebeu os bytes esperados. O player ainda precisa abrir e decodificar o arquivo. Se ele mostrou um erro de reprodução, o log sozinho não distingue uma falha ao acessar o endereço de uma incompatibilidade de vídeo ou áudio.

Use a opção `VIA_DOWNLOADS=SIM` para repetir o caminho manual pelo app Arquivos. O padrão continua `NAO`. Ative a opção somente com a configuração de prévia acima. A leitura de Downloads é feita localmente. Não é necessário reenviar o vídeo, mudar permissões nem redefinir a fila.

Com `VIA_DOWNLOADS=SIM`, o piloto procura o nome completo do MP4 no app Arquivos do Android (DocumentsUI). O nome pode estar abreviado visualmente, desde que o Android forneça o texto completo na leitura da tela. Se houver um único título correspondente na pasta Downloads, o piloto toca nele. Se o nome estiver incompleto, houver mais de uma correspondência ou surgir outro aplicativo, o teste para. Com `VIA_DOWNLOADS=NAO` e `VIA_PLAYER=SIM`, o piloto usa a abertura direta da V2.10.

1. Depois de conferir o perfil e abrir o MP4, o piloto tenta pausar o vídeo no Gallery3D. Se os controles estiverem ocultos, procura o centro do vídeo e confere se MovieActivity continua em foco. Envia um toque, pede a pausa e captura os controles na mesma chamada ao Android. Uma nova leitura da mesma etapa não repete o toque.
2. O piloto procura um atalho identificado como Reels. Se não houver, abre o menu e procura Reels na lista de destinos do Android ou junto de Feed ou Stories. Pode expandir “Ver tudo” uma vez. Se a lista nativa permitir rolagem, pode rolar uma vez dentro dela. Se a leitura ainda mostrar o player, relê a tela uma vez sem repetir o toque.
3. Se aparecer o feed, o piloto volta ao mesmo MP4 pelo player uma vez e procura novamente o atalho ou o menu. Se cair no feed pela segunda vez, o teste para. A aba Reels do feed não serve para compartilhar o MP4.
4. No editor, o piloto identifica as ferramentas e toca em “Avançar” uma vez. Não usa “Editar vídeo”.
5. Com Downloads e `CAPA=PRIMEIRA`, confirma que a legenda está vazia. Toca em “Editar capa” e “Adicionar do rolo da câmera”. Em “Recentes”, seleciona a primeira miniatura no alto à esquerda. Se a seleção for ambígua, ou o primeiro item estiver marcado como vídeo ou câmera, o teste para. A escolha é pela posição. O piloto não compara o conteúdo da foto com uma referência.
6. Confirma no visto superior direito em “Editar capa”. Depois de voltar a “Novo reel”, abre “Escreva uma legenda e adicione hashtags…”. Digita o texto simples uma vez e o confere antes de tocar no visto da legenda no alto à direita. O título pode continuar “Novo reel”.
7. Confere a legenda de novo e verifica os botões “Salvar rascunho” e “Compartilhar”. A prévia não toca em “Compartilhar”. O recorte e a imagem precisam de conferência visual. O Instagram pode manter a edição.

`CAPA=PRIMEIRA` funciona em prévia e publicação avulsa com `LIMPAR=NAO`. A imagem permanece no aparelho e não é preciso criar `Capa.png` no Drive. A opção anterior `CAPA=SIM` continua destinada a uma capa do Drive identificada pelo nome.

Se a tela de permissões aparecer ou a escolha for ambígua, confira o aparelho antes de iniciar outro teste. Uma prévia por Documentos não valida o caminho de publicação pelo MediaStore.

O registro `Instagram | perfil conferido. Abrindo o vídeo.` indica que a conta foi verificada e o piloto vai solicitar a abertura do vídeo. A confirmação da prévia é `Prévia validada. Não foi tocado Compartilhar.` Confira também o desligamento e volte a `MODO=pausa`.

Com `VIA_DOWNLOADS=NAO` e `VIA_PLAYER=NAO` ou sem ambas as variáveis, a prévia usa o compartilhamento direto da V2.8, com uma segunda tentativa se cair no feed.

Com o player, as capturas do menu, após o toque central, do perfil, do editor, de Novo reel e da conferência da legenda usam blocos desde a primeira leitura para reduzir o risco de respostas cortadas. Se aparecer `Tela |`, a mensagem indica a etapa e o motivo da falha na leitura do XML do Android. Na segunda tentativa, o piloto lê uma nova captura em blocos. Para o player e Downloads, preserva os detalhes da tela. Não repete o toque anterior. Se a leitura falhar de novo, o teste para. Para diagnóstico, bastam as linhas de etapa e o erro final. Não compartilhe o XML da tela, os dados codificados ou as credenciais.

### Quando o atalho do player não exibe o nome do destino

No seletor [ActivityChooserView do Android](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/widget/ActivityChooserView.java), o destino que aparece como atalho pode ficar fora da lista comum mesmo depois de “Ver tudo”. O piloto verifica essa possibilidade na prévia quando encontra Feed e Stories sem Reels, um atalho sem identificação específica e uma lista nativa completa.

Na V2.12, a mensagem “O atalho do player mudou” podia aparecer mesmo se o Android tivesse acabado de identificar o botão como Reels. A V2.13 usa o resultado da nova leitura ao fechar o menu.

- Se o botão padrão estiver ativo, clicável e explicitamente identificado como Reels, o piloto usa a posição atual desse botão. O log registra “Reels identificado ao voltar ao player”.
- Se o destino continuar sem nome, o piloto confere se o botão continua no mesmo lugar. Em aparelhos que aceitam o cancelamento do gesto, tenta manter o botão pressionado para mostrar a lista que inclui o favorito. Cancela o gesto sem selecionar uma preferência. Reels deve aparecer uma única vez no início, seguido pelos dois primeiros itens da lista anterior, na mesma ordem. Ao voltar ao player, o piloto confere o botão de novo.
- Se encontrar outro destino, um atalho ausente ou desativado, ou uma identificação ambígua, o piloto interrompe a prévia. Não usa a posição antiga para tentar adivinhar o destino.

A IA não participa dessa verificação. As leituras podem consumir tempo do PhoneGrid. A versão foi testada localmente com telas simuladas. Para conferir o caso do menu de quatro e sete títulos sem ligar o celular, execute `python3 -m unittest -v test_menu.MenuTests.test_reels_label_appears_after_closing_expanded_menu` com o projeto completo e Python 3.12.

### Quando o player interromper a prévia

O log `Player | elementos` resume a estrutura da janela. As linhas `Menu | etapa` mostram as contagens de Ver tudo, Reels, Feed e Stories. Zero significa que a leitura não identificou aquele rótulo naquela tela. Não são registrados nomes de contatos ou de outros destinos. `surface_view 0` indica que o identificador está ausente. Procure a linha seguinte para saber se outra área foi reconhecida. O log da estrutura não inclui o conteúdo dos campos.

| Mensagem | O que verificar |
|---|---|
| `nome completo encontrado` ou `título exato tocado` | O segundo registro confirma o toque no título. Confira se a tela seguinte é a do player. |
| `Downloads sem um único nome exato` | Confira se o MP4 esperado está visível em Downloads. O piloto não escolhe pela posição nem por uma parte do nome. |
| `centro identificado` | O piloto calculou o ponto a partir da tela atual. Procure em seguida o atalho Reels ou a seleção no menu. |
| `fora de foco ou foco indisponível` | O Android não confirmou a janela do vídeo. O piloto cancelou o toque central. |
| `erro ao reproduzir` ou `Janela de aviso` | Pare os testes automáticos e tente abrir manualmente o mesmo MP4 em Downloads. Se também falhar, verifique se o original do Drive toca e confira o formato do arquivo antes de outra tentativa. |
| `Ver tudo acionado` | Confira na linha seguinte se apareceu Reels no menu ampliado. |
| `Menu sem destino Reels confirmado` | Guarde as linhas de Player, Menu, Tela e o erro final. Não envie o XML ou uma lista de contatos. |
| `Reels identificado ao voltar ao player` | O Android informou o destino do atalho na nova leitura. Aguarde o reconhecimento do editor. |
| `atalho Reels confirmado pelas duas listas` | A identificação do atalho passou. Ainda é preciso confirmar o editor do Instagram. |
| `Nenhum atalho Reels ou menu` | A segunda leitura não identificou os controles. Guarde as linhas `Player`, `Tela` e o erro final. Não compartilhe credenciais ou o XML da tela. |

Confirme o desligamento e retorne a `MODO=pausa`. Cada nova prévia precisa de outro `TESTE_ID`.

### Visão opcional na V3.1

Ative a visão com o [guia de atualização](03-VISAO.txt). O modelo recebe uma imagem quando o reconhecimento local de uma etapa do Instagram não basta. Os menus do Gallery3D, o perfil correto, o MP4 esperado e a legenda continuam sujeitos às conferências do programa. Os modos de visão e de leitura de rótulos são mutuamente exclusivos.

- Em `MODO=teste_visao`, o piloto gera uma interface fictícia, faz uma consulta e verifica se o modelo localizou Avançar. A reserva por `TESTE_ID` impede nova chamada pelo mesmo teste no volume, inclusive após falha.
- Em `MODO=previa`, `IA_VISAO=SIM` exige `VIA_PLAYER=SIM`, `IA_TELA=NAO`, `LIMPAR=NAO` e `AUTORIZAR=NAO`. O piloto pode consultar o modelo para localizar a aba de perfil, reconhecer o editor ou o feed e orientar o preenchimento e a seleção de capa. A legenda vem de `LEGENDA_REEL` ou da configuração do Drive. A IA não a escreve.
- O piloto reconhece o par “Editar vídeo” e “Avançar” mesmo com algumas ferramentas ausentes. Se faltarem sinais da tela, a consulta ocorre antes da interrupção que havia na V2.13. Se identificar o feed, o programa pode reabrir o mesmo vídeo uma vez. Se o modelo indicar carregamento, o piloto tenta outra leitura local.
- A resposta tem formato fixo e só pode sugerir o controle pedido naquela etapa. O piloto exige alta confiança declarada, relê a interface e confere a posição do controle e o foco do Instagram. Para o editor que mostra apenas uma superfície, o piloto pode confirmar Avançar comparando a posição, a cor e a estabilidade dos dois botões do rodapé em duas imagens. A segunda imagem fica fora da consulta à OpenAI. A comparação depende do tema e do formato do editor e pode falhar.
- Se a interface mudar, a captura estiver bloqueada, o perfil divergir, houver aviso ou faltar uma confirmação, o piloto pode interromper a prévia. A IA pode errar. Uma prévia aprovada confirma o retorno à tela de legenda. Confira o recorte e a foto escolhida por posição.
- O [PhoneGrid](https://www.phonegrid.com/en/docs/api-reference/open-api/open-api) deve permitir `screencap`, `sha256sum`, transferência por `/cloudphone/download` e consulta de `/cloudphone/download/result`. A imagem original passa pelo PhoneGrid. O link temporário não é enviado ao modelo. O piloto tenta remover o PNG oculto no Android, valida tamanho e integridade e reduz a imagem em memória para até 576 × 1152. Uma interrupção brusca pode deixar um arquivo oculto `.piloto_*.png` em Download.
- A OpenAI pode receber uma captura com fotos da galeria, vídeo, nome da conta e texto. A faixa superior mascarada não oculta todos os dados pessoais. Restrinja o conteúdo visível e confira as políticas dos provedores antes de ativar. O pedido inclui `store=false`. Consulte os [controles de dados](https://developers.openai.com/api/docs/guides/your-data).
- Cada prévia ou publicação avulsa pode fazer de zero até `VISAO_MAX` chamadas (1, 2 ou 3, padrão 3). Uma falha de rede não dispara nova consulta automática. A saída é limitada a 96 tokens por consulta. O log informa o uso quando fornecido pela API. Pelas [tarifas padrão do GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), se uma consulta usar 2.000 tokens faturáveis de entrada, incluindo a imagem, e 96 de saída, ela custará cerca de US$ 0,000248. Noventa consultas iguais custariam US$ 0,02232. É um exemplo, sem garantia de gasto. A assinatura do ChatGPT, o tempo no PhoneGrid e o Railway têm cobranças separadas.

O Dockerfile instala Pillow. Para rodar os testes simulados localmente com Python 3.12 no Linux, execute `python -m pip install Pillow==13.0.0` e `python -m unittest -q` na pasta do projeto sem variáveis reais do serviço.

### Alternativa de IA que lê apenas os rótulos

Use `IA_VISAO=NAO` nesta alternativa.

Comece com `IA_TELA=NAO`. Para testar a ajuda da OpenAI depois, mantenha `MODO=previa`, `LIMPAR=NAO` e `AUTORIZAR=NAO`, defina `IA_TELA=SIM`, use um novo `TESTE_ID` e cadastre `OPENAI_API_KEY` como segredo privado no Railway. A assinatura do ChatGPT e a API têm cobranças separadas. Não envie a chave pelo chat nem a inclua em arquivos ou prints.

- O código tenta reconhecer os controles primeiro. A IA só é consultada se houver uma variação de texto compatível com o destino Reels no menu do player ou com Avançar no editor. Ela não resolve um retorno ao feed, uma permissão negada ou uma captura ilegível.
- Pode haver **uma consulta no máximo por prévia**, inclusive se ocorrer timeout. A solicitação contém a tarefa e até seis rótulos filtrados de controles. Não inclui captura de tela, XML, arquivo, nome do perfil ou legenda. O piloto usa `store=false` na Responses API. Consulte as políticas de tratamento de dados da OpenAI antes de ativar.
- O modelo pode escolher um dos controles filtrados ou se abster. O piloto rejeita respostas inválidas. A IA não recebe acesso ao PhoneGrid e não pode enviar comandos, escolher a capa, escrever a legenda nem confirmar a publicação.
- Pelos [preços padrão do GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), 1.000 tokens de entrada e 48 tokens de saída custam cerca de US$ 0,000124. Cem consultas iguais custariam US$ 0,0124. É um exemplo de consumo, sem os custos do Railway e do PhoneGrid. A saída é limitada a 48 tokens. O custo real depende da entrada e da tarifa vigente. Sem consulta não há consumo da API.

### Outros testes

Para testar um novo arquivo via Downloads, siga [PREVIA-PHONEGRID.txt](PREVIA-PHONEGRID.txt) com `REUSAR_MP4=AUTO`. Para um teste pelo MediaStore, defina `VIA_DOWNLOADS=NAO` e `DOCUMENTOS_DIRETO=NAO`, remova `REUSAR_MP4` e use um novo `TESTE_ID`. A reutilização vale para `galeria`, `previa` e `publicar_reel`. Em `publicar`, o MP4 é enviado novamente. Galeria e prévia consomem minutos e podem deixar arquivos de teste no celular.

| MODO | O que conferir |
|---|---|
| teste_visao | Uma consulta da OpenAI com uma imagem fictícia e sem conectar ao Drive ou ao PhoneGrid. |
| telefone | A consulta reconhece o aparelho desligado. Não precisa do Google. |
| diagnostico | Confere o primeiro MP4 e as opções de legenda e capa sem ligar o celular. |
| galeria | Liga, envia o material e procura o arquivo na galeria. |
| previa | Prepara a capa e a legenda. Para antes de Compartilhar. |
| publicar_reel | **Publicação real avulsa** do mesmo MP4 em Downloads com a primeira capa. Exige autorização e um TESTE_ID novo. |
| publicar | Publicação agendada pelo MediaStore. |
| revisar | Lista referências e estados registrados no volume depois que a fila foi iniciada. |
| pausa | Encerra sem executar o fluxo. |

Comece com um vídeo de teste e descrição simples, como “Quem faria isso?”. No celular, entre previamente no Instagram com a conta correta, libere as permissões de mídia e feche avisos. Deixe o aparelho desligado antes da execução. Acompanhe a prévia se possível. Confira os rascunhos antes de publicar. Preserve o MP4 verificado em Downloads para a publicação avulsa.

## 5. Personalize no Drive

Dentro de Pendentes, coloque os MP4 diretamente. O sistema escolhe por data de criação no Drive. Um arquivo idêntico com outro nome continua bloqueado se já tiver sido reservado no mesmo volume.

1. Para sortear legendas, envie o Legendas.txt do pacote como texto UTF-8 comum, uma opção por linha. Defina LEGENDAS=ARQUIVO. O sorteio pode repetir frases. A descrição preenchida no MP4 tem prioridade. LEGENDAS=DESCRICAO ignora o banco.
2. Para acrescentar tags, defina HASHTAGS="#memes #humor" no editor de texto. O limite adotado é de 300 caracteres incluindo espaços e uma referência pública como M1234567890. Sem texto nem tags aparece só essa referência, usada para conferir o Reel.
3. Emojis e acentos dependem de o Instagram aceitar o texto compartilhado pelo Android. Se ele ignorar o texto, o piloto tenta digitar somente caracteres simples. Se a legenda não conferir, ele para. Teste novamente em previa com texto simples.
4. Para usar sua própria imagem, envie um único Capa.png de até 8 MiB para Pendentes e mude CAPA=SIM. A imagem não acompanha o pacote. O robô tenta selecionar o arquivo pelo nome gerado no aparelho. Se a galeria ocultar o nome ou abrir outro aplicativo, o fluxo para. Confira visualmente o resultado na prévia. Não há verificação visual do recorte. CAPA=NAO deixa a escolha padrão do Instagram.
5. Mantenha os arquivos de capa e legendas em Pendentes. A pasta Publicados recebe apenas o MP4 se a limpeza for ativada.

## 6. Publicação

### Reel avulso por Downloads

Siga [04-REEL.txt](04-REEL.txt) para usar `MODO=publicar_reel`. As variáveis e a verificação do MP4 são as mesmas do caminho de prévia por Downloads, com um novo `TESTE_ID` e `AUTORIZAR="PUBLICAR @seuusuario"`. O modo avulso não espera a janela de 19h. Pode ser acionado por uma execução manual ou pelo cron. Ele não repete o toque se a confirmação falhar.

### Publicação agendada pelo MediaStore

A prévia com player e Documentos não valida a publicação agendada pelo MediaStore. Antes de considerar a publicação, teste a prévia pelo MediaStore com `VIA_DOWNLOADS=NAO`, `VIA_PLAYER=NAO`, `IA_TELA=NAO`, `IA_VISAO=NAO`, `DOCUMENTOS_DIRETO=NAO`, sem `REUSAR_MP4` e com `CAPA=NAO` ou `CAPA=SIM`. Confira o log “Galeria confirmada”.

Para uma publicação real, ajuste MODO=publicar e AUTORIZAR="PUBLICAR @seuusuario" com o perfil exato em minúsculas. Deixe LIMPAR=NAO no primeiro teste. A execução dentro da janela já pode publicar, inclusive se iniciada manualmente.

O padrão é HORARIOS="19:00" e cronSchedule = "0 22 * * *" no railway.toml. Para meio-dia e 19h, use HORARIOS="12:00,19:00" e cronSchedule = "0 15,22 * * *". Altere os dois juntos. O cron usa UTC e HORARIOS usa Brasília. O início é aceito nos primeiros 15 minutos a partir do horário, até o fim do dia. Separe horários por pelo menos 15 minutos. Se mudar a agenda no mesmo dia, confira o que já saiu.

Após tocar em Compartilhar o robô aguarda 30 segundos e procura autor e referência no primeiro Reel do perfil. Um Reel fixado, internet lenta ou mudanças de tela podem impedir a confirmação. A confirmação é uma leitura da interface e pode falhar. Confira o perfil e o desligamento do aparelho. Uma interrupção do serviço pode deixar o aparelho ligado e consumir minutos.

Com LIMPAR=NAO, o volume impede repetir o vídeo confirmado mesmo que ele continue em Pendentes. Com LIMPAR=SIM, somente após confirmação, são removidas as cópias do vídeo e da capa no celular e o MP4 original é movido para PUBLICADOS_ID no Drive. Não há limpeza retroativa. Mantenha backup.

## 7. Se a fila pausar

Use MODO=revisar. Os estados preparando e incerto travam novos envios. Confira o perfil e uploads em andamento antes de liberar. Confirmado, local_limpo ou concluido impedem repetir o vídeo mesmo se a limpeza falhar.

Para resolver a reserva com acesso ao volume, coloque MODO=pausa e use temporariamente o Start Command do serviço. Substitua o código do exemplo pela referência do log e execute uma vez.

- Se o Reel apareceu, use `python fila.py publicado M1234567890`.
- Somente se não foi publicado e não há envio em andamento, use `python fila.py nao-publicado M1234567890`.

Apague o Start Command temporário para restaurar o comando do Dockerfile antes de reativar. Esses comandos alteram apenas a fila local.

Documentação de referência — [Railway Cron](https://docs.railway.com/cron-jobs) e [PhoneGrid Open API](https://www.phonegrid.com/en/docs/api-reference/open-api/index).
