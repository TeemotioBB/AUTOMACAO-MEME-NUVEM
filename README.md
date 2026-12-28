# Meme Piloto 2.0 • Railway + PhoneGrid • 19h de Brasília

Esta versão experimental usa o Android do PhoneGrid e uma conta pessoal já conectada. Funciona sem IA e sem API da Meta. O computador só participa da configuração inicial. O Instagram pode restringir automações não autorizadas. Verifique os termos antes do uso. Nenhuma etapa foi validada em seu aparelho. O adaptador depende dos botões e das permissões do app e pode precisar de ajustes.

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
- Em Settings → Networking → Public Networking, gere um domínio para a porta 8080. Use PORT=8080. O código lê RAILWAY_PUBLIC_DOMAIN automaticamente. Se faltar, informe só o domínio, sem https ou barras. Não configure um healthcheck HTTP contínuo. O servidor só abre durante cada transferência e a tarefa termina depois.
- Quem tiver a URL temporária do vídeo ou da capa consegue baixar o arquivo durante a transferência. Restrinja o acesso aos logs. Use somente conteúdo autorizado.
- Para outra página, use outro serviço com aparelho, perfil, pastas, volume e domínio próprios. O mesmo código atende cada página separadamente.

## 4. Teste em ordem

Troque apenas MODO por vez e aplique a alteração. Veja os logs da execução antes de avançar. Volte a pausa depois de cada sessão de testes. Os modos de galeria e prévia consomem minutos e deixam arquivos de teste no celular.

| MODO | O que conferir |
|---|---|
| telefone | A consulta reconhece o aparelho desligado. Não precisa do Google. |
| diagnostico | Confere o primeiro MP4 e as opções de legenda e capa sem ligar o celular. |
| galeria | Liga, envia o material e procura o arquivo na galeria. |
| previa | Tenta abrir o Reel, aplicar a capa se habilitada e conferir a legenda. Para antes de Compartilhar. |
| revisar | Lista referências e estados registrados no volume depois que a fila foi iniciada. |
| pausa | Encerra sem executar o fluxo. |

Comece com um vídeo de teste e descrição simples, como “Quem faria isso?”. No celular, entre previamente no Instagram com a conta correta, libere as permissões de mídia e feche avisos. Deixe o aparelho desligado antes da execução. Acompanhe a prévia se possível. Descarte rascunhos e retire as cópias de teste antes de publicar.

## 5. Personalize no Drive

Dentro de Pendentes, coloque os MP4 diretamente. O sistema escolhe por data de criação no Drive. Um arquivo idêntico com outro nome continua bloqueado se já tiver sido reservado no mesmo volume.

1. Para sortear legendas, envie o Legendas.txt do pacote como texto UTF-8 comum, uma opção por linha. Defina LEGENDAS=ARQUIVO. O sorteio pode repetir frases. A descrição preenchida no MP4 tem prioridade. LEGENDAS=DESCRICAO ignora o banco.
2. Para acrescentar tags, defina HASHTAGS="#memes #humor" no editor de texto. O limite adotado é de 300 caracteres incluindo espaços e uma referência pública como M1234567890. Sem texto nem tags aparece só essa referência, usada para conferir o Reel.
3. Emojis e acentos dependem de o Instagram aceitar o texto compartilhado pelo Android. Se ele ignorar o texto, o piloto tenta digitar somente caracteres simples. Se a legenda não conferir, ele para. Teste novamente em previa com texto simples.
4. Para usar sua própria imagem, envie um único Capa.png de até 8 MiB para Pendentes e mude CAPA=SIM. A imagem não acompanha o pacote. O robô tenta selecionar o arquivo pelo nome gerado no aparelho. Se a galeria ocultar o nome ou abrir outro aplicativo, o fluxo para. Confira visualmente o resultado na prévia. Não há verificação visual do recorte. CAPA=NAO deixa a escolha padrão do Instagram.
5. Mantenha os arquivos de capa e legendas em Pendentes. A pasta Publicados recebe apenas o MP4 se a limpeza for ativada.

## 6. Ative apenas depois da prévia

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
